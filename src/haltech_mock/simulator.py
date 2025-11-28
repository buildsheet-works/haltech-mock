"""Main simulator for generating Haltech CAN bus data.

This module provides the core HaltechSimulator class that orchestrates
frame generation and transmission. It manages engine state, schedules
frames at their correct rates, and provides APIs for manual control
and scenario playback.

Example:
    Basic usage with stdout interface::

        from haltech_mock import HaltechSimulator
        from haltech_mock.interfaces import StdoutInterface

        interface = StdoutInterface()
        sim = HaltechSimulator(interface=interface)
        sim.set_channel("RPM", 3500)
        sim.start()
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from typing import TYPE_CHECKING

from haltech_mock.models.channel import BitFieldDefinition, ChannelDefinition
from haltech_mock.models.engine_state import EngineState
from haltech_mock.protocol import Encoder, load_protocol

if TYPE_CHECKING:
    from haltech_mock.interfaces.base import CANInterface
    from haltech_mock.models.protocol import ProtocolDefinition


class FrameScheduler:
    """Schedules CAN frame transmission at correct rates.

    Groups frames by their transmission rate and manages timing to ensure
    frames are sent at the correct frequency (50Hz, 20Hz, 10Hz, 5Hz).

    Attributes:
        frames_by_rate: Dictionary mapping rate_hz to list of frame IDs.
    """

    def __init__(self, protocol: ProtocolDefinition) -> None:
        """Initialize the frame scheduler.

        Args:
            protocol: Protocol definition containing frame rates.
        """
        self._protocol = protocol
        self._frames_by_rate: dict[int, list[str]] = defaultdict(list)
        self._last_send_time: dict[int, float] = {}

        # Group frames by their transmission rate
        # Initialize last_send_time to -inf so first call to should_send returns True
        for frame_id, frame in protocol.frames.items():
            self._frames_by_rate[frame.rate_hz].append(frame_id)
            self._last_send_time[frame.rate_hz] = float("-inf")

    @property
    def frames_by_rate(self) -> dict[int, list[str]]:
        """Get frames grouped by transmission rate."""
        return dict(self._frames_by_rate)

    def get_rates(self) -> list[int]:
        """Get all unique transmission rates.

        Returns:
            List of rates in Hz (e.g., [50, 20, 10, 5]).
        """
        return sorted(self._frames_by_rate.keys(), reverse=True)

    def get_frames_for_rate(self, rate_hz: int) -> list[str]:
        """Get frame IDs that transmit at a specific rate.

        Args:
            rate_hz: Transmission rate in Hz.

        Returns:
            List of frame IDs (e.g., ["0x360", "0x361"]).
        """
        return self._frames_by_rate.get(rate_hz, [])

    def should_send(self, rate_hz: int, current_time: float) -> bool:
        """Check if frames at this rate should be sent now.

        Args:
            rate_hz: Transmission rate to check.
            current_time: Current time in seconds.

        Returns:
            True if enough time has passed since last transmission.
        """
        interval = 1.0 / rate_hz
        last_time = self._last_send_time.get(rate_hz, 0.0)
        return (current_time - last_time) >= interval

    def mark_sent(self, rate_hz: int, current_time: float) -> None:
        """Mark that frames at this rate were just sent.

        Args:
            rate_hz: Transmission rate that was sent.
            current_time: Current time in seconds.
        """
        self._last_send_time[rate_hz] = current_time

    def reset(self) -> None:
        """Reset all timing state."""
        for rate in self._last_send_time:
            self._last_send_time[rate] = float("-inf")


class HaltechSimulator:
    """Main simulator for generating Haltech CAN bus data.

    Orchestrates the generation and transmission of CAN frames that
    simulate a Haltech ECU. Supports both manual channel control and
    automated scenario playback.

    Attributes:
        state: Current engine state with all channel values.
        is_running: Whether the simulator is currently active.

    Example:
        >>> from haltech_mock.interfaces import StdoutInterface
        >>> sim = HaltechSimulator(interface=StdoutInterface())
        >>> sim.set_channel("RPM", 3500)
        >>> sim.set_channel("Coolant Temperature", 85, units="C")
        >>> sim.start()
    """

    def __init__(
        self,
        interface: CANInterface,
        protocol: ProtocolDefinition | None = None,
    ) -> None:
        """Initialize the simulator.

        Args:
            interface: CAN interface for transmitting frames.
            protocol: Protocol definition. Loads default if not specified.
        """
        self._interface = interface
        self._protocol = protocol or load_protocol()
        self._encoder = Encoder(self._protocol)
        self._scheduler = FrameScheduler(self._protocol)
        self._state = EngineState()
        self._is_running = False
        self._run_task: asyncio.Task[None] | None = None

        # Build channel name to state attribute mapping
        self._channel_map = self._build_channel_map()

    def _build_channel_map(self) -> dict[str, str]:
        """Build mapping from channel names to state attributes.

        Maps all 167 protocol channels to their corresponding EngineState attributes.

        Returns:
            Dictionary mapping channel names to EngineState attribute names.
        """
        return {
            # ==================================================================
            # ENGINE CORE (0x360-0x362)
            # ==================================================================
            "RPM": "rpm",
            "Manifold Pressure": "manifold_pressure_kpa",
            "Throttle Position": "throttle_position",
            "Coolant Pressure": "coolant_pressure_kpa",
            "Fuel Pressure": "fuel_pressure_kpa",
            "Oil Pressure": "oil_pressure_kpa",
            "Engine Demand": "engine_demand",
            "Wastegate Pressure": "wastegate_pressure_kpa",
            "Injector Duty Cycle Primary": "injector_duty_primary",
            "Injector Duty Cycle Secondary": "injector_duty_secondary",
            "Ignition Angle Leading": "ignition_angle",
            # ==================================================================
            # WHEEL DYNAMICS (0x363)
            # ==================================================================
            "Wheel Slip": "wheel_slip",
            "Wheel Diff": "wheel_diff",
            "Engine Acceleration": "engine_acceleration",
            "Manifold Pressure 2": "manifold_pressure_2_kpa",
            # ==================================================================
            # WIDEBAND LAMBDA (0x368, 0x3EE, 0x3EF, 0x470)
            # ==================================================================
            "Wideband Lambda 1": "wideband_lambda_1",
            "Wideband Lambda 2": "wideband_lambda_2",
            "Wideband Lambda 3": "wideband_lambda_3",
            "Wideband Lambda 4": "wideband_lambda_4",
            "Wideband Lambda 5": "wideband_lambda_5",
            "Wideband Lambda 6": "wideband_lambda_6",
            "Wideband Lambda 7": "wideband_lambda_7",
            "Wideband Lambda 8": "wideband_lambda_8",
            "Wideband Lambda 9": "wideband_lambda_9",
            "Wideband Lambda 10": "wideband_lambda_10",
            "Wideband Lambda 11": "wideband_lambda_11",
            "Wideband Lambda 12": "wideband_lambda_12",
            "Wideband Overall": "wideband_overall",
            "Wideband Bank 1": "wideband_bank_1",
            "Wideband Bank 2": "wideband_bank_2",
            "Target Lambda": "target_lambda",
            # ==================================================================
            # TRIGGER DIAGNOSTICS (0x369)
            # ==================================================================
            "Trigger Error Count": "trigger_error_count",
            "Trigger Counter": "trigger_counter",
            "Trigger Sync Level": "trigger_sync_level",
            # ==================================================================
            # KNOCK (0x36A)
            # ==================================================================
            "Knock Level 1": "knock_level_1",
            "Knock Level 2": "knock_level_2",
            "Knock Retard Bank 1": "knock_retard_bank_1",
            "Knock Retard Bank 2": "knock_retard_bank_2",
            # ==================================================================
            # AUXILIARY SENSORS (0x36B, 0x3E6)
            # ==================================================================
            "Brake Pressure": "brake_pressure_kpa",
            "NOS Pressure 1": "nos_pressure_1",
            "NOS Pressure 2": "nos_pressure_2",
            "NOS Pressure 3": "nos_pressure_3",
            "NOS Pressure 4": "nos_pressure_4",
            "Turbo Speed 1": "turbo_speed_1",
            "Turbo Speed 2": "turbo_speed_2",
            "Lateral G": "lateral_g",
            "Longitudinal G": "longitudinal_g",
            # ==================================================================
            # WHEEL SPEEDS (0x36C, 0x36D)
            # ==================================================================
            "Wheel Speed FL": "wheel_speed_fl_kmh",
            "Wheel Speed FR": "wheel_speed_fr_kmh",
            "Wheel Speed RL": "wheel_speed_rl_kmh",
            "Wheel Speed RR": "wheel_speed_rr_kmh",
            "Wheel Speed Front Avg": "wheel_speed_front_avg_kmh",
            "Wheel Speed Rear Avg": "wheel_speed_rear_avg_kmh",
            # ==================================================================
            # CAM ANGLES (0x36D, 0x370)
            # ==================================================================
            "Exhaust Cam Angle 1": "exhaust_cam_angle_1",
            "Exhaust Cam Angle 2": "exhaust_cam_angle_2",
            "Intake Cam Angle 1": "intake_cam_angle_1",
            "Intake Cam Angle 2": "intake_cam_angle_2",
            # ==================================================================
            # LAUNCH CONTROL (0x36E)
            # ==================================================================
            "Engine Limiting Active": "engine_limiting_active",
            "Launch Control Ignition Retard": "launch_control_ignition_retard",
            "Launch Control Fuel Enrich": "launch_control_fuel_enrich",
            # ==================================================================
            # BOOST & OUTPUTS (0x36F)
            # ==================================================================
            "Generic Output 1 Duty": "generic_output_1_duty",
            "Boost Control Output": "boost_control_output",
            "Timed Duty Output 1": "timed_duty_output_1",
            "Timed Duty Output 2": "timed_duty_output_2",
            # ==================================================================
            # VEHICLE SPEED & GEAR (0x370, 0x470)
            # ==================================================================
            "Vehicle Speed": "vehicle_speed_kmh",
            "Gear": "gear",
            "Gear Selector Position": "gear_selector_position",
            "Current Gear": "current_gear",
            # ==================================================================
            # FUEL FLOW (0x371)
            # ==================================================================
            "Fuel Flow": "fuel_flow",
            "Fuel Flow Return": "fuel_flow_return",
            # ==================================================================
            # BATTERY & BOOST TARGET (0x372)
            # ==================================================================
            "Battery Voltage": "battery_voltage",
            "Target Boost Level": "target_boost_level_kpa",
            "Barometric Pressure": "barometric_pressure_kpa",
            # ==================================================================
            # EGT (0x373, 0x374, 0x375)
            # ==================================================================
            "EGT 1": "egt_1_k",
            "EGT 2": "egt_2_k",
            "EGT 3": "egt_3_k",
            "EGT 4": "egt_4_k",
            "EGT 5": "egt_5_k",
            "EGT 6": "egt_6_k",
            "EGT 7": "egt_7_k",
            "EGT 8": "egt_8_k",
            "EGT 9": "egt_9_k",
            "EGT 10": "egt_10_k",
            "EGT 11": "egt_11_k",
            "EGT 12": "egt_12_k",
            # ==================================================================
            # AMBIENT CONDITIONS (0x376)
            # ==================================================================
            "Ambient Air Temperature": "ambient_temp_k",
            "Relative Humidity": "relative_humidity",
            "Specific Humidity": "specific_humidity",
            "Absolute Humidity": "absolute_humidity",
            # ==================================================================
            # TEMPERATURES (0x3E0, 0x3E1)
            # ==================================================================
            "Coolant Temperature": "coolant_temp_k",
            "Air Temperature": "air_temp_k",
            "Fuel Temperature": "fuel_temp_k",
            "Oil Temperature": "oil_temp_k",
            "Gearbox Oil Temperature": "gearbox_oil_temp_k",
            "Diff Oil Temperature": "diff_oil_temp_k",
            # ==================================================================
            # FUEL (0x3E1, 0x3E2, 0x3E3)
            # ==================================================================
            "Fuel Composition": "fuel_composition",
            "Fuel Level": "fuel_level",
            "Fuel Trim Short Bank 1": "fuel_trim_short_bank_1",
            "Fuel Trim Short Bank 2": "fuel_trim_short_bank_2",
            "Fuel Trim Long Bank 1": "fuel_trim_long_bank_1",
            "Fuel Trim Long Bank 2": "fuel_trim_long_bank_2",
            # ==================================================================
            # STATUS FLAGS (0x3E4) - Bit fields
            # ==================================================================
            "Neutral Switch": "neutral_switch",
            "Reverse Switch": "reverse_switch",
            "Gear Switch": "gear_switch",
            "Decel Cut Active": "decel_cut_active",
            "Transient Throttle Active": "transient_throttle_active",
            "Brake Pedal Switch": "brake_switch",
            "Clutch Switch": "clutch_switch",
            "Oil Pressure Light": "oil_pressure_warning",
            "Launch Control Active": "launch_control_active",
            "Launch Control Switch": "launch_control_switch",
            "Aux RPM Limiter Active": "aux_rpm_limiter_active",
            "Flat Shift Switch": "flat_shift_switch",
            "Torque Reduction Active": "torque_reduction_active",
            "Traction Control Active": "traction_control_active",
            "Traction Control Enabled": "traction_control_enabled",
            "AC Request": "ac_request",
            "AC Output": "ac_output",
            "Thermo Fan 1": "thermo_fan_1",
            "Thermo Fan 2": "thermo_fan_2",
            "Thermo Fan 3": "thermo_fan_3",
            "Thermo Fan 4": "thermo_fan_4",
            "Check Engine Light": "check_engine",
            "Battery Light": "battery_warning",
            # ==================================================================
            # TRIM POTS & IGNITION (0x3E4, 0x3E5)
            # ==================================================================
            "Rotary Trim Pot 1": "rotary_trim_pot_1",
            "Rotary Trim Pot 2": "rotary_trim_pot_2",
            "Rotary Trim Pot 3": "rotary_trim_pot_3",
            "Ignition Switch": "ignition_on",
            "Turbo Timer Time Remaining": "turbo_timer_time_remaining",
            "Turbo Timer Engine Time Remaining": "turbo_timer_engine_time_remaining",
            "Steering Wheel Angle": "steering_wheel_angle",
            "Driveshaft RPM": "driveshaft_rpm",
            # ==================================================================
            # GENERIC SENSORS (0x3E7, 0x3E8, 0x3E9)
            # ==================================================================
            "Generic Sensor 1": "generic_sensor_1",
            "Generic Sensor 2": "generic_sensor_2",
            "Generic Sensor 3": "generic_sensor_3",
            "Generic Sensor 4": "generic_sensor_4",
            "Generic Sensor 5": "generic_sensor_5",
            "Generic Sensor 6": "generic_sensor_6",
            "Generic Sensor 7": "generic_sensor_7",
            "Generic Sensor 8": "generic_sensor_8",
            "Generic Sensor 9": "generic_sensor_9",
            "Generic Sensor 10": "generic_sensor_10",
            "Torque Management Knob": "torque_management_knob",
            # ==================================================================
            # NOS STATUS (0x3E9)
            # ==================================================================
            "NOS Stage 1 Output": "nos_stage_1_output",
            "NOS Stage 2 Output": "nos_stage_2_output",
            "NOS Stage 3 Output": "nos_stage_3_output",
            "NOS Stage 4 Output": "nos_stage_4_output",
            "NOS Stage 5 Output": "nos_stage_5_output",
            "NOS Stage 6 Output": "nos_stage_6_output",
            # ==================================================================
            # ADDITIONAL PRESSURES (0x3EA)
            # ==================================================================
            "Gearbox Line Pressure": "gearbox_line_pressure_kpa",
            "Injector Duty Cycle Stage 3": "injector_duty_stage_3",
            "Injector Duty Cycle Stage 4": "injector_duty_stage_4",
            "Crankcase Pressure": "crankcase_pressure_kpa",
            # ==================================================================
            # RACE TIMER & IGNITION BANKS (0x3EB)
            # ==================================================================
            "Race Timer": "race_timer_ms",
            "Ignition Angle Bank 1": "ignition_angle_bank_1",
            "Ignition Angle Bank 2": "ignition_angle_bank_2",
            # ==================================================================
            # TORQUE MANAGEMENT (0x3EC, 0x3ED)
            # ==================================================================
            "Torque Mgmt Driveshaft RPM Target": "torque_mgmt_driveshaft_rpm_target",
            "Torque Mgmt Driveshaft RPM Error": "torque_mgmt_driveshaft_rpm_error",
            "Torque Mgmt Ignition Correction": "torque_mgmt_ignition_correction",
            "Torque Mgmt Timed Ignition Correction": "torque_mgmt_timed_ignition_correction",
            "Torque Mgmt Combined Ignition Correction": "torque_mgmt_combined_ignition_correction",
            # ==================================================================
            # PEDAL & CRUISE (0x471, 0x472)
            # ==================================================================
            "Injector Pressure Differential": "injector_pressure_differential_kpa",
            "Accelerator Pedal Position": "accelerator_pedal_position",
            "Cruise Control Target Speed": "cruise_control_target_speed",
            "Cruise Control Last Target": "cruise_control_last_target",
            "Cruise Control Speed Error": "cruise_control_speed_error",
            "Cruise Control State": "cruise_control_state",
        }

    @property
    def state(self) -> EngineState:
        """Get the current engine state."""
        return self._state

    @property
    def is_running(self) -> bool:
        """Check if the simulator is running."""
        return self._is_running

    @property
    def protocol(self) -> ProtocolDefinition:
        """Get the protocol definition."""
        return self._protocol

    def set_channel(
        self,
        channel_name: str,
        value: float | bool,
        *,
        units: str | None = None,
    ) -> None:
        """Set a channel value in the engine state.

        Converts the value to internal units if necessary (e.g., Celsius
        to Kelvin, PSI to kPa).

        Args:
            channel_name: Name of the channel (e.g., "RPM", "Coolant Temperature").
            value: Value to set.
            units: Optional units for auto-conversion (e.g., "C" for Celsius).

        Raises:
            ValueError: If the channel name is not recognized.

        Example:
            >>> sim.set_channel("RPM", 3500)
            >>> sim.set_channel("Coolant Temperature", 85, units="C")
            >>> sim.set_channel("Oil Pressure", 45, units="psi")
        """
        # Convert units if specified
        if units is not None and isinstance(value, (int, float)):
            value = self._convert_units(channel_name, float(value), units)

        # Find the state attribute
        attr_name = self._channel_map.get(channel_name)
        if attr_name is None:
            msg = f"Unknown channel: {channel_name}"
            raise ValueError(msg)

        setattr(self._state, attr_name, value)

    def get_channel(self, channel_name: str) -> float | bool:
        """Get a channel value from the engine state.

        Args:
            channel_name: Name of the channel.

        Returns:
            Current value of the channel.

        Raises:
            ValueError: If the channel name is not recognized.
        """
        attr_name = self._channel_map.get(channel_name)
        if attr_name is None:
            msg = f"Unknown channel: {channel_name}"
            raise ValueError(msg)

        result = getattr(self._state, attr_name)
        if isinstance(result, bool):
            return result
        return float(result)

    def _convert_units(self, channel_name: str, value: float, units: str) -> float:  # noqa: ARG002
        """Convert value from specified units to internal units.

        Args:
            channel_name: Channel name for context.
            value: Value in the specified units.
            units: Unit specifier (e.g., "C", "F", "psi", "bar").

        Returns:
            Value converted to internal units.
        """
        units_lower = units.lower()

        # Temperature conversions (to Kelvin)
        if units_lower in ("c", "celsius"):
            return value + 273.15
        if units_lower in ("f", "fahrenheit"):
            return (value - 32) * 5 / 9 + 273.15

        # Pressure conversions (to kPa)
        if units_lower == "psi":
            return value / 0.145038
        if units_lower == "bar":
            return value * 100

        # Speed conversions (to km/h)
        if units_lower == "mph":
            return value / 0.621371

        # No conversion needed
        return value

    def _get_frame_values(self, frame_id: str) -> dict[str, float | bool]:
        """Get all channel values for a frame from current state.

        Args:
            frame_id: Frame ID to get values for.

        Returns:
            Dictionary of channel names to values.
        """
        frame = self._protocol.get_frame(frame_id)
        if frame is None:
            return {}

        values: dict[str, float | bool] = {}
        for channel in frame.channels:
            attr_name = self._channel_map.get(channel.name)
            if attr_name is not None:
                value = getattr(self._state, attr_name, None)
                if value is not None:
                    if isinstance(channel, BitFieldDefinition):
                        values[channel.name] = bool(value)
                    elif isinstance(channel, ChannelDefinition):
                        values[channel.name] = float(value)

        return values

    def _send_frame(self, frame_id: str) -> None:
        """Encode and send a single frame.

        Args:
            frame_id: Frame ID to send.
        """
        values = self._get_frame_values(frame_id)
        if values:
            data = self._encoder.encode_frame(frame_id, values)
            # Convert hex string to int for arbitration ID
            arb_id = int(frame_id, 16)
            self._interface.send(arb_id, data)

    def send_all_frames(self) -> None:
        """Send all frames once with current state values.

        Useful for testing or manual triggering without running the
        scheduler loop.
        """
        for frame_id in self._protocol.frames:
            self._send_frame(frame_id)

    def _run_once(self) -> None:
        """Run one iteration of the frame scheduler.

        Checks which frames are due and sends them.
        """
        current_time = time.monotonic()

        for rate_hz in self._scheduler.get_rates():
            if self._scheduler.should_send(rate_hz, current_time):
                for frame_id in self._scheduler.get_frames_for_rate(rate_hz):
                    self._send_frame(frame_id)
                self._scheduler.mark_sent(rate_hz, current_time)

    async def _run_loop(self) -> None:
        """Async main loop for frame transmission.

        Runs continuously until stop() is called.
        """
        self._scheduler.reset()
        min_interval = 1.0 / max(self._scheduler.get_rates())

        while self._is_running:
            self._run_once()
            await asyncio.sleep(min_interval / 2)  # Run at 2x fastest rate

    def start(self) -> None:
        """Start the simulator synchronously.

        Blocks until stop() is called from another thread or signal.
        For async usage, use start_async() instead.
        """
        self._is_running = True
        try:
            asyncio.run(self._run_loop())
        except KeyboardInterrupt:
            pass
        finally:
            self._is_running = False

    async def start_async(self) -> None:
        """Start the simulator asynchronously.

        Returns immediately after starting the background task.
        Call stop() to stop the simulator.
        """
        self._is_running = True
        self._run_task = asyncio.create_task(self._run_loop())

    def stop(self) -> None:
        """Stop the simulator.

        Signals the run loop to exit. Safe to call even if not running.
        """
        self._is_running = False
        if self._run_task is not None:
            self._run_task.cancel()
            self._run_task = None

    def __enter__(self) -> HaltechSimulator:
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
