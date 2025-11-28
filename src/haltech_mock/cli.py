"""Command-line interface for haltech-mock.

Provides a user-friendly CLI for running the Haltech ECU simulator
with various modes including manual control, scenario playback, and
physics-based simulation.

Example:
    Running with physics simulation::

        $ haltech-mock run --physics --interface vcan0

    Running a scenario::

        $ haltech-mock scenario idle --duration 60

    Listing available channels::

        $ haltech-mock channels
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer

if TYPE_CHECKING:
    from collections.abc import Callable
from rich.console import Console
from rich.table import Table

from haltech_mock import __version__
from haltech_mock.interfaces.stdout import NullInterface, StdoutInterface
from haltech_mock.physics import PhysicsEngine, create_physics_simulator
from haltech_mock.protocol import load_protocol
from haltech_mock.protocols.pd16 import DeviceID
from haltech_mock.scenario import (
    ScenarioRunner,
    create_acceleration_scenario,
    create_battery_warning_scenario,
    create_idle_scenario,
    create_low_oil_pressure_scenario,
    create_overheating_scenario,
    create_redline_scenario,
    create_track_lap_scenario,
    create_track_session_scenario,
    create_warmup_scenario,
)
from haltech_mock.scenarios.pd16 import (
    PD16Scenario,
    PD16ScenarioRunner,
    create_cooling_scenario,
    create_fault_scenario,
    create_fuel_pump_scenario,
    create_lights_scenario,
    create_startup_scenario,
)
from haltech_mock.simulator import HaltechSimulator
from haltech_mock.simulators.pd16 import PD16Simulator

app = typer.Typer(
    name="haltech-mock",
    help="Simulate Haltech ECU CAN bus data for testing and development.",
    add_completion=False,
)
console = Console()


def version_callback(value: bool) -> None:
    """Print version and exit."""
    if value:
        console.print(f"haltech-mock version {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool | None,
        typer.Option(
            "--version",
            "-v",
            help="Show version and exit.",
            callback=version_callback,
            is_eager=True,
        ),
    ] = None,
) -> None:
    """Haltech ECU CAN bus simulator."""


@app.command()
def run(
    interface: Annotated[
        str,
        typer.Option(
            "--interface",
            "-i",
            help="CAN interface name (stdout, null, or socketcan interface like vcan0).",
        ),
    ] = "stdout",
    physics: Annotated[
        bool,
        typer.Option(
            "--physics",
            "-p",
            help="Enable physics-based simulation.",
        ),
    ] = False,
    performance: Annotated[
        str,
        typer.Option(
            "--performance",
            help="Physics preset (street, sport, race).",
        ),
    ] = "street",
    throttle: Annotated[
        float,
        typer.Option(
            "--throttle",
            "-t",
            help="Initial throttle position (0-100).",
        ),
    ] = 0.0,
    gear: Annotated[
        int,
        typer.Option(
            "--gear",
            "-g",
            help="Initial gear (0=neutral, 1-6).",
        ),
    ] = 0,
    rpm: Annotated[
        float,
        typer.Option(
            "--rpm",
            help="Initial RPM (only used without physics).",
        ),
    ] = 850.0,
    duration: Annotated[
        float | None,
        typer.Option(
            "--duration",
            "-d",
            help="Run duration in seconds (None = run forever).",
        ),
    ] = None,
    no_timestamp: Annotated[
        bool,
        typer.Option(
            "--no-timestamp",
            help="Disable timestamps in stdout output.",
        ),
    ] = False,
) -> None:
    """Run the simulator with manual or physics-based control.

    By default, outputs CAN frames to stdout in candump format.
    Use --interface to specify a different output.
    """
    can_interface = _create_interface(interface, show_timestamp=not no_timestamp)

    with HaltechSimulator(interface=can_interface) as sim:
        if physics:
            console.print(f"[green]Starting physics simulation ({performance} preset)...[/green]")
            physics_engine = create_physics_simulator(sim, performance=performance)
            physics_engine.set_throttle(throttle / 100.0)
            physics_engine.set_gear(gear)
            _run_physics_loop(sim, physics_engine, duration)
        else:
            console.print("[green]Starting manual simulation...[/green]")
            sim.set_channel("RPM", rpm)
            sim.set_channel("Throttle Position", throttle)
            sim.set_channel("Gear", gear)
            _run_manual_loop(sim, duration)


@app.command()
def scenario(
    name: Annotated[
        str,
        typer.Argument(help="Scenario name (idle, accel) or path to JSON file."),
    ],
    interface: Annotated[
        str,
        typer.Option(
            "--interface",
            "-i",
            help="CAN interface name.",
        ),
    ] = "stdout",
    duration: Annotated[
        float | None,
        typer.Option(
            "--duration",
            "-d",
            help="Override scenario duration.",
        ),
    ] = None,
    loop: Annotated[
        bool,
        typer.Option(
            "--loop",
            "-l",
            help="Loop the scenario.",
        ),
    ] = False,
    no_timestamp: Annotated[
        bool,
        typer.Option(
            "--no-timestamp",
            help="Disable timestamps in stdout output.",
        ),
    ] = False,
) -> None:
    """Run a predefined or custom scenario.

    Available built-in scenarios:
    - idle: Engine idling with realistic variations
    - accel: Acceleration from low to high RPM
    - warmup: Cold start and warmup to operating temperature
    - track: Single track lap with straights and corners
    - track-session: Multi-lap track session (loops)
    - overheat: Engine overheating with warning lights
    - low-oil: Low oil pressure warning scenario
    - redline: Hitting the rev limiter
    - battery: Battery/charging system failure
    """
    can_interface = _create_interface(interface, show_timestamp=not no_timestamp)

    # Load scenario - built-in scenarios
    scenario_factories = {
        "idle": lambda: create_idle_scenario(duration=duration or 30.0),
        "accel": lambda: create_acceleration_scenario(duration=duration or 5.0),
        "warmup": lambda: create_warmup_scenario(duration=duration or 120.0),
        "track": lambda: create_track_lap_scenario(lap_duration=duration or 90.0),
        "track-session": lambda: create_track_session_scenario(
            laps=3, lap_duration=duration or 90.0
        ),
        "overheat": lambda: create_overheating_scenario(duration=duration or 30.0),
        "low-oil": lambda: create_low_oil_pressure_scenario(duration=duration or 20.0),
        "redline": lambda: create_redline_scenario(duration=duration or 15.0),
        "battery": lambda: create_battery_warning_scenario(duration=duration or 20.0),
    }

    if name in scenario_factories:
        scen = scenario_factories[name]()
    elif Path(name).exists():
        from haltech_mock.models.scenario import Scenario

        scen = Scenario.from_json_file(name)
    else:
        console.print(f"[red]Unknown scenario: {name}[/red]")
        available = ", ".join(scenario_factories.keys())
        console.print(f"Available built-in scenarios: {available}")
        raise typer.Exit(1)

    # Override loop if specified
    if loop and not scen.loop:
        # Create new scenario with loop enabled
        from haltech_mock.models.scenario import Scenario

        scen = Scenario(
            name=scen.name,
            description=scen.description,
            duration=scen.duration,
            loop=True,
            stages=list(scen.stages),
        )

    with HaltechSimulator(interface=can_interface) as sim:
        console.print(f"[green]Running scenario: {scen.name}[/green]")
        if scen.description:
            console.print(f"  {scen.description}")
        console.print(f"  Duration: {scen.total_duration}s {'(looping)' if scen.loop else ''}")

        runner = ScenarioRunner(sim)

        async def run_with_simulator() -> None:
            await sim.start_async()
            try:
                await runner.run(scen)
            finally:
                sim.stop()

        try:
            asyncio.run(run_with_simulator())
        except KeyboardInterrupt:
            console.print("\n[yellow]Stopped by user.[/yellow]")


@app.command()
def channels(
    filter_text: Annotated[
        str | None,
        typer.Argument(help="Filter channels by name (case-insensitive)."),
    ] = None,
) -> None:
    """List all available channels in the protocol."""
    protocol = load_protocol()

    table = Table(title="Available Channels")
    table.add_column("Channel", style="cyan")
    table.add_column("Frame ID", style="green")
    table.add_column("Units", style="yellow")
    table.add_column("Type")

    from haltech_mock.models.channel import BitFieldDefinition, ChannelDefinition

    for frame_id, channel in protocol.all_channels():
        if filter_text and filter_text.lower() not in channel.name.lower():
            continue

        if isinstance(channel, ChannelDefinition):
            channel_type = "numeric"
            units = channel.units
        elif isinstance(channel, BitFieldDefinition):
            channel_type = "boolean"
            units = "bool"
        else:
            channel_type = "unknown"
            units = ""

        table.add_row(channel.name, frame_id, units, channel_type)

    console.print(table)


@app.command()
def frames(
    frame_id: Annotated[
        str | None,
        typer.Argument(help="Specific frame ID to show details for (e.g., 0x360)."),
    ] = None,
) -> None:
    """List all CAN frames in the protocol."""
    protocol = load_protocol()

    if frame_id:
        frame = protocol.get_frame(frame_id)
        if frame is None:
            console.print(f"[red]Unknown frame ID: {frame_id}[/red]")
            raise typer.Exit(1)

        console.print(f"[bold]{frame.name}[/bold] ({frame_id})")
        console.print(f"  Rate: {frame.rate_hz}Hz")
        console.print("  Channels:")
        for channel in frame.channels:
            console.print(f"    - {channel.name}")
    else:
        table = Table(title="CAN Frames")
        table.add_column("Frame ID", style="cyan")
        table.add_column("Name", style="green")
        table.add_column("Rate (Hz)", style="yellow")
        table.add_column("Channels")

        for fid, frame in protocol.frames.items():
            table.add_row(
                fid,
                frame.name,
                str(frame.rate_hz),
                str(len(frame.channels)),
            )

        console.print(table)


@app.command()
def decode(
    frame_id: Annotated[
        str,
        typer.Argument(help="CAN frame ID (e.g., 0x360)."),
    ],
    data: Annotated[
        str,
        typer.Argument(help="Hex data string (e.g., 0DAC03E8...)."),
    ],
) -> None:
    """Decode a CAN frame and show channel values."""
    protocol = load_protocol()
    from haltech_mock.protocol import Decoder

    decoder = Decoder(protocol)

    # Parse hex data
    data_bytes = bytes.fromhex(data.replace(" ", ""))
    if len(data_bytes) != 8:
        console.print(f"[red]Expected 8 bytes, got {len(data_bytes)}[/red]")
        raise typer.Exit(1)

    try:
        values = decoder.decode_frame(frame_id, data_bytes)
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1) from e

    frame = protocol.get_frame(frame_id)
    console.print(f"[bold]{frame.name if frame else frame_id}[/bold]")
    for channel_name, value in values.items():
        if isinstance(value, bool):
            console.print(f"  {channel_name}: {'ON' if value else 'OFF'}")
        else:
            console.print(f"  {channel_name}: {value:.2f}")


# =============================================================================
# PD16 Commands
# =============================================================================

pd16_app = typer.Typer(
    name="pd16",
    help="PD16 Power Distribution Module simulator commands.",
)
app.add_typer(pd16_app)


@pd16_app.command(name="run")
def pd16_run(
    interface: Annotated[
        str,
        typer.Option(
            "--interface",
            "-i",
            help="CAN interface name (stdout, null, or socketcan interface).",
        ),
    ] = "stdout",
    device: Annotated[
        str,
        typer.Option(
            "--device",
            "-d",
            help="Device ID (A, B, C, D).",
        ),
    ] = "A",
    duration: Annotated[
        float | None,
        typer.Option(
            "--duration",
            help="Run duration in seconds (None = run forever).",
        ),
    ] = None,
    no_timestamp: Annotated[
        bool,
        typer.Option(
            "--no-timestamp",
            help="Disable timestamps in stdout output.",
        ),
    ] = False,
) -> None:
    """Run the PD16 simulator.

    The PD16 is a slave device that transmits status frames and receives
    ECU commands. Without scenario control, outputs start at zero.
    """
    can_interface = _create_interface(interface, show_timestamp=not no_timestamp)
    device_id = _parse_device_id(device)

    # Base IDs for each device
    base_ids = {DeviceID.A: 0x6D0, DeviceID.B: 0x6D8, DeviceID.C: 0x6E0, DeviceID.D: 0x6E8}
    console.print(f"[green]Starting PD16 simulator (Device {device})...[/green]")
    console.print(f"  Base CAN ID: 0x{base_ids[device_id]:03X}")
    console.print("  Press Ctrl+C to stop.")

    sim = PD16Simulator(interface=can_interface, device_id=device_id)

    try:
        if duration is not None:
            _run_pd16_with_duration(sim, duration)
        else:
            sim.start()
    except KeyboardInterrupt:
        console.print("\n[yellow]Stopped by user.[/yellow]")
    finally:
        sim.stop()
        can_interface.close()


@pd16_app.command(name="scenario")
def pd16_scenario(
    name: Annotated[
        str,
        typer.Argument(help="Scenario name (lights, cooling, fuel-pump, fault, startup)."),
    ],
    interface: Annotated[
        str,
        typer.Option(
            "--interface",
            "-i",
            help="CAN interface name.",
        ),
    ] = "stdout",
    device: Annotated[
        str,
        typer.Option(
            "--device",
            "-d",
            help="Device ID (A, B, C, D).",
        ),
    ] = "A",
    loop: Annotated[
        bool,
        typer.Option(
            "--loop",
            "-l",
            help="Loop the scenario.",
        ),
    ] = False,
    no_timestamp: Annotated[
        bool,
        typer.Option(
            "--no-timestamp",
            help="Disable timestamps in stdout output.",
        ),
    ] = False,
) -> None:
    """Run a PD16 scenario.

    Available scenarios:
    - lights: Parking, low beam, high beam, turn signals
    - cooling: Fan at 0% -> 30% -> 80% -> 0%
    - fuel-pump: Prime sequence and steady operation
    - fault: Cycle through fault conditions
    - startup: PD16 boot sequence with output self-test
    """
    can_interface = _create_interface(interface, show_timestamp=not no_timestamp)
    device_id = _parse_device_id(device)

    # Built-in PD16 scenarios
    pd16_scenario_factories: dict[str, Callable[[], PD16Scenario]] = {
        "lights": create_lights_scenario,
        "cooling": create_cooling_scenario,
        "fuel-pump": create_fuel_pump_scenario,
        "fault": create_fault_scenario,
        "startup": create_startup_scenario,
    }

    if name not in pd16_scenario_factories:
        console.print(f"[red]Unknown PD16 scenario: {name}[/red]")
        available = ", ".join(pd16_scenario_factories.keys())
        console.print(f"Available scenarios: {available}")
        raise typer.Exit(1)

    scen = pd16_scenario_factories[name]()

    # Override loop if specified
    if loop and not scen.loop:
        scen = PD16Scenario(
            name=scen.name,
            description=scen.description,
            stages=list(scen.stages),
            loop=True,
        )

    sim = PD16Simulator(interface=can_interface, device_id=device_id)
    runner = PD16ScenarioRunner(sim)

    console.print(f"[green]Running PD16 scenario: {scen.name}[/green]")
    if scen.description:
        console.print(f"  {scen.description}")
    total_duration = sum(stage.duration for stage in scen.stages)
    console.print(f"  Duration: {total_duration:.1f}s {'(looping)' if scen.loop else ''}")

    async def run_with_simulator() -> None:
        await sim.start_async()
        try:
            await runner.run(scen)
        finally:
            sim.stop()

    try:
        asyncio.run(run_with_simulator())
    except KeyboardInterrupt:
        console.print("\n[yellow]Stopped by user.[/yellow]")
    finally:
        can_interface.close()


@pd16_app.command(name="scenarios")
def pd16_scenarios() -> None:
    """List available PD16 scenarios."""
    table = Table(title="PD16 Scenarios")
    table.add_column("Name", style="cyan")
    table.add_column("Description", style="green")
    table.add_column("Outputs Used")

    scenarios = [
        ("lights", "Parking, low beam, high beam, turn signals", "8A: 0-4"),
        ("cooling", "Temperature-based cooling fan control", "25A: 0"),
        ("fuel-pump", "Fuel pump priming and steady operation", "25A: 1"),
        ("fault", "Cycle through fault conditions", "8A: 5"),
        ("startup", "PD16 boot sequence with self-test", "25A: 0-1, 8A: 0-1, HBO: 0"),
    ]

    for name, desc, outputs in scenarios:
        table.add_row(name, desc, outputs)

    console.print(table)


@pd16_app.command(name="outputs")
def pd16_outputs() -> None:
    """Show PD16 output information."""
    table = Table(title="PD16 Outputs")
    table.add_column("Type", style="cyan")
    table.add_column("Count", style="green")
    table.add_column("Max Current", style="yellow")
    table.add_column("Index Range")

    table.add_row("25A High Current", "4", "25A", "0-3")
    table.add_row("8A High Side", "10", "8A", "0-9")
    table.add_row("Half Bridge", "2", "N/A", "0-1")

    console.print(table)

    console.print("\n[bold]Inputs:[/bold]")
    input_table = Table()
    input_table.add_column("Type", style="cyan")
    input_table.add_column("Count", style="green")
    input_table.add_column("Index Range")

    input_table.add_row("SPI (Speed/Pulse)", "4", "0-3")
    input_table.add_row("AVI (Analog Voltage)", "4", "0-3")

    console.print(input_table)


def _parse_device_id(device: str) -> DeviceID:
    """Parse device ID string to DeviceID enum.

    Args:
        device: Device ID string (A, B, C, or D).

    Returns:
        DeviceID enum value.

    Raises:
        typer.Exit: If device ID is invalid.
    """
    device_map = {
        "A": DeviceID.A,
        "B": DeviceID.B,
        "C": DeviceID.C,
        "D": DeviceID.D,
    }
    if device.upper() not in device_map:
        console.print(f"[red]Invalid device ID: {device}[/red]")
        console.print("Valid options: A, B, C, D")
        raise typer.Exit(1)
    return device_map[device.upper()]


def _run_pd16_with_duration(sim: PD16Simulator, duration: float) -> None:
    """Run PD16 simulator for a specific duration.

    Args:
        sim: PD16 simulator instance.
        duration: Duration in seconds.
    """

    async def run_timed() -> None:
        await sim.start_async()
        await asyncio.sleep(duration)
        sim.stop()

    asyncio.run(run_timed())


def _create_interface(
    interface_name: str,
    *,
    show_timestamp: bool = True,
) -> StdoutInterface | NullInterface:
    """Create a CAN interface by name.

    Args:
        interface_name: Interface name (stdout, null, or socketcan name).
        show_timestamp: Whether to show timestamps in stdout output.

    Returns:
        CAN interface instance.
    """
    if interface_name == "stdout":
        return StdoutInterface(show_timestamp=show_timestamp)
    if interface_name == "null":
        return NullInterface()
    if interface_name.startswith("vcan") or interface_name.startswith("can"):
        # Try to create socketcan interface
        try:
            from haltech_mock.interfaces.socketcan import SocketCANInterface

            return SocketCANInterface(interface_name)  # type: ignore[return-value]
        except (ImportError, OSError) as e:
            console.print(f"[red]Failed to open {interface_name}: {e}[/red]")
            console.print("[yellow]Falling back to stdout interface.[/yellow]")
            return StdoutInterface(show_timestamp=show_timestamp)
    # Default to stdout
    return StdoutInterface(
        interface_name=interface_name,
        show_timestamp=show_timestamp,
    )


def _run_physics_loop(
    sim: HaltechSimulator,
    physics: PhysicsEngine,
    duration: float | None,
) -> None:
    """Run the physics simulation loop.

    Args:
        sim: The simulator instance.
        physics: The physics engine.
        duration: How long to run (None = forever).
    """
    dt = 0.02  # 50Hz update rate
    elapsed = 0.0

    try:
        while duration is None or elapsed < duration:
            physics.update(dt)
            sim.send_all_frames()
            asyncio.get_event_loop().run_until_complete(asyncio.sleep(dt))
            elapsed += dt
    except KeyboardInterrupt:
        console.print("\n[yellow]Stopped by user.[/yellow]")


def _run_manual_loop(sim: HaltechSimulator, duration: float | None) -> None:
    """Run the manual simulation loop.

    Args:
        sim: The simulator instance.
        duration: How long to run (None = forever).
    """
    dt = 0.02  # 50Hz update rate
    elapsed = 0.0

    try:
        while duration is None or elapsed < duration:
            sim.send_all_frames()
            asyncio.get_event_loop().run_until_complete(asyncio.sleep(dt))
            elapsed += dt
    except KeyboardInterrupt:
        console.print("\n[yellow]Stopped by user.[/yellow]")


def cli() -> None:
    """Entry point for the CLI."""
    app()


if __name__ == "__main__":
    cli()
