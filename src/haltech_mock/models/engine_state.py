"""Engine state model representing current simulation values.

This module provides a comprehensive model of all engine/vehicle parameters
that can be transmitted via the Haltech CAN protocol. All 167 channels are
represented for complete dashboard testing support.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, computed_field


class EngineState(BaseModel):
    """Current state of the simulated engine.

    All values are stored in SI units internally:
    - Temperatures in Kelvin
    - Pressures in kPa
    - Speeds in km/h
    - Angles in degrees
    - Lambda as ratio (1.0 = stoichiometric)

    Convenience properties provide common unit conversions.

    Example:
        >>> state = EngineState(rpm=3500, coolant_temp_k=358.15)
        >>> print(f"RPM: {state.rpm}, Coolant: {state.coolant_temp_c:.1f}°C")
        RPM: 3500, Coolant: 85.0°C
    """

    timestamp: datetime = Field(default_factory=datetime.now)

    # =========================================================================
    # ENGINE CORE (0x360-0x362)
    # =========================================================================
    rpm: float = Field(default=850.0, ge=0, le=15000, description="Engine speed")
    throttle_position: float = Field(default=0.0, ge=0, le=100, description="Throttle position %")
    engine_demand: float = Field(
        default=0.0, ge=0, le=100, description="Engine demand / pedal position %"
    )
    manifold_pressure_kpa: float = Field(
        default=101.3, ge=0, le=500, description="Manifold absolute pressure kPa"
    )
    manifold_pressure_2_kpa: float = Field(
        default=101.3, ge=0, le=500, description="Secondary manifold pressure kPa"
    )
    coolant_pressure_kpa: float = Field(
        default=0.0, ge=-101.3, le=500, description="Coolant pressure (gauge) kPa"
    )
    fuel_pressure_kpa: float = Field(default=350.0, ge=0, le=1000, description="Fuel pressure kPa")
    oil_pressure_kpa: float = Field(default=350.0, ge=0, le=1000, description="Oil pressure kPa")
    wastegate_pressure_kpa: float = Field(
        default=0.0, ge=0, le=500, description="Wastegate pressure kPa"
    )
    injector_duty_primary: float = Field(
        default=0.0, ge=0, le=100, description="Primary injector duty cycle %"
    )
    injector_duty_secondary: float = Field(
        default=0.0, ge=0, le=100, description="Secondary injector duty cycle %"
    )
    injector_duty_stage_3: float = Field(
        default=0.0, ge=0, le=100, description="Stage 3 injector duty cycle %"
    )
    injector_duty_stage_4: float = Field(
        default=0.0, ge=0, le=100, description="Stage 4 injector duty cycle %"
    )
    ignition_angle: float = Field(
        default=10.0, ge=-50, le=60, description="Leading ignition angle deg"
    )
    ignition_angle_bank_1: float = Field(
        default=10.0, ge=-50, le=60, description="Bank 1 ignition angle deg"
    )
    ignition_angle_bank_2: float = Field(
        default=10.0, ge=-50, le=60, description="Bank 2 ignition angle deg"
    )

    # =========================================================================
    # WHEEL DYNAMICS (0x363)
    # =========================================================================
    wheel_slip: float = Field(default=0.0, ge=-100, le=100, description="Wheel slip km/h")
    wheel_diff: float = Field(default=0.0, ge=-100, le=100, description="Wheel speed diff km/h")
    engine_acceleration: float = Field(default=0.0, description="Engine acceleration (raw)")

    # =========================================================================
    # WIDEBAND LAMBDA (0x368, 0x3EE, 0x3EF, 0x470)
    # =========================================================================
    wideband_lambda_1: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_lambda_2: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_lambda_3: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_lambda_4: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_lambda_5: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_lambda_6: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_lambda_7: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_lambda_8: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_lambda_9: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_lambda_10: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_lambda_11: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_lambda_12: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_overall: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_bank_1: float = Field(default=1.0, ge=0.5, le=2.0)
    wideband_bank_2: float = Field(default=1.0, ge=0.5, le=2.0)
    target_lambda: float = Field(default=1.0, ge=0.5, le=2.0)

    # =========================================================================
    # TRIGGER DIAGNOSTICS (0x369)
    # =========================================================================
    trigger_error_count: int = Field(default=0, ge=0, description="Trigger error count")
    trigger_counter: int = Field(default=0, ge=0, description="Trigger counter")
    trigger_sync_level: float = Field(default=0.0, description="Trigger sync level")

    # =========================================================================
    # KNOCK (0x36A)
    # =========================================================================
    knock_level_1: float = Field(default=0.0, ge=0, le=100, description="Knock level 1 dB")
    knock_level_2: float = Field(default=0.0, ge=0, le=100, description="Knock level 2 dB")
    knock_retard_bank_1: float = Field(
        default=0.0, ge=0, le=30, description="Knock retard bank 1 deg"
    )
    knock_retard_bank_2: float = Field(
        default=0.0, ge=0, le=30, description="Knock retard bank 2 deg"
    )

    # =========================================================================
    # AUXILIARY SENSORS (0x36B)
    # =========================================================================
    brake_pressure_kpa: float = Field(default=0.0, ge=0, le=20000, description="Brake pressure kPa")
    nos_pressure_1: float = Field(default=0.0, ge=0, le=2000, description="NOS pressure 1 kPa")
    nos_pressure_2: float = Field(default=0.0, ge=0, le=2000, description="NOS pressure 2 kPa")
    nos_pressure_3: float = Field(default=0.0, ge=0, le=2000, description="NOS pressure 3 kPa")
    nos_pressure_4: float = Field(default=0.0, ge=0, le=2000, description="NOS pressure 4 kPa")
    turbo_speed_1: float = Field(default=0.0, ge=0, le=300000, description="Turbo 1 speed RPM")
    turbo_speed_2: float = Field(default=0.0, ge=0, le=300000, description="Turbo 2 speed RPM")
    lateral_g: float = Field(default=0.0, ge=-50, le=50, description="Lateral G m/s²")
    longitudinal_g: float = Field(default=0.0, ge=-50, le=50, description="Longitudinal G m/s²")

    # =========================================================================
    # WHEEL SPEEDS (0x36C, 0x36D)
    # =========================================================================
    wheel_speed_fl_kmh: float = Field(default=0.0, ge=0, le=400)
    wheel_speed_fr_kmh: float = Field(default=0.0, ge=0, le=400)
    wheel_speed_rl_kmh: float = Field(default=0.0, ge=0, le=400)
    wheel_speed_rr_kmh: float = Field(default=0.0, ge=0, le=400)
    wheel_speed_front_avg_kmh: float = Field(default=0.0, ge=0, le=400)
    wheel_speed_rear_avg_kmh: float = Field(default=0.0, ge=0, le=400)

    # =========================================================================
    # CAM ANGLES (0x36D, 0x370)
    # =========================================================================
    exhaust_cam_angle_1: float = Field(default=0.0, ge=-50, le=50)
    exhaust_cam_angle_2: float = Field(default=0.0, ge=-50, le=50)
    intake_cam_angle_1: float = Field(default=0.0, ge=-50, le=50)
    intake_cam_angle_2: float = Field(default=0.0, ge=-50, le=50)

    # =========================================================================
    # LAUNCH CONTROL (0x36E)
    # =========================================================================
    engine_limiting_active: int = Field(default=0, ge=0, le=10, description="Engine limiting enum")
    launch_control_ignition_retard: float = Field(default=0.0, ge=0, le=30)
    launch_control_fuel_enrich: float = Field(default=0.0, ge=0, le=100)

    # =========================================================================
    # BOOST & OUTPUTS (0x36F)
    # =========================================================================
    generic_output_1_duty: float = Field(default=0.0, ge=0, le=100)
    boost_control_output: float = Field(default=0.0, ge=0, le=100)
    timed_duty_output_1: float = Field(default=0.0, ge=0, le=100)
    timed_duty_output_2: float = Field(default=0.0, ge=0, le=100)
    target_boost_level_kpa: float = Field(default=0.0, ge=0, le=400)

    # =========================================================================
    # VEHICLE SPEED & GEAR (0x370)
    # =========================================================================
    vehicle_speed_kmh: float = Field(default=0.0, ge=0, le=400)
    gear: int = Field(default=0, ge=-1, le=10, description="Current gear")
    gear_selector_position: int = Field(default=0, ge=0, le=10)
    current_gear: int = Field(default=0, ge=-1, le=10)
    driveshaft_rpm: float = Field(default=0.0, ge=0, le=20000)

    # =========================================================================
    # FUEL FLOW (0x371)
    # =========================================================================
    fuel_flow: float = Field(default=0.0, ge=0, le=5000, description="Fuel flow cc/min")
    fuel_flow_return: float = Field(default=0.0, ge=0, le=5000)

    # =========================================================================
    # BATTERY & BOOST (0x372)
    # =========================================================================
    battery_voltage: float = Field(default=14.2, ge=0, le=20)
    barometric_pressure_kpa: float = Field(default=101.3, ge=80, le=110)

    # =========================================================================
    # EGT (0x373, 0x374, 0x375)
    # =========================================================================
    egt_1_k: float = Field(default=773.15, ge=273, le=1500, description="EGT 1 Kelvin")
    egt_2_k: float = Field(default=773.15, ge=273, le=1500)
    egt_3_k: float = Field(default=773.15, ge=273, le=1500)
    egt_4_k: float = Field(default=773.15, ge=273, le=1500)
    egt_5_k: float = Field(default=773.15, ge=273, le=1500)
    egt_6_k: float = Field(default=773.15, ge=273, le=1500)
    egt_7_k: float = Field(default=773.15, ge=273, le=1500)
    egt_8_k: float = Field(default=773.15, ge=273, le=1500)
    egt_9_k: float = Field(default=773.15, ge=273, le=1500)
    egt_10_k: float = Field(default=773.15, ge=273, le=1500)
    egt_11_k: float = Field(default=773.15, ge=273, le=1500)
    egt_12_k: float = Field(default=773.15, ge=273, le=1500)

    # =========================================================================
    # AMBIENT CONDITIONS (0x376)
    # =========================================================================
    ambient_temp_k: float = Field(default=293.15, ge=200, le=400)
    relative_humidity: float = Field(default=50.0, ge=0, le=100)
    specific_humidity: float = Field(default=10000.0, ge=0, le=100000)
    absolute_humidity: float = Field(default=10.0, ge=0, le=100)

    # =========================================================================
    # TEMPERATURES (0x3E0, 0x3E1)
    # =========================================================================
    coolant_temp_k: float = Field(default=293.15, ge=200, le=500)
    air_temp_k: float = Field(default=293.15, ge=200, le=400)
    fuel_temp_k: float = Field(default=293.15, ge=200, le=400)
    oil_temp_k: float = Field(default=293.15, ge=200, le=500)
    gearbox_oil_temp_k: float = Field(default=293.15, ge=200, le=500)
    diff_oil_temp_k: float = Field(default=293.15, ge=200, le=500)

    # =========================================================================
    # FUEL (0x3E1, 0x3E2, 0x3E3)
    # =========================================================================
    fuel_composition: float = Field(default=0.0, ge=0, le=100, description="Ethanol %")
    fuel_level: float = Field(default=50.0, ge=0, le=200, description="Fuel level L")
    fuel_trim_short_bank_1: float = Field(default=0.0, ge=-50, le=50)
    fuel_trim_short_bank_2: float = Field(default=0.0, ge=-50, le=50)
    fuel_trim_long_bank_1: float = Field(default=0.0, ge=-50, le=50)
    fuel_trim_long_bank_2: float = Field(default=0.0, ge=-50, le=50)

    # =========================================================================
    # STATUS FLAGS (0x3E4) - Bit fields
    # =========================================================================
    neutral_switch: bool = Field(default=True)
    reverse_switch: bool = Field(default=False)
    gear_switch: bool = Field(default=False)
    decel_cut_active: bool = Field(default=False)
    transient_throttle_active: bool = Field(default=False)
    brake_switch: bool = Field(default=False)
    clutch_switch: bool = Field(default=False)
    oil_pressure_warning: bool = Field(default=False)
    launch_control_active: bool = Field(default=False)
    launch_control_switch: bool = Field(default=False)
    aux_rpm_limiter_active: bool = Field(default=False)
    flat_shift_switch: bool = Field(default=False)
    torque_reduction_active: bool = Field(default=False)
    traction_control_active: bool = Field(default=False)
    traction_control_enabled: bool = Field(default=False)
    ac_request: bool = Field(default=False)
    ac_output: bool = Field(default=False)
    thermo_fan_1: bool = Field(default=False)
    thermo_fan_2: bool = Field(default=False)
    thermo_fan_3: bool = Field(default=False)
    thermo_fan_4: bool = Field(default=False)
    check_engine: bool = Field(default=False)
    battery_warning: bool = Field(default=False)

    # =========================================================================
    # TRIM POTS & IGNITION (0x3E4, 0x3E5)
    # =========================================================================
    rotary_trim_pot_1: float = Field(default=0.0, ge=0, le=100)
    rotary_trim_pot_2: float = Field(default=0.0, ge=0, le=100)
    rotary_trim_pot_3: float = Field(default=0.0, ge=0, le=100)
    ignition_on: bool = Field(default=True)
    turbo_timer_time_remaining: float = Field(default=0.0, ge=0, le=600)
    turbo_timer_engine_time_remaining: float = Field(default=0.0, ge=0, le=600)
    steering_wheel_angle: float = Field(default=0.0, ge=-900, le=900)

    # =========================================================================
    # GENERIC SENSORS (0x3E7, 0x3E8, 0x3E9)
    # =========================================================================
    generic_sensor_1: float = Field(default=0.0, ge=0, le=100)
    generic_sensor_2: float = Field(default=0.0, ge=0, le=100)
    generic_sensor_3: float = Field(default=0.0, ge=0, le=100)
    generic_sensor_4: float = Field(default=0.0, ge=0, le=100)
    generic_sensor_5: float = Field(default=0.0, ge=0, le=100)
    generic_sensor_6: float = Field(default=0.0, ge=0, le=100)
    generic_sensor_7: float = Field(default=0.0, ge=0, le=100)
    generic_sensor_8: float = Field(default=0.0, ge=0, le=100)
    generic_sensor_9: float = Field(default=0.0, ge=0, le=100)
    generic_sensor_10: float = Field(default=0.0, ge=0, le=100)
    torque_management_knob: float = Field(default=0.0)

    # =========================================================================
    # NOS STATUS (0x3E9)
    # =========================================================================
    nos_stage_1_output: bool = Field(default=False)
    nos_stage_2_output: bool = Field(default=False)
    nos_stage_3_output: bool = Field(default=False)
    nos_stage_4_output: bool = Field(default=False)
    nos_stage_5_output: bool = Field(default=False)
    nos_stage_6_output: bool = Field(default=False)

    # =========================================================================
    # ADDITIONAL PRESSURES (0x3EA)
    # =========================================================================
    gearbox_line_pressure_kpa: float = Field(default=0.0, ge=0, le=3000)
    crankcase_pressure_kpa: float = Field(default=101.3, ge=0, le=200)
    injector_pressure_differential_kpa: float = Field(default=300.0, ge=0, le=1000)

    # =========================================================================
    # RACE TIMER & TORQUE MGMT (0x3EB, 0x3EC, 0x3ED)
    # =========================================================================
    race_timer_ms: int = Field(default=0, ge=0)
    torque_mgmt_driveshaft_rpm_target: float = Field(default=0.0, ge=0)
    torque_mgmt_driveshaft_rpm_error: float = Field(default=0.0)
    torque_mgmt_ignition_correction: float = Field(default=0.0)
    torque_mgmt_timed_ignition_correction: float = Field(default=0.0)
    torque_mgmt_combined_ignition_correction: float = Field(default=0.0)

    # =========================================================================
    # PEDAL & CRUISE (0x471, 0x472)
    # =========================================================================
    accelerator_pedal_position: float = Field(default=0.0, ge=0, le=100)
    cruise_control_target_speed: float = Field(default=0.0, ge=0, le=300)
    cruise_control_last_target: float = Field(default=0.0, ge=0, le=300)
    cruise_control_speed_error: float = Field(default=0.0, ge=-100, le=100)
    cruise_control_state: bool = Field(default=False)

    # Extra convenience field for warnings
    coolant_temp_warning: bool = Field(default=False)

    model_config = {"validate_assignment": True}

    # =========================================================================
    # COMPUTED PROPERTIES - Temperature conversions
    # =========================================================================
    @computed_field  # type: ignore[prop-decorator]
    @property
    def coolant_temp_c(self) -> float:
        """Coolant temperature in Celsius."""
        return self.coolant_temp_k - 273.15

    @computed_field  # type: ignore[prop-decorator]
    @property
    def oil_temp_c(self) -> float:
        """Oil temperature in Celsius."""
        return self.oil_temp_k - 273.15

    @computed_field  # type: ignore[prop-decorator]
    @property
    def air_temp_c(self) -> float:
        """Intake air temperature in Celsius."""
        return self.air_temp_k - 273.15

    @computed_field  # type: ignore[prop-decorator]
    @property
    def fuel_temp_c(self) -> float:
        """Fuel temperature in Celsius."""
        return self.fuel_temp_k - 273.15

    @computed_field  # type: ignore[prop-decorator]
    @property
    def ambient_temp_c(self) -> float:
        """Ambient air temperature in Celsius."""
        return self.ambient_temp_k - 273.15

    @computed_field  # type: ignore[prop-decorator]
    @property
    def egt_1_c(self) -> float:
        """EGT 1 in Celsius."""
        return self.egt_1_k - 273.15

    # =========================================================================
    # COMPUTED PROPERTIES - Pressure conversions
    # =========================================================================
    @computed_field  # type: ignore[prop-decorator]
    @property
    def oil_pressure_psi(self) -> float:
        """Oil pressure in PSI."""
        return self.oil_pressure_kpa * 0.145038

    @computed_field  # type: ignore[prop-decorator]
    @property
    def fuel_pressure_psi(self) -> float:
        """Fuel pressure in PSI."""
        return self.fuel_pressure_kpa * 0.145038

    @computed_field  # type: ignore[prop-decorator]
    @property
    def boost_pressure_kpa(self) -> float:
        """Boost pressure (gauge) in kPa."""
        return self.manifold_pressure_kpa - self.barometric_pressure_kpa

    @computed_field  # type: ignore[prop-decorator]
    @property
    def boost_pressure_psi(self) -> float:
        """Boost pressure (gauge) in PSI."""
        return self.boost_pressure_kpa * 0.145038

    # =========================================================================
    # COMPUTED PROPERTIES - Speed conversions
    # =========================================================================
    @computed_field  # type: ignore[prop-decorator]
    @property
    def vehicle_speed_mph(self) -> float:
        """Vehicle speed in MPH."""
        return self.vehicle_speed_kmh * 0.621371

    # =========================================================================
    # COMPUTED PROPERTIES - Lambda/AFR conversions
    # =========================================================================
    @computed_field  # type: ignore[prop-decorator]
    @property
    def afr_1(self) -> float:
        """Air-fuel ratio for sensor 1 (gasoline stoich = 14.7)."""
        return self.wideband_lambda_1 * 14.7

    @computed_field  # type: ignore[prop-decorator]
    @property
    def afr_2(self) -> float:
        """Air-fuel ratio for sensor 2 (gasoline stoich = 14.7)."""
        return self.wideband_lambda_2 * 14.7

    # =========================================================================
    # METHODS
    # =========================================================================
    def update(self, **kwargs: Any) -> EngineState:
        """Update state values in place.

        Args:
            **kwargs: Field names and values to update.

        Returns:
            Self for chaining.

        Raises:
            AttributeError: If an unknown field name is provided.
        """
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
            else:
                msg = f"Unknown attribute: {key}"
                raise AttributeError(msg)
        self.timestamp = datetime.now()
        return self

    def copy_with(self, **kwargs: Any) -> EngineState:
        """Create a copy with updated values.

        Args:
            **kwargs: Field names and values to update in copy.

        Returns:
            New EngineState instance with updated values.
        """
        data = self.model_dump()
        data.update(kwargs)
        return EngineState(**data)
