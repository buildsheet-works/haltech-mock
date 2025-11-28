"""State models for the Haltech PD16 Power Distribution Module.

This module defines Pydantic models representing the runtime state
of a PD16 device, including all outputs, inputs, and diagnostics.

Example:
    Creating a PD16 state with custom values::

        from haltech_mock.models.pd16.state import PD16State, Output25AState

        state = PD16State()
        # Access first 25A output
        output = state.outputs_25a[0]
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from haltech_mock.models.pd16.enums import DeviceStatus, PinState, TemperatureStatus


class Output25AState(BaseModel):
    """State of a single 25A high-current output.

    The PD16 has 4 x 25A outputs capable of both high-side and low-side
    switching with independent current measurement on each side.

    Attributes:
        duty_cycle: PWM duty cycle as percentage (0-100).
        frequency: PWM frequency in Hz (0-1000).
        voltage: Measured output voltage in volts.
        low_side_current: Low-side current measurement in amps.
        high_side_current: High-side current measurement in amps.
        load: Load percentage relative to fuse current (0-100).
        pin_state: Current operational state of the output.
        retry_count: Number of retries after fault (0-30).
    """

    duty_cycle: float = Field(default=0.0, ge=0.0, le=100.0)
    frequency: int = Field(default=0, ge=0, le=1000)
    voltage: float = Field(default=0.0, ge=0.0)
    low_side_current: float = Field(default=0.0, ge=0.0)
    high_side_current: float = Field(default=0.0, ge=0.0)
    load: float = Field(default=0.0, ge=0.0, le=100.0)
    pin_state: PinState = Field(default=PinState.OPERATIONAL)
    retry_count: int = Field(default=0, ge=0, le=30)


class Output8AState(BaseModel):
    """State of a single 8A high-side output.

    The PD16 has 10 x 8A outputs with high-side switching only
    and single current measurement.

    Attributes:
        duty_cycle: PWM duty cycle as percentage (0-100).
        frequency: PWM frequency in Hz (0-1000).
        voltage: Measured output voltage in volts.
        current: Current measurement in amps.
        load: Load percentage relative to fuse current (0-100).
        pin_state: Current operational state of the output.
        retry_count: Number of retries after fault (0-30).
    """

    duty_cycle: float = Field(default=0.0, ge=0.0, le=100.0)
    frequency: int = Field(default=0, ge=0, le=1000)
    voltage: float = Field(default=0.0, ge=0.0)
    current: float = Field(default=0.0, ge=0.0)
    load: float = Field(default=0.0, ge=0.0, le=100.0)
    pin_state: PinState = Field(default=PinState.OPERATIONAL)
    retry_count: int = Field(default=0, ge=0, le=30)


class HalfBridgeState(BaseModel):
    """State of a half-bridge output for DC motor control.

    The PD16 has 2 x half-bridge outputs that can drive motors
    in both directions with independent high/low side current measurement.

    Attributes:
        duty_cycle: PWM duty cycle as percentage (0-100).
        frequency: PWM frequency in Hz (0-1000).
        voltage: Measured output voltage in volts.
        low_side_current: Low-side current measurement in amps.
        high_side_current: High-side current measurement in amps.
        pin_state: Current operational state of the output.
        retry_count: Number of retries after fault (0-31, 31 = >30).
    """

    duty_cycle: float = Field(default=0.0, ge=0.0, le=100.0)
    frequency: int = Field(default=0, ge=0, le=1000)
    voltage: float = Field(default=0.0, ge=0.0)
    low_side_current: float = Field(default=0.0, ge=0.0)
    high_side_current: float = Field(default=0.0, ge=0.0)
    pin_state: PinState = Field(default=PinState.OPERATIONAL)
    retry_count: int = Field(default=0, ge=0, le=31)


class SPIInputState(BaseModel):
    """State of a speed/pulse input.

    The PD16 has 4 x SPI inputs for measuring frequency, duty cycle,
    and voltage of incoming signals (e.g., wheel speed sensors).

    Attributes:
        state: Digital state (True = ON, False = OFF).
        voltage: Measured voltage in volts (0-5V).
        duty_cycle: Measured duty cycle as percentage (0-100).
        frequency: Measured frequency in Hz (0-1000).
    """

    state: bool = Field(default=False)
    voltage: float = Field(default=0.0, ge=0.0, le=5.0)
    duty_cycle: float = Field(default=0.0, ge=0.0, le=100.0)
    frequency: int = Field(default=0, ge=0, le=1000)


class AVIInputState(BaseModel):
    """State of an analog voltage input.

    The PD16 has 4 x AVI inputs for measuring analog voltages
    from sensors with configurable thresholds for digital state.

    Attributes:
        state: Digital state based on configured thresholds.
        voltage: Measured voltage in volts (0-5V).
    """

    state: bool = Field(default=False)
    voltage: float = Field(default=0.0, ge=0.0, le=5.0)


class PD16Diagnostics(BaseModel):
    """Diagnostic readings from the PD16 device.

    Contains all internal voltage, temperature, and current
    measurements reported via the diagnostics frames.

    Attributes:
        ignition_switch: State of ignition input (True = on).
        main_rail_voltage: Main power rail voltage in volts.
        protected_rail_voltage: Protected rail voltage in volts.
        ecr_plug_voltage: ECR (Emergency Circuit Reset) plug voltage.
        battery_voltage: Battery voltage in volts.
        boost_voltage: Internal boost converter voltage (~10V above battery).
        sepic_voltage: Internal SEPIC rail voltage (expected 12V).
        uvlo_voltage: Under-voltage lockout rail (expected 3.3V).
        sensor_ground_voltage: Sensor ground reference voltage.
        vdd_voltage: Internal VDD rail voltage.
        ecr_plug_current: ECR plug current in milliamps.
        main_rail_temperature: Main rail temperature in degrees C.
        thermistor_1_temperature: Thermistor 1 reading in degrees C.
        thermistor_2_temperature: Thermistor 2 reading in degrees C.
        thermistor_3_temperature: Thermistor 3 reading in degrees C.
        cpu_temperature: CPU temperature in degrees C.
        total_current_draw: Total current draw in amps.
        on_time_seconds: Time since power-on in seconds.
        hco25_3_4_temp_status: Temperature status for HCO25 outputs 3 & 4.
        hco25_1_2_temp_status: Temperature status for HCO25 outputs 1 & 2.
        tvs_temp_status: TVS (transient voltage suppressor) temperature status.
        main_rail_temp_status: Main rail temperature status.
    """

    ignition_switch: bool = Field(default=True)
    main_rail_voltage: float = Field(default=13.8, ge=0.0)
    protected_rail_voltage: float = Field(default=13.8, ge=0.0)
    ecr_plug_voltage: float = Field(default=13.8, ge=0.0)
    battery_voltage: float = Field(default=13.8, ge=0.0)
    boost_voltage: float = Field(default=23.8, ge=0.0)  # ~10V above battery
    sepic_voltage: float = Field(default=12.0, ge=0.0)
    uvlo_voltage: float = Field(default=3.3, ge=0.0)
    sensor_ground_voltage: float = Field(default=0.0, ge=0.0)
    vdd_voltage: float = Field(default=3.3, ge=0.0)
    ecr_plug_current: int = Field(default=0, ge=0)  # milliamps
    main_rail_temperature: int = Field(default=45, ge=0, le=255)
    thermistor_1_temperature: int = Field(default=45, ge=0, le=255)
    thermistor_2_temperature: int = Field(default=45, ge=0, le=255)
    thermistor_3_temperature: int = Field(default=45, ge=0, le=255)
    cpu_temperature: int = Field(default=45, ge=0, le=255)
    total_current_draw: float = Field(default=0.0, ge=0.0)
    on_time_seconds: int = Field(default=0, ge=0)
    hco25_3_4_temp_status: TemperatureStatus = Field(default=TemperatureStatus.OK)
    hco25_1_2_temp_status: TemperatureStatus = Field(default=TemperatureStatus.OK)
    tvs_temp_status: TemperatureStatus = Field(default=TemperatureStatus.OK)
    main_rail_temp_status: TemperatureStatus = Field(default=TemperatureStatus.OK)


class PD16DeviceInfo(BaseModel):
    """Device identification and firmware information.

    Attributes:
        device_status: Current operational status of the device.
        usb_connected: Whether USB is connected to the device.
        id_conflict: Whether a CAN ID conflict was detected.
        boot_version: Bootloader version number.
        fw_major: Firmware major version.
        fw_minor: Firmware minor version.
        fw_bugfix: Firmware bugfix version.
        fw_release: Firmware release version.
        serial_number: 12-digit device serial number.
    """

    device_status: DeviceStatus = Field(default=DeviceStatus.IN_FIRMWARE)
    usb_connected: bool = Field(default=False)
    id_conflict: bool = Field(default=False)
    boot_version: int = Field(default=1, ge=0, le=31)
    fw_major: int = Field(default=1, ge=0, le=3)
    fw_minor: int = Field(default=0, ge=0, le=255)
    fw_bugfix: int = Field(default=0, ge=0, le=255)
    fw_release: int = Field(default=0, ge=0, le=255)
    serial_number: str = Field(default="000000000000", min_length=12, max_length=12)


class PD16State(BaseModel):
    """Complete state of a PD16 Power Distribution Module.

    Aggregates all output states, input states, diagnostics,
    and device information for a single PD16 device.

    The PD16 has:
    - 4 x 25A high-current outputs
    - 10 x 8A high-side outputs
    - 2 x half-bridge outputs
    - 4 x speed/pulse inputs
    - 4 x analog voltage inputs

    Attributes:
        outputs_25a: State of all 4 x 25A outputs.
        outputs_8a: State of all 10 x 8A outputs.
        outputs_hbo: State of all 2 x half-bridge outputs.
        inputs_spi: State of all 4 x speed/pulse inputs.
        inputs_avi: State of all 4 x analog voltage inputs.
        diagnostics: Diagnostic readings.
        device_info: Device identification and firmware info.

    Example:
        >>> state = PD16State()
        >>> state.outputs_25a[0].duty_cycle
        0.0
        >>> state.diagnostics.battery_voltage
        13.8
    """

    outputs_25a: tuple[
        Output25AState,
        Output25AState,
        Output25AState,
        Output25AState,
    ] = Field(
        default_factory=lambda: (
            Output25AState(),
            Output25AState(),
            Output25AState(),
            Output25AState(),
        )
    )
    outputs_8a: tuple[
        Output8AState,
        Output8AState,
        Output8AState,
        Output8AState,
        Output8AState,
        Output8AState,
        Output8AState,
        Output8AState,
        Output8AState,
        Output8AState,
    ] = Field(
        default_factory=lambda: (
            Output8AState(),
            Output8AState(),
            Output8AState(),
            Output8AState(),
            Output8AState(),
            Output8AState(),
            Output8AState(),
            Output8AState(),
            Output8AState(),
            Output8AState(),
        )
    )
    outputs_hbo: tuple[HalfBridgeState, HalfBridgeState] = Field(
        default_factory=lambda: (HalfBridgeState(), HalfBridgeState())
    )
    inputs_spi: tuple[
        SPIInputState,
        SPIInputState,
        SPIInputState,
        SPIInputState,
    ] = Field(
        default_factory=lambda: (
            SPIInputState(),
            SPIInputState(),
            SPIInputState(),
            SPIInputState(),
        )
    )
    inputs_avi: tuple[
        AVIInputState,
        AVIInputState,
        AVIInputState,
        AVIInputState,
    ] = Field(
        default_factory=lambda: (
            AVIInputState(),
            AVIInputState(),
            AVIInputState(),
            AVIInputState(),
        )
    )
    diagnostics: PD16Diagnostics = Field(default_factory=PD16Diagnostics)
    device_info: PD16DeviceInfo = Field(default_factory=PD16DeviceInfo)
