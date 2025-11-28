"""Enumeration types for the Haltech PD16 Power Distribution Module.

This module defines all enum types used in the PD16 CAN protocol, including
I/O types, pin states, device status codes, and configuration options.

Example:
    Using enums for mux ID encoding::

        from haltech_mock.models.pd16.enums import MuxType, PinState

        mux_type = MuxType.OUTPUT_8A
        mux_id = (mux_type << 5) | output_index
"""

from __future__ import annotations

from enum import IntEnum


class MuxType(IntEnum):
    """I/O type identifier encoded in bits 7-5 of the mux byte.

    The PD16 uses multiplexed CAN messages where byte 0 contains
    the I/O type and index. This enum represents the type portion.

    Attributes:
        OUTPUT_25A: 25 Amp high-current outputs (4 total).
        OUTPUT_8A: 8 Amp high-side outputs (10 total).
        HALF_BRIDGE: Half-bridge outputs for DC motor control (2 total).
        INPUT_SPI: Speed/Pulse inputs (4 total).
        INPUT_AVI: Analog voltage inputs (4 total).
    """

    OUTPUT_25A = 0
    OUTPUT_8A = 1
    HALF_BRIDGE = 2
    INPUT_SPI = 3
    INPUT_AVI = 4


class PinState(IntEnum):
    """Output pin state indicating current operational status.

    Reported in output status frames to indicate whether an output
    is operating normally or experiencing a fault condition.

    Attributes:
        OPERATIONAL: Normal operation.
        HIGH_CURRENT: Current is elevated but within limits.
        OVER_CURRENT: Current has exceeded the configured fuse limit.
        SHORT_CIRCUIT: Short circuit detected on output.
        OPEN_CIRCUIT: No load detected on output.
    """

    OPERATIONAL = 0
    HIGH_CURRENT = 1
    OVER_CURRENT = 2
    SHORT_CIRCUIT = 3
    OPEN_CIRCUIT = 4


class DeviceStatus(IntEnum):
    """PD16 device operational status.

    Reported in the device status frame to indicate the overall
    state of the PD16 module.

    Attributes:
        IN_BOOTMODE: Device is in bootloader mode.
        IN_FIRMWARE: Device is running normal firmware.
        HARDWARE_FAILURE: Hardware fault detected.
        FIRMWARE_ERASED: Firmware has been erased.
        WATCHDOG_TIMEOUT: Watchdog timer triggered a reset.
        ILLEGAL_OPCODE: CPU executed an illegal instruction.
    """

    IN_BOOTMODE = 0
    IN_FIRMWARE = 1
    HARDWARE_FAILURE = 2
    FIRMWARE_ERASED = 3
    WATCHDOG_TIMEOUT = 4
    ILLEGAL_OPCODE = 5


class DriveType25A(IntEnum):
    """Drive type configuration for 25A high-current outputs.

    Configures how the output driver operates.

    Attributes:
        UNDEFINED: Not configured.
        HIGH_SIDE: High-side driver only.
        BOTH: Both high and low side drivers.
        OPEN_CIRCUIT: Output disabled (open circuit).
    """

    UNDEFINED = 0
    HIGH_SIDE = 1
    BOTH = 2
    OPEN_CIRCUIT = 3


class DriveType8A(IntEnum):
    """Drive type configuration for 8A outputs.

    Note that values 0 and 1 are undefined for 8A outputs.

    Attributes:
        UNDEFINED_0: Not configured (value 0).
        UNDEFINED_1: Not configured (value 1).
        HIGH_SIDE: High-side driver.
        OPEN_CIRCUIT: Output disabled (open circuit).
    """

    UNDEFINED_0 = 0
    UNDEFINED_1 = 1
    HIGH_SIDE = 2
    OPEN_CIRCUIT = 3


class DriveTypeHBO(IntEnum):
    """Drive type configuration for half-bridge outputs.

    Half-bridge outputs support bidirectional motor control.

    Attributes:
        LOW_SIDE: Low-side driver only.
        HIGH_SIDE: High-side driver only.
        BOTH: Both drivers (H-bridge mode).
        OPEN_CIRCUIT: Output disabled (open circuit).
    """

    LOW_SIDE = 0
    HIGH_SIDE = 1
    BOTH = 2
    OPEN_CIRCUIT = 3


class SafeState(IntEnum):
    """Safe state configuration for outputs when faulted or communication lost.

    Defines what state an output should assume when a fault occurs
    or CAN communication is lost.

    Attributes:
        INACTIVE: Output goes inactive (off).
        ACTIVE: Output goes active (on).
        OPEN_CIRCUIT: Output goes to open circuit.
    """

    INACTIVE = 0
    ACTIVE = 1
    OPEN_CIRCUIT = 2


class ActiveState(IntEnum):
    """Active state polarity for outputs.

    Defines whether the output is active-high or active-low.

    Attributes:
        LOW: Output is active when driven low.
        HIGH: Output is active when driven high.
    """

    LOW = 0
    HIGH = 1


class TemperatureStatus(IntEnum):
    """Temperature status for output driver zones.

    Reported in diagnostics to indicate thermal condition.

    Attributes:
        OK: Temperature is within normal range.
        WARNING_115C: Temperature exceeds 115°C warning threshold.
        SHUTDOWN_145C: Temperature exceeds 145°C shutdown threshold.
    """

    OK = 0
    WARNING_115C = 1
    SHUTDOWN_145C = 2


class RetryCount(IntEnum):
    """Retry count configuration for outputs after fault.

    Defines how many times an output will retry enabling
    after a fault condition before giving up.

    Attributes:
        NEVER: Never retry after fault.
        RETRY_1: Retry once.
        RETRY_2: Retry twice.
        RETRY_5: Retry 5 times.
        RETRY_10: Retry 10 times.
        RETRY_20: Retry 20 times.
        RETRY_30: Retry 30 times.
        ALWAYS: Always retry (unlimited).
    """

    NEVER = 0
    RETRY_1 = 1
    RETRY_2 = 2
    RETRY_5 = 3
    RETRY_10 = 4
    RETRY_20 = 5
    RETRY_30 = 6
    ALWAYS = 7


class SPIEdge(IntEnum):
    """Edge selection for speed/pulse input triggers.

    Defines which edge of the input signal triggers detection.

    Attributes:
        FALLING: Trigger on falling edge.
        RISING: Trigger on rising edge.
    """

    FALLING = 0
    RISING = 1


class AVIPullup(IntEnum):
    """Pull-up resistor configuration for analog voltage inputs.

    Note: 240 ohm pull-up is only available on AVI1.

    Attributes:
        DISABLED: No pull-up resistor.
        ENABLED_1K: 1k ohm pull-up enabled.
        ENABLED_240OHM: 240 ohm pull-up enabled (AVI1 only).
    """

    DISABLED = 0
    ENABLED_1K = 1
    ENABLED_240OHM = 2
