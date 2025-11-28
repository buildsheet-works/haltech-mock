"""PD16 Power Distribution Module scenario definitions and runner.

This module provides scenario support for the PD16 simulator, including:
- Pydantic models for scenario definition
- Async scenario runner with interpolation
- Built-in factory functions for common scenarios

The PD16 has these controllable outputs:
- 4 x 25A high-current outputs (indices 0-3)
- 10 x 8A high-side outputs (indices 0-9)
- 2 x Half-bridge outputs (indices 0-1)

Example:
    Running the lights scenario::

        from haltech_mock.simulators.pd16 import PD16Simulator
        from haltech_mock.scenarios.pd16 import PD16ScenarioRunner, create_lights_scenario

        sim = PD16Simulator(interface=interface)
        runner = PD16ScenarioRunner(sim)
        scenario = create_lights_scenario()
        await runner.run(scenario)
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from haltech_mock.models.pd16.enums import MuxType, PinState

if TYPE_CHECKING:
    from haltech_mock.simulators.pd16 import PD16Simulator


class OutputTarget(BaseModel):
    """Target state for a single output channel.

    Defines the desired state of an output including duty cycle
    and optional transitions.

    Attributes:
        output_type: Type of output (25A, 8A, or HBO).
        index: Output index within the type.
        duty_cycle: Target duty cycle percentage (0-100).
        from_duty: Starting duty cycle for transitions.
        pin_state: Optional fault state to inject.

    Example:
        >>> target = OutputTarget(
        ...     output_type=MuxType.OUTPUT_8A,
        ...     index=0,
        ...     duty_cycle=100.0,
        ... )
    """

    output_type: MuxType
    index: int = Field(..., ge=0)
    duty_cycle: float = Field(0.0, ge=0.0, le=100.0)
    from_duty: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Starting duty for transition",
    )
    pin_state: PinState | None = Field(
        default=None,
        description="Fault state to inject",
    )

    model_config = {"frozen": True}


class PD16Stage(BaseModel):
    """A single stage in a PD16 scenario.

    Stages define output states and transitions over a duration.
    If from_duty is specified in an OutputTarget, the duty cycle
    will be interpolated linearly over the stage duration.

    Attributes:
        name: Human-readable stage name.
        duration: Stage duration in seconds.
        outputs: List of output targets for this stage.

    Example:
        >>> stage = PD16Stage(
        ...     name="Lights On",
        ...     duration=5.0,
        ...     outputs=[
        ...         OutputTarget(output_type=MuxType.OUTPUT_8A, index=0, duty_cycle=100.0),
        ...     ],
        ... )
    """

    name: str
    duration: float = Field(..., gt=0.0)
    outputs: list[OutputTarget] = Field(default_factory=list)

    model_config = {"frozen": True}


class PD16Scenario(BaseModel):
    """A complete PD16 scenario definition.

    Contains metadata and a sequence of stages that define
    output behavior over time.

    Attributes:
        name: Scenario name.
        description: Detailed description.
        stages: Ordered list of stages to execute.
        loop: Whether to repeat the scenario.

    Example:
        >>> scenario = PD16Scenario(
        ...     name="Lights Test",
        ...     description="Test all lighting outputs",
        ...     stages=[stage1, stage2],
        ...     loop=False,
        ... )
    """

    name: str
    description: str = ""
    stages: list[PD16Stage] = Field(default_factory=list)
    loop: bool = False

    model_config = {"frozen": True}


class PD16ScenarioRunner:
    """Runs scenarios through a PD16 simulator.

    Manages execution of multi-stage scenarios, applying output
    states and transitions at the correct times.

    Attributes:
        simulator: The PD16Simulator instance to control.
        is_running: Whether a scenario is currently running.
        current_stage_index: Index of the currently executing stage.

    Example:
        >>> runner = PD16ScenarioRunner(simulator)
        >>> await runner.run(scenario)
    """

    def __init__(
        self,
        simulator: PD16Simulator,
        *,
        tick_rate_hz: float = 50.0,
    ) -> None:
        """Initialize the scenario runner.

        Args:
            simulator: PD16Simulator instance to control.
            tick_rate_hz: Update rate for interpolations (default 50Hz).
        """
        self._simulator = simulator
        self._tick_rate_hz = tick_rate_hz
        self._tick_interval = 1.0 / tick_rate_hz
        self._is_running = False
        self._should_stop = False
        self._current_scenario: PD16Scenario | None = None
        self._current_stage_index = 0

    @property
    def is_running(self) -> bool:
        """Check if a scenario is currently running."""
        return self._is_running

    @property
    def current_scenario(self) -> PD16Scenario | None:
        """Get the currently running scenario."""
        return self._current_scenario

    @property
    def current_stage_index(self) -> int:
        """Get the current stage index."""
        return self._current_stage_index

    def stop(self) -> None:
        """Signal the runner to stop.

        Safe to call even if not running.
        """
        self._should_stop = True

    async def run(self, scenario: PD16Scenario) -> None:
        """Run a complete scenario.

        Executes all stages in sequence, applying output states.
        If loop is True, repeats until stop() is called.

        Args:
            scenario: The scenario to execute.

        Example:
            >>> await runner.run(create_lights_scenario())
        """
        self._current_scenario = scenario
        self._is_running = True
        self._should_stop = False

        try:
            while not self._should_stop:
                for stage_idx, stage in enumerate(scenario.stages):
                    if self._should_stop:
                        break
                    self._current_stage_index = stage_idx
                    await self._run_stage(stage)

                if not scenario.loop:
                    break
        finally:
            self._is_running = False
            self._current_scenario = None

    async def _run_stage(self, stage: PD16Stage) -> None:
        """Execute a single stage.

        Args:
            stage: The stage to execute.
        """
        stage_start = time.monotonic()
        stage_end = stage_start + stage.duration

        # Initial output setup (for non-transitioning outputs)
        for output in stage.outputs:
            if output.from_duty is None:
                # Immediate set - no transition
                self._set_output(output, output.duty_cycle)

                # Apply fault state if specified
                if output.pin_state is not None:
                    self._simulator.inject_fault(
                        output.output_type,
                        output.index,
                        output.pin_state,
                    )

        # Run the stage with interpolation
        while not self._should_stop:
            current_time = time.monotonic()
            if current_time >= stage_end:
                break

            elapsed = current_time - stage_start
            progress = elapsed / stage.duration

            # Apply transitioning outputs
            for output in stage.outputs:
                if output.from_duty is not None:
                    # Linear interpolation
                    duty = output.from_duty + (output.duty_cycle - output.from_duty) * progress
                    self._set_output(output, duty)

            await asyncio.sleep(self._tick_interval)

        # Final state at end of stage
        for output in stage.outputs:
            self._set_output(output, output.duty_cycle)

    def _set_output(self, output: OutputTarget, duty_cycle: float) -> None:
        """Set an output to the specified duty cycle.

        Args:
            output: Output target specification.
            duty_cycle: Duty cycle to set (0-100).
        """
        if output.output_type == MuxType.OUTPUT_25A:
            self._simulator.set_output_25a(output.index, duty_cycle=duty_cycle)
        elif output.output_type == MuxType.OUTPUT_8A:
            self._simulator.set_output_8a(output.index, duty_cycle=duty_cycle)
        elif output.output_type == MuxType.HALF_BRIDGE:
            self._simulator.set_output_hbo(output.index, duty_cycle=duty_cycle)


# =============================================================================
# Built-in Scenario Factory Functions
# =============================================================================


def create_lights_scenario(
    *,
    parking_duration: float = 5.0,
    low_beam_duration: float = 5.0,
    high_beam_duration: float = 5.0,
    turn_signal_duration: float = 10.0,
) -> PD16Scenario:
    """Create a lights demonstration scenario.

    Cycles through various lighting states:
    1. Parking lights on
    2. Low beam headlights
    3. High beam headlights
    4. Turn signals alternating

    Uses 8A outputs:
    - Index 0: Parking lights
    - Index 1: Low beam
    - Index 2: High beam
    - Index 3: Left turn signal
    - Index 4: Right turn signal

    Args:
        parking_duration: Duration of parking lights stage.
        low_beam_duration: Duration of low beam stage.
        high_beam_duration: Duration of high beam stage.
        turn_signal_duration: Duration of turn signal alternation.

    Returns:
        A PD16Scenario for lights demonstration.

    Example:
        >>> scenario = create_lights_scenario(parking_duration=10.0)
        >>> await runner.run(scenario)
    """
    return PD16Scenario(
        name="Lights Demo",
        description="Cycles through parking, low beam, high beam, and turn signals",
        stages=[
            # All lights off
            PD16Stage(
                name="All Off",
                duration=2.0,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=0, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=1, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=2, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=3, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=4, duty_cycle=0.0),
                ],
            ),
            # Parking lights on (dimmed)
            PD16Stage(
                name="Parking Lights",
                duration=parking_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_8A,
                        index=0,
                        duty_cycle=30.0,
                        from_duty=0.0,
                    ),
                ],
            ),
            # Low beam on
            PD16Stage(
                name="Low Beam",
                duration=low_beam_duration,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=0, duty_cycle=30.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=1, duty_cycle=100.0),
                ],
            ),
            # High beam on
            PD16Stage(
                name="High Beam",
                duration=high_beam_duration,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=0, duty_cycle=30.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=1, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=2, duty_cycle=100.0),
                ],
            ),
            # Left turn signal
            PD16Stage(
                name="Left Turn",
                duration=turn_signal_duration / 2,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=2, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=3, duty_cycle=100.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=4, duty_cycle=0.0),
                ],
            ),
            # Right turn signal
            PD16Stage(
                name="Right Turn",
                duration=turn_signal_duration / 2,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=3, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=4, duty_cycle=100.0),
                ],
            ),
            # All off
            PD16Stage(
                name="All Off",
                duration=2.0,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=0, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=1, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=2, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=3, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=4, duty_cycle=0.0),
                ],
            ),
        ],
    )


def create_cooling_scenario(
    *,
    warmup_duration: float = 10.0,
    mid_load_duration: float = 15.0,
    high_load_duration: float = 15.0,
    cooldown_duration: float = 10.0,
) -> PD16Scenario:
    """Create a cooling fan scenario.

    Simulates temperature-based fan control:
    1. Fan off during warmup
    2. Fan at 30% for normal temperature
    3. Fan ramps to 80% as temperature rises
    4. Fan cools down to off

    Uses 25A outputs (appropriate for fan motors):
    - Index 0: Primary cooling fan

    Args:
        warmup_duration: Duration of warmup stage (fan off).
        mid_load_duration: Duration at mid fan speed.
        high_load_duration: Duration at high fan speed.
        cooldown_duration: Duration of cooldown ramp.

    Returns:
        A PD16Scenario for cooling fan demonstration.

    Example:
        >>> scenario = create_cooling_scenario()
        >>> await runner.run(scenario)
    """
    return PD16Scenario(
        name="Cooling Fan",
        description="Simulates temperature-based cooling fan control",
        stages=[
            # Engine warming up - fan off
            PD16Stage(
                name="Warmup",
                duration=warmup_duration,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_25A, index=0, duty_cycle=0.0),
                ],
            ),
            # Normal operating temp - fan at 30%
            PD16Stage(
                name="Normal Temp",
                duration=mid_load_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_25A,
                        index=0,
                        duty_cycle=30.0,
                        from_duty=0.0,
                    ),
                ],
            ),
            # Temperature rising - fan ramps to 80%
            PD16Stage(
                name="High Temp",
                duration=high_load_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_25A,
                        index=0,
                        duty_cycle=80.0,
                        from_duty=30.0,
                    ),
                ],
            ),
            # Cooling down - fan returns to idle
            PD16Stage(
                name="Cooldown",
                duration=cooldown_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_25A,
                        index=0,
                        duty_cycle=0.0,
                        from_duty=80.0,
                    ),
                ],
            ),
        ],
    )


def create_fuel_pump_scenario(
    *,
    prime_duration: float = 3.0,
    pause_duration: float = 2.0,
    run_duration: float = 20.0,
    shutdown_duration: float = 2.0,
) -> PD16Scenario:
    """Create a fuel pump priming and run scenario.

    Simulates typical fuel pump behavior:
    1. Prime pump (100% for a few seconds)
    2. Brief pause (pump off)
    3. Engine running (steady pump operation)
    4. Shutdown (pump off)

    Uses 25A output (fuel pumps draw significant current):
    - Index 1: Fuel pump

    Args:
        prime_duration: Duration of initial priming.
        pause_duration: Duration of pause after prime.
        run_duration: Duration of normal running.
        shutdown_duration: Duration of shutdown.

    Returns:
        A PD16Scenario for fuel pump demonstration.

    Example:
        >>> scenario = create_fuel_pump_scenario(prime_duration=5.0)
        >>> await runner.run(scenario)
    """
    return PD16Scenario(
        name="Fuel Pump",
        description="Fuel pump priming sequence and steady operation",
        stages=[
            # Key on - prime pump
            PD16Stage(
                name="Prime",
                duration=prime_duration,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_25A, index=1, duty_cycle=100.0),
                ],
            ),
            # Prime complete - pump off
            PD16Stage(
                name="Prime Complete",
                duration=pause_duration,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_25A, index=1, duty_cycle=0.0),
                ],
            ),
            # Engine running - steady pump
            PD16Stage(
                name="Running",
                duration=run_duration,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_25A, index=1, duty_cycle=100.0),
                ],
            ),
            # Engine off - pump shutdown
            PD16Stage(
                name="Shutdown",
                duration=shutdown_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_25A,
                        index=1,
                        duty_cycle=0.0,
                        from_duty=100.0,
                    ),
                ],
            ),
        ],
    )


def create_fault_scenario(
    *,
    normal_duration: float = 5.0,
    fault_duration: float = 3.0,
) -> PD16Scenario:
    """Create a fault condition demonstration scenario.

    Cycles through various fault states for testing:
    1. Normal operation
    2. Overcurrent fault
    3. Short circuit fault
    4. Open circuit fault
    5. Return to normal

    Uses 8A output for fault demonstrations:
    - Index 5: Fault test output

    Args:
        normal_duration: Duration of normal operation stages.
        fault_duration: Duration of each fault condition.

    Returns:
        A PD16Scenario for fault demonstration.

    Example:
        >>> scenario = create_fault_scenario()
        >>> await runner.run(scenario)
    """
    return PD16Scenario(
        name="Fault Demo",
        description="Demonstrates various fault conditions",
        stages=[
            # Normal operation
            PD16Stage(
                name="Normal Operation",
                duration=normal_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_8A,
                        index=5,
                        duty_cycle=50.0,
                        pin_state=PinState.OPERATIONAL,
                    ),
                ],
            ),
            # High current warning
            PD16Stage(
                name="High Current",
                duration=fault_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_8A,
                        index=5,
                        duty_cycle=80.0,
                        pin_state=PinState.HIGH_CURRENT,
                    ),
                ],
            ),
            # Overcurrent fault
            PD16Stage(
                name="Overcurrent",
                duration=fault_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_8A,
                        index=5,
                        duty_cycle=100.0,
                        pin_state=PinState.OVER_CURRENT,
                    ),
                ],
            ),
            # Short circuit fault
            PD16Stage(
                name="Short Circuit",
                duration=fault_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_8A,
                        index=5,
                        duty_cycle=0.0,
                        pin_state=PinState.SHORT_CIRCUIT,
                    ),
                ],
            ),
            # Open circuit fault
            PD16Stage(
                name="Open Circuit",
                duration=fault_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_8A,
                        index=5,
                        duty_cycle=0.0,
                        pin_state=PinState.OPEN_CIRCUIT,
                    ),
                ],
            ),
            # Recovery to normal
            PD16Stage(
                name="Recovery",
                duration=normal_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_8A,
                        index=5,
                        duty_cycle=50.0,
                        pin_state=PinState.OPERATIONAL,
                    ),
                ],
            ),
        ],
    )


def create_startup_scenario(
    *,
    boot_duration: float = 2.0,
    init_duration: float = 3.0,
    ready_duration: float = 5.0,
) -> PD16Scenario:
    """Create a PD16 boot sequence scenario.

    Simulates the startup sequence of a PD16:
    1. Boot - all outputs off
    2. Initialization - outputs sequentially test
    3. Ready - normal idle state

    Sequences through multiple outputs to simulate boot self-test.

    Args:
        boot_duration: Duration of boot stage.
        init_duration: Duration of initialization per output.
        ready_duration: Duration of ready state.

    Returns:
        A PD16Scenario for startup demonstration.

    Example:
        >>> scenario = create_startup_scenario()
        >>> await runner.run(scenario)
    """
    return PD16Scenario(
        name="Startup",
        description="PD16 boot sequence with output self-test",
        stages=[
            # Boot - all outputs off
            PD16Stage(
                name="Boot",
                duration=boot_duration,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_25A, index=0, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_25A, index=1, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_25A, index=2, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_25A, index=3, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=0, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=1, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=2, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.HALF_BRIDGE, index=0, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.HALF_BRIDGE, index=1, duty_cycle=0.0),
                ],
            ),
            # Test 25A output 0
            PD16Stage(
                name="Test 25A-0",
                duration=init_duration,
                outputs=[
                    OutputTarget(
                        output_type=MuxType.OUTPUT_25A,
                        index=0,
                        duty_cycle=20.0,
                        from_duty=0.0,
                    ),
                ],
            ),
            # Test 25A output 1
            PD16Stage(
                name="Test 25A-1",
                duration=init_duration,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_25A, index=0, duty_cycle=0.0),
                    OutputTarget(
                        output_type=MuxType.OUTPUT_25A,
                        index=1,
                        duty_cycle=20.0,
                        from_duty=0.0,
                    ),
                ],
            ),
            # Test 8A outputs
            PD16Stage(
                name="Test 8A",
                duration=init_duration,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_25A, index=1, duty_cycle=0.0),
                    OutputTarget(
                        output_type=MuxType.OUTPUT_8A,
                        index=0,
                        duty_cycle=50.0,
                        from_duty=0.0,
                    ),
                    OutputTarget(
                        output_type=MuxType.OUTPUT_8A,
                        index=1,
                        duty_cycle=50.0,
                        from_duty=0.0,
                    ),
                ],
            ),
            # Test half-bridge
            PD16Stage(
                name="Test HBO",
                duration=init_duration,
                outputs=[
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=0, duty_cycle=0.0),
                    OutputTarget(output_type=MuxType.OUTPUT_8A, index=1, duty_cycle=0.0),
                    OutputTarget(
                        output_type=MuxType.HALF_BRIDGE,
                        index=0,
                        duty_cycle=50.0,
                        from_duty=0.0,
                    ),
                ],
            ),
            # Ready - all outputs idle
            PD16Stage(
                name="Ready",
                duration=ready_duration,
                outputs=[
                    OutputTarget(output_type=MuxType.HALF_BRIDGE, index=0, duty_cycle=0.0),
                ],
            ),
        ],
    )
