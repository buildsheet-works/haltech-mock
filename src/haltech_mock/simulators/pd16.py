"""PD16 Power Distribution Module simulator.

This module provides a full-featured simulator for the Haltech PD16 that:
- Transmits status frames (PD16→ECU) at correct rates
- Receives and processes ECU commands (ECU→PD16)
- Simulates realistic current draw based on duty cycles

The PD16 is a slave device that responds to ECU commands. Without
ECU control commands, outputs remain at zero duty cycle.

Example:
    Basic usage with SocketCAN::

        from haltech_mock.simulators.pd16 import PD16Simulator
        from haltech_mock.protocols.pd16 import DeviceID
        from haltech_mock.interfaces import SocketCANInterface

        interface = SocketCANInterface("vcan0")
        sim = PD16Simulator(interface=interface, device_id=DeviceID.A)

        # Manually set an output state
        sim.set_output_25a(0, duty_cycle=50.0, voltage=13.8)

        # Start the simulation loop
        sim.start()
"""

from __future__ import annotations

import asyncio
import contextlib
import random
import time
from typing import TYPE_CHECKING, Any, cast

from haltech_mock.models.pd16 import (
    PD16State,
    PinState,
)
from haltech_mock.models.pd16.enums import MuxType
from haltech_mock.protocols.pd16 import (
    DeviceID,
    FrameType,
    PD16Protocol,
)

if TYPE_CHECKING:
    from haltech_mock.interfaces.base import CANInterface


class PD16Simulator:
    """Simulator for the Haltech PD16 Power Distribution Module.

    Provides realistic simulation of a PD16 device including:
    - Status frame transmission at correct rates (20Hz inputs, 5Hz outputs, etc.)
    - Command reception and processing from ECU
    - Current draw simulation based on duty cycle and configured load
    - Fault injection for testing error handling

    The simulator supports bidirectional communication:
    - TX: Input status, output status, device status, diagnostics
    - RX: Output control, output/input config, system config

    Attributes:
        state: Current PD16 state including all outputs and inputs.
        device_id: The device identifier (A, B, C, or D).
        is_running: Whether the simulator is currently active.

    Example:
        >>> sim = PD16Simulator(interface, device_id=DeviceID.A)
        >>> sim.set_output_25a(0, duty_cycle=75.0)
        >>> await sim.start_async()
    """

    # Transmission rates in Hz
    _INPUT_STATUS_RATE_HZ = 20
    _OUTPUT_STATUS_RATE_HZ = 5
    _DEVICE_STATUS_RATE_HZ = 2
    _DIAGNOSTICS_RATE_HZ = 2

    def __init__(
        self,
        interface: CANInterface,
        device_id: DeviceID = DeviceID.A,
        state: PD16State | None = None,
    ) -> None:
        """Initialize the PD16 simulator.

        Args:
            interface: CAN interface for sending/receiving frames.
            device_id: Device identifier (A, B, C, or D).
            state: Initial state. Creates default if not provided.
        """
        self._interface = interface
        self._device_id = device_id
        self._protocol = PD16Protocol(device_id)
        self._state = state if state is not None else PD16State()
        self._is_running = False
        self._run_task: asyncio.Task[None] | None = None
        self._rx_task: asyncio.Task[None] | None = None
        self._main_task: asyncio.Task[None] | None = None

        # Timing state
        self._last_input_status_time = 0.0
        self._last_output_status_time = 0.0
        self._last_device_status_time = 0.0
        self._last_diagnostics_time = 0.0
        self._diagnostics_mux_index = 0

        # Current output indices for cycling through multiplexed frames
        self._input_status_index = 0
        self._output_status_index = 0

        # Base load currents for current simulation (amps)
        self._base_loads_25a: list[float] = [5.0, 5.0, 5.0, 5.0]
        self._base_loads_8a: list[float] = [2.0] * 10
        self._base_loads_hbo: list[float] = [3.0, 3.0]

        # Track on_time
        self._start_time = time.monotonic()

    @property
    def state(self) -> PD16State:
        """Get the current PD16 state."""
        return self._state

    @property
    def device_id(self) -> DeviceID:
        """Get the device identifier."""
        return self._device_id

    @property
    def is_running(self) -> bool:
        """Check if the simulator is running."""
        return self._is_running

    # =========================================================================
    # State manipulation methods
    # =========================================================================

    def set_output_25a(
        self,
        index: int,
        *,
        duty_cycle: float | None = None,
        frequency: int | None = None,
        voltage: float | None = None,
        pin_state: PinState | None = None,
    ) -> None:
        """Set state for a 25A output.

        Args:
            index: Output index (0-3).
            duty_cycle: Duty cycle percentage (0-100).
            frequency: PWM frequency in Hz.
            voltage: Output voltage in volts.
            pin_state: Output pin state.

        Raises:
            IndexError: If index is out of range.
        """
        if not 0 <= index < 4:
            msg = f"25A output index must be 0-3, got {index}"
            raise IndexError(msg)

        current = self._state.outputs_25a[index]
        updates: dict[str, float | int | PinState] = {}

        if duty_cycle is not None:
            updates["duty_cycle"] = duty_cycle
        if frequency is not None:
            updates["frequency"] = frequency
        if voltage is not None:
            updates["voltage"] = voltage
        if pin_state is not None:
            updates["pin_state"] = pin_state

        if updates:
            new_output = current.model_copy(update=updates)
            outputs = list(self._state.outputs_25a)
            outputs[index] = new_output
            self._state = self._state.model_copy(update={"outputs_25a": tuple(outputs)})

    def set_output_8a(
        self,
        index: int,
        *,
        duty_cycle: float | None = None,
        frequency: int | None = None,
        voltage: float | None = None,
        pin_state: PinState | None = None,
    ) -> None:
        """Set state for an 8A output.

        Args:
            index: Output index (0-9).
            duty_cycle: Duty cycle percentage (0-100).
            frequency: PWM frequency in Hz.
            voltage: Output voltage in volts.
            pin_state: Output pin state.

        Raises:
            IndexError: If index is out of range.
        """
        if not 0 <= index < 10:
            msg = f"8A output index must be 0-9, got {index}"
            raise IndexError(msg)

        current = self._state.outputs_8a[index]
        updates: dict[str, float | int | PinState] = {}

        if duty_cycle is not None:
            updates["duty_cycle"] = duty_cycle
        if frequency is not None:
            updates["frequency"] = frequency
        if voltage is not None:
            updates["voltage"] = voltage
        if pin_state is not None:
            updates["pin_state"] = pin_state

        if updates:
            new_output = current.model_copy(update=updates)
            outputs = list(self._state.outputs_8a)
            outputs[index] = new_output
            self._state = self._state.model_copy(update={"outputs_8a": tuple(outputs)})

    def set_output_hbo(
        self,
        index: int,
        *,
        duty_cycle: float | None = None,
        frequency: int | None = None,
        voltage: float | None = None,
        pin_state: PinState | None = None,
    ) -> None:
        """Set state for a half-bridge output.

        Args:
            index: Output index (0-1).
            duty_cycle: Duty cycle percentage (0-100).
            frequency: PWM frequency in Hz.
            voltage: Output voltage in volts.
            pin_state: Output pin state.

        Raises:
            IndexError: If index is out of range.
        """
        if not 0 <= index < 2:
            msg = f"HBO index must be 0-1, got {index}"
            raise IndexError(msg)

        current = self._state.outputs_hbo[index]
        updates: dict[str, float | int | PinState] = {}

        if duty_cycle is not None:
            updates["duty_cycle"] = duty_cycle
        if frequency is not None:
            updates["frequency"] = frequency
        if voltage is not None:
            updates["voltage"] = voltage
        if pin_state is not None:
            updates["pin_state"] = pin_state

        if updates:
            new_output = current.model_copy(update=updates)
            outputs = list(self._state.outputs_hbo)
            outputs[index] = new_output
            self._state = self._state.model_copy(update={"outputs_hbo": tuple(outputs)})

    def set_input_spi(
        self,
        index: int,
        *,
        state: bool | None = None,
        voltage: float | None = None,
        duty_cycle: float | None = None,
        frequency: int | None = None,
    ) -> None:
        """Set state for an SPI input.

        Args:
            index: Input index (0-3).
            state: Digital state.
            voltage: Measured voltage.
            duty_cycle: Measured duty cycle.
            frequency: Measured frequency.

        Raises:
            IndexError: If index is out of range.
        """
        if not 0 <= index < 4:
            msg = f"SPI input index must be 0-3, got {index}"
            raise IndexError(msg)

        current = self._state.inputs_spi[index]
        updates: dict[str, bool | float | int] = {}

        if state is not None:
            updates["state"] = state
        if voltage is not None:
            updates["voltage"] = voltage
        if duty_cycle is not None:
            updates["duty_cycle"] = duty_cycle
        if frequency is not None:
            updates["frequency"] = frequency

        if updates:
            new_input = current.model_copy(update=updates)
            inputs = list(self._state.inputs_spi)
            inputs[index] = new_input
            self._state = self._state.model_copy(update={"inputs_spi": tuple(inputs)})

    def set_input_avi(
        self,
        index: int,
        *,
        state: bool | None = None,
        voltage: float | None = None,
    ) -> None:
        """Set state for an AVI input.

        Args:
            index: Input index (0-3).
            state: Digital state.
            voltage: Measured voltage.

        Raises:
            IndexError: If index is out of range.
        """
        if not 0 <= index < 4:
            msg = f"AVI input index must be 0-3, got {index}"
            raise IndexError(msg)

        current = self._state.inputs_avi[index]
        updates: dict[str, bool | float] = {}

        if state is not None:
            updates["state"] = state
        if voltage is not None:
            updates["voltage"] = voltage

        if updates:
            new_input = current.model_copy(update=updates)
            inputs = list(self._state.inputs_avi)
            inputs[index] = new_input
            self._state = self._state.model_copy(update={"inputs_avi": tuple(inputs)})

    def inject_fault(
        self,
        output_type: MuxType,
        index: int,
        pin_state: PinState,
    ) -> None:
        """Inject a fault condition on an output.

        Args:
            output_type: Type of output (OUTPUT_25A, OUTPUT_8A, or HALF_BRIDGE).
            index: Output index.
            pin_state: Fault state to inject.

        Raises:
            ValueError: If output type is not an output.
            IndexError: If index is out of range.
        """
        if output_type == MuxType.OUTPUT_25A:
            self.set_output_25a(index, pin_state=pin_state)
        elif output_type == MuxType.OUTPUT_8A:
            self.set_output_8a(index, pin_state=pin_state)
        elif output_type == MuxType.HALF_BRIDGE:
            self.set_output_hbo(index, pin_state=pin_state)
        else:
            msg = f"Cannot inject fault on type: {output_type}"
            raise ValueError(msg)

    def set_base_load(
        self,
        output_type: MuxType,
        index: int,
        current_amps: float,
    ) -> None:
        """Set the base load current for an output.

        The base load is used to calculate simulated current draw
        based on duty cycle: actual = base_load * (duty/100) * noise.

        Args:
            output_type: Type of output.
            index: Output index.
            current_amps: Base load current in amps.

        Raises:
            ValueError: If output type is not an output.
            IndexError: If index is out of range.
        """
        if output_type == MuxType.OUTPUT_25A:
            if not 0 <= index < 4:
                msg = f"25A output index must be 0-3, got {index}"
                raise IndexError(msg)
            self._base_loads_25a[index] = current_amps
        elif output_type == MuxType.OUTPUT_8A:
            if not 0 <= index < 10:
                msg = f"8A output index must be 0-9, got {index}"
                raise IndexError(msg)
            self._base_loads_8a[index] = current_amps
        elif output_type == MuxType.HALF_BRIDGE:
            if not 0 <= index < 2:
                msg = f"HBO index must be 0-1, got {index}"
                raise IndexError(msg)
            self._base_loads_hbo[index] = current_amps
        else:
            msg = f"Cannot set base load on type: {output_type}"
            raise ValueError(msg)

    # =========================================================================
    # Current simulation
    # =========================================================================

    def _calculate_current(self, duty_cycle: float, base_load: float) -> float:
        """Calculate simulated current draw.

        Uses the formula: current = base_load * (duty/100) * random(0.95, 1.05)

        Args:
            duty_cycle: Duty cycle percentage (0-100).
            base_load: Base load current in amps.

        Returns:
            Simulated current in amps.
        """
        if duty_cycle <= 0:
            return 0.0
        noise = random.uniform(0.95, 1.05)
        return base_load * (duty_cycle / 100.0) * noise

    def _update_currents(self) -> None:
        """Update all output currents based on duty cycles."""
        # Update 25A outputs
        outputs_25a = list(self._state.outputs_25a)
        for i, output in enumerate(outputs_25a):
            if output.pin_state == PinState.OPERATIONAL:
                current = self._calculate_current(output.duty_cycle, self._base_loads_25a[i])
                # 25A outputs have both high and low side current
                outputs_25a[i] = output.model_copy(
                    update={
                        "high_side_current": current,
                        "low_side_current": current * random.uniform(0.98, 1.02),
                    }
                )

        # Update 8A outputs
        outputs_8a = list(self._state.outputs_8a)
        for i, output_8a in enumerate(outputs_8a):
            if output_8a.pin_state == PinState.OPERATIONAL:
                current = self._calculate_current(output_8a.duty_cycle, self._base_loads_8a[i])
                outputs_8a[i] = output_8a.model_copy(update={"current": current})

        # Update HBO outputs
        outputs_hbo = list(self._state.outputs_hbo)
        for i, output_hbo in enumerate(outputs_hbo):
            if output_hbo.pin_state == PinState.OPERATIONAL:
                current = self._calculate_current(output_hbo.duty_cycle, self._base_loads_hbo[i])
                outputs_hbo[i] = output_hbo.model_copy(
                    update={
                        "high_side_current": current,
                        "low_side_current": current * random.uniform(0.98, 1.02),
                    }
                )

        self._state = self._state.model_copy(
            update={
                "outputs_25a": tuple(outputs_25a),
                "outputs_8a": tuple(outputs_8a),
                "outputs_hbo": tuple(outputs_hbo),
            }
        )

    def _update_diagnostics(self) -> None:
        """Update diagnostics with current on-time."""
        elapsed = int(time.monotonic() - self._start_time)
        diagnostics = self._state.diagnostics.model_copy(update={"on_time_seconds": elapsed})
        self._state = self._state.model_copy(update={"diagnostics": diagnostics})

    # =========================================================================
    # TX: Status frame transmission
    # =========================================================================

    def _send_input_status(self) -> None:
        """Send input status frames (20Hz cycle through all inputs)."""
        # Cycle through 4 SPI + 4 AVI inputs
        if self._input_status_index < 4:
            # SPI input
            spi_state = self._state.inputs_spi[self._input_status_index]
            can_id, data = self._protocol.encode_input_status_spi(
                self._input_status_index, spi_state
            )
        else:
            # AVI input
            avi_index = self._input_status_index - 4
            avi_state = self._state.inputs_avi[avi_index]
            can_id, data = self._protocol.encode_input_status_avi(avi_index, avi_state)

        self._interface.send(can_id, data)
        self._input_status_index = (self._input_status_index + 1) % 8

    def _send_output_status(self) -> None:
        """Send output status frames (5Hz cycle through all outputs)."""
        # Cycle through 4 x 25A + 10 x 8A + 2 x HBO = 16 outputs
        can_id: int
        data: bytes

        if self._output_status_index < 4:
            # 25A output
            output_25a = self._state.outputs_25a[self._output_status_index]
            can_id, data = self._protocol.encode_output_status_25a(
                self._output_status_index, output_25a
            )
        elif self._output_status_index < 14:
            # 8A output
            index_8a = self._output_status_index - 4
            output_8a = self._state.outputs_8a[index_8a]
            can_id, data = self._protocol.encode_output_status_8a(index_8a, output_8a)
        else:
            # HBO output
            index_hbo = self._output_status_index - 14
            output_hbo = self._state.outputs_hbo[index_hbo]
            can_id, data = self._protocol.encode_output_status_hbo(index_hbo, output_hbo)

        self._interface.send(can_id, data)
        self._output_status_index = (self._output_status_index + 1) % 16

    def _send_device_status(self) -> None:
        """Send device status frame (2Hz)."""
        can_id, data = self._protocol.encode_device_status(self._state.device_info)
        self._interface.send(can_id, data)

    def _send_diagnostics(self) -> None:
        """Send diagnostics frame (2Hz, cycling through 6 variants)."""
        self._update_diagnostics()

        if self._diagnostics_mux_index == 0:
            can_id, data = self._protocol.encode_diagnostics_voltages(self._state.diagnostics)
        elif self._diagnostics_mux_index == 1:
            can_id, data = self._protocol.encode_diagnostics_internal_voltages(
                self._state.diagnostics
            )
        elif self._diagnostics_mux_index == 2:
            can_id, data = self._protocol.encode_diagnostics_more_voltages(self._state.diagnostics)
        elif self._diagnostics_mux_index == 3:
            can_id, data = self._protocol.encode_diagnostics_temperatures(self._state.diagnostics)
        elif self._diagnostics_mux_index == 4:
            can_id, data = self._protocol.encode_diagnostics_battery(self._state.diagnostics)
        else:
            can_id, data = self._protocol.encode_diagnostics_serial(self._state.device_info)

        self._interface.send(can_id, data)
        self._diagnostics_mux_index = (self._diagnostics_mux_index + 1) % 6

    # =========================================================================
    # RX: Command processing
    # =========================================================================

    def _process_output_control(self, data: bytes) -> None:
        """Process output control command from ECU.

        Args:
            data: 8-byte frame data.
        """
        decoded = self._protocol.decode_output_control(data)

        if decoded.mux_type == MuxType.OUTPUT_25A:
            self.set_output_25a(
                decoded.index,
                duty_cycle=decoded.duty_cycle,
                frequency=decoded.frequency,
            )
        elif decoded.mux_type == MuxType.OUTPUT_8A:
            self.set_output_8a(
                decoded.index,
                duty_cycle=decoded.duty_cycle,
                frequency=decoded.frequency,
            )
        elif decoded.mux_type == MuxType.HALF_BRIDGE:
            self.set_output_hbo(
                decoded.index,
                duty_cycle=decoded.duty_cycle,
                frequency=decoded.frequency,
            )

    def _process_received_frame(self, can_id: int, data: bytes) -> None:
        """Process a received CAN frame.

        Args:
            can_id: CAN arbitration ID.
            data: Frame data.
        """
        frame_type = self._protocol.get_frame_type(can_id)

        if frame_type == FrameType.OUTPUT_CONTROL:
            self._process_output_control(data)
        # Additional frame types can be added here:
        # elif frame_type == FrameType.OUTPUT_CONFIG:
        #     self._process_output_config(data)
        # elif frame_type == FrameType.SYSTEM_CONFIG:
        #     self._process_system_config(data)

    # =========================================================================
    # Main loop
    # =========================================================================

    def _run_tx_once(self, current_time: float) -> None:
        """Run one iteration of TX frame transmission.

        Args:
            current_time: Current monotonic time.
        """
        # Update currents before sending status
        self._update_currents()

        # Input status at 20Hz
        input_interval = 1.0 / self._INPUT_STATUS_RATE_HZ
        if current_time - self._last_input_status_time >= input_interval:
            self._send_input_status()
            self._last_input_status_time = current_time

        # Output status at 5Hz
        output_interval = 1.0 / self._OUTPUT_STATUS_RATE_HZ
        if current_time - self._last_output_status_time >= output_interval:
            self._send_output_status()
            self._last_output_status_time = current_time

        # Device status at 2Hz
        device_interval = 1.0 / self._DEVICE_STATUS_RATE_HZ
        if current_time - self._last_device_status_time >= device_interval:
            self._send_device_status()
            self._last_device_status_time = current_time

        # Diagnostics at 2Hz
        diag_interval = 1.0 / self._DIAGNOSTICS_RATE_HZ
        if current_time - self._last_diagnostics_time >= diag_interval:
            self._send_diagnostics()
            self._last_diagnostics_time = current_time

    async def _tx_loop(self) -> None:
        """Async TX loop for frame transmission."""
        min_interval = 1.0 / max(
            self._INPUT_STATUS_RATE_HZ,
            self._OUTPUT_STATUS_RATE_HZ,
            self._DEVICE_STATUS_RATE_HZ,
            self._DIAGNOSTICS_RATE_HZ,
        )

        while self._is_running:
            current_time = time.monotonic()
            self._run_tx_once(current_time)
            await asyncio.sleep(min_interval / 2)

    async def _rx_loop(self) -> None:
        """Async RX loop for command reception.

        Note: Requires the interface to support async receive.
        Falls back to polling if not available.
        """
        while self._is_running:
            # Check if interface has async receive method
            # Cast to Any to allow dynamic method access
            interface_any = cast("Any", self._interface)
            if hasattr(self._interface, "receive_async"):
                try:
                    can_id, data = await interface_any.receive_async()
                    if self._protocol.is_pd16_frame(can_id):
                        self._process_received_frame(can_id, data)
                except TimeoutError:
                    pass
            elif hasattr(self._interface, "receive"):
                # Polling fallback with short sleep
                try:
                    result = interface_any.receive(timeout=0.01)
                    if result is not None:
                        can_id, data = result
                        if self._protocol.is_pd16_frame(can_id):
                            self._process_received_frame(can_id, data)
                except TimeoutError:
                    pass
                await asyncio.sleep(0.01)
            else:
                # Interface doesn't support receiving
                await asyncio.sleep(0.1)

    async def _run_loop(self) -> None:
        """Main async loop combining TX and RX."""
        # Start both loops concurrently
        self._run_task = asyncio.create_task(self._tx_loop())
        self._rx_task = asyncio.create_task(self._rx_loop())

        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.gather(self._run_task, self._rx_task)

    def start(self) -> None:
        """Start the simulator synchronously.

        Blocks until stop() is called from another thread or signal.
        For async usage, use start_async() instead.
        """
        self._is_running = True
        self._start_time = time.monotonic()
        try:
            asyncio.run(self._run_loop())
        except KeyboardInterrupt:
            pass
        finally:
            self._is_running = False

    async def start_async(self) -> None:
        """Start the simulator asynchronously.

        Returns immediately after starting the background tasks.
        Call stop() to stop the simulator.
        """
        self._is_running = True
        self._start_time = time.monotonic()
        self._main_task = asyncio.create_task(self._run_loop())

    def stop(self) -> None:
        """Stop the simulator.

        Signals all loops to exit. Safe to call even if not running.
        """
        self._is_running = False
        if self._main_task is not None:
            self._main_task.cancel()
            self._main_task = None
        if self._run_task is not None:
            self._run_task.cancel()
            self._run_task = None
        if self._rx_task is not None:
            self._rx_task.cancel()
            self._rx_task = None

    def __enter__(self) -> PD16Simulator:
        """Context manager entry."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        """Context manager exit - ensures simulator is stopped."""
        self.stop()
        self._interface.close()
