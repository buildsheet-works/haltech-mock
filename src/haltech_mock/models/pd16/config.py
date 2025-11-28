"""Configuration models for the Haltech PD16 Power Distribution Module.

This module defines Pydantic models for output and input configuration
as sent from the ECU to the PD16 via CAN messages.

Example:
    Creating an output configuration::

        from haltech_mock.models.pd16.config import Output25AConfig
        from haltech_mock.models.pd16.enums import DriveType25A, SafeState

        config = Output25AConfig(
            retries=RetryCount.RETRY_5,
            drive_type=DriveType25A.HIGH_SIDE,
            fuse_current=15.0,
        )
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from haltech_mock.models.pd16.enums import (
    ActiveState,
    AVIPullup,
    DriveType8A,
    DriveType25A,
    DriveTypeHBO,
    RetryCount,
    SafeState,
    SPIEdge,
)


class Output25AConfig(BaseModel):
    """Configuration for a 25A high-current output.

    Sent from ECU to PD16 via the output config frame (base+1).

    Attributes:
        retries: Number of retries after fault.
        drive_type: High-side, both, or open circuit.
        safe_state: State to assume when faulted or comms lost.
        active_state: Active-high or active-low polarity.
        retry_delay: Delay between retries in seconds (0-240).
        fuse_current: Virtual fuse current limit in amps (0-50A, 0.2A resolution).
        soft_start_current: Soft start current limit in amps (0-50A).
        soft_start_duration: Soft start duration in seconds (0-25s, 0.1s resolution).
    """

    retries: RetryCount = Field(default=RetryCount.NEVER)
    drive_type: DriveType25A = Field(default=DriveType25A.UNDEFINED)
    safe_state: SafeState = Field(default=SafeState.INACTIVE)
    active_state: ActiveState = Field(default=ActiveState.HIGH)
    retry_delay: int = Field(default=0, ge=0, le=240)
    fuse_current: float = Field(default=25.0, ge=0.0, le=50.0)
    soft_start_current: float = Field(default=25.0, ge=0.0, le=50.0)
    soft_start_duration: float = Field(default=0.0, ge=0.0, le=25.0)


class Output8AConfig(BaseModel):
    """Configuration for an 8A high-side output.

    Sent from ECU to PD16 via the output config frame (base+1).

    Attributes:
        retries: Number of retries after fault.
        drive_type: High-side or open circuit (note: 0,1 are undefined for 8A).
        safe_state: State to assume when faulted or comms lost.
        active_state: Active-high or active-low polarity.
        retry_delay: Delay between retries in seconds (0-240).
        fuse_current: Virtual fuse current limit in amps (0-50A, 0.2A resolution).
    """

    retries: RetryCount = Field(default=RetryCount.NEVER)
    drive_type: DriveType8A = Field(default=DriveType8A.UNDEFINED_0)
    safe_state: SafeState = Field(default=SafeState.INACTIVE)
    active_state: ActiveState = Field(default=ActiveState.HIGH)
    retry_delay: int = Field(default=0, ge=0, le=240)
    fuse_current: float = Field(default=8.0, ge=0.0, le=50.0)


class HalfBridgeConfig(BaseModel):
    """Configuration for a half-bridge output.

    Sent from ECU to PD16 via the output config frame (base+1).

    Attributes:
        retries: Number of retries after fault.
        drive_type: Low-side, high-side, both, or open circuit.
        safe_state: State to assume when faulted or comms lost.
        active_state: Active-high or active-low polarity.
        retry_delay: Delay between retries in seconds (0-240).
    """

    retries: RetryCount = Field(default=RetryCount.NEVER)
    drive_type: DriveTypeHBO = Field(default=DriveTypeHBO.LOW_SIDE)
    safe_state: SafeState = Field(default=SafeState.INACTIVE)
    active_state: ActiveState = Field(default=ActiveState.HIGH)
    retry_delay: int = Field(default=0, ge=0, le=240)


class SPIInputConfig(BaseModel):
    """Configuration for a speed/pulse input.

    Sent from ECU to PD16 via the input config frame (base+1).

    Attributes:
        pullup: Whether internal pull-up resistor is enabled.
        edge_select: Which edge triggers detection (rising or falling).
        upper_threshold: Voltage threshold for high detection (0-5V).
        glitch_filter: Glitch filter duration in microseconds (0-500).
    """

    pullup: bool = Field(default=False)
    edge_select: SPIEdge = Field(default=SPIEdge.FALLING)
    upper_threshold: float = Field(default=2.5, ge=0.0, le=5.0)
    glitch_filter: int = Field(default=0, ge=0, le=500)


class AVIInputConfig(BaseModel):
    """Configuration for an analog voltage input.

    Sent from ECU to PD16 via the input config frame (base+1).

    Attributes:
        pullup: Pull-up resistor configuration.
        switch_on_threshold: Voltage threshold for ON state (0-5V).
        switch_off_threshold: Voltage threshold for OFF state (0-5V).
    """

    pullup: AVIPullup = Field(default=AVIPullup.DISABLED)
    switch_on_threshold: float = Field(default=2.5, ge=0.0, le=5.0)
    switch_off_threshold: float = Field(default=2.0, ge=0.0, le=5.0)


class SystemConfig(BaseModel):
    """System-wide configuration for the PD16.

    Sent from ECU to PD16 via the system config frame (base+2).

    Attributes:
        ecr_status: Emergency Circuit Reset - keeps PD16 on even if ignition removed.
        can_power: Reserved/not implemented.
        can_termination_bus1: Whether CAN bus 1 termination is enabled.
    """

    ecr_status: bool = Field(default=False)
    can_power: bool = Field(default=False)
    can_termination_bus1: bool = Field(default=False)


class OutputControl(BaseModel):
    """Output control command (duty cycle and frequency).

    Sent from ECU to PD16 via the output control frame (base+0) at 20Hz.

    Attributes:
        duty_cycle: PWM duty cycle as percentage (0-100).
        frequency: PWM frequency in Hz (0-1000).
    """

    duty_cycle: float = Field(default=0.0, ge=0.0, le=100.0)
    frequency: int = Field(default=0, ge=0, le=1000)
