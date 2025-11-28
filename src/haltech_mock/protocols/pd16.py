"""Protocol encoder/decoder for the Haltech PD16 Power Distribution Module.

This module handles encoding and decoding of CAN frames for the PD16 protocol,
which uses multiplexed messages (byte 0 identifies payload type) and supports
bidirectional communication between ECU and PD16.

The PD16 supports up to 4 devices (A, B, C, D) on a single CAN bus, each with
different base CAN IDs. Frame types are identified by offsets from the base ID.

Example:
    Encoding output status for transmission::

        from haltech_mock.protocols.pd16 import PD16Protocol, DeviceID
        from haltech_mock.models.pd16 import Output25AState

        protocol = PD16Protocol(device_id=DeviceID.A)
        state = Output25AState(duty_cycle=50.0, voltage=13.8)
        can_id, data = protocol.encode_output_status_25a(index=0, state=state)

    Decoding incoming control commands::

        mux_type, index, duty, freq = protocol.decode_output_control(data)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from haltech_mock.models.pd16 import (
        AVIInputState,
        HalfBridgeState,
        Output8AState,
        Output25AState,
        PD16DeviceInfo,
        PD16Diagnostics,
        SPIInputState,
    )

from haltech_mock.models.pd16.enums import (
    ActiveState,
    AVIPullup,
    DriveType8A,
    DriveType25A,
    DriveTypeHBO,
    MuxType,
    RetryCount,
    SafeState,
    SPIEdge,
)


class DeviceID(IntEnum):
    """PD16 device identifier for multi-device CAN bus configurations.

    Each device has a unique base CAN ID, allowing up to 4 PD16 units
    on a single CAN bus.

    Attributes:
        A: Device A, base ID 0x6D0.
        B: Device B, base ID 0x6D8.
        C: Device C, base ID 0x6E0.
        D: Device D, base ID 0x6E8.
    """

    A = 0
    B = 1
    C = 2
    D = 3


class FrameType(IntEnum):
    """CAN frame type identified by offset from device base ID.

    Attributes:
        OUTPUT_CONTROL: ECU→PD16 duty cycle and frequency commands (20Hz).
        OUTPUT_CONFIG: ECU→PD16 output and input configuration (2Hz).
        SYSTEM_CONFIG: ECU→PD16 system configuration flags (2Hz).
        INPUT_STATUS: PD16→ECU input state, voltage, duty, frequency (20Hz).
        OUTPUT_STATUS: PD16→ECU output voltage, current, load, state (5Hz).
        DEVICE_STATUS: PD16→ECU firmware version and device status (2Hz).
        DIAGNOSTICS: PD16→ECU diagnostic readings (2Hz, 6 variants).
    """

    OUTPUT_CONTROL = 0
    OUTPUT_CONFIG = 1
    SYSTEM_CONFIG = 2
    INPUT_STATUS = 3
    OUTPUT_STATUS = 4
    DEVICE_STATUS = 5
    DIAGNOSTICS = 6


# Base CAN IDs for each device
_BASE_IDS: dict[DeviceID, int] = {
    DeviceID.A: 0x6D0,
    DeviceID.B: 0x6D8,
    DeviceID.C: 0x6E0,
    DeviceID.D: 0x6E8,
}


@dataclass(frozen=True)
class DecodedOutputControl:
    """Decoded output control command from ECU.

    Attributes:
        mux_type: The output type (25A, 8A, or half-bridge).
        index: Output index within the type.
        duty_cycle: Commanded duty cycle percentage (0-100).
        frequency: Commanded frequency in Hz (0-1000).
    """

    mux_type: MuxType
    index: int
    duty_cycle: float
    frequency: int


@dataclass(frozen=True)
class DecodedOutputConfig25A:
    """Decoded 25A output configuration from ECU.

    Attributes:
        index: Output index (0-3).
        retries: Retry count after fault.
        drive_type: Drive configuration.
        safe_state: State when faulted or comms lost.
        active_state: Active-high or active-low polarity.
        retry_delay: Delay between retries in seconds.
        fuse_current: Virtual fuse current limit in amps.
        soft_start_current: Soft start current limit in amps.
        soft_start_duration: Soft start duration in seconds.
    """

    index: int
    retries: RetryCount
    drive_type: DriveType25A
    safe_state: SafeState
    active_state: ActiveState
    retry_delay: int
    fuse_current: float
    soft_start_current: float
    soft_start_duration: float


@dataclass(frozen=True)
class DecodedOutputConfig8A:
    """Decoded 8A output configuration from ECU.

    Attributes:
        index: Output index (0-9).
        retries: Retry count after fault.
        drive_type: Drive configuration.
        safe_state: State when faulted or comms lost.
        active_state: Active-high or active-low polarity.
        retry_delay: Delay between retries in seconds.
        fuse_current: Virtual fuse current limit in amps.
    """

    index: int
    retries: RetryCount
    drive_type: DriveType8A
    safe_state: SafeState
    active_state: ActiveState
    retry_delay: int
    fuse_current: float


@dataclass(frozen=True)
class DecodedOutputConfigHBO:
    """Decoded half-bridge output configuration from ECU.

    Attributes:
        index: Output index (0-1).
        retries: Retry count after fault.
        drive_type: Drive configuration.
        safe_state: State when faulted or comms lost.
        active_state: Active-high or active-low polarity.
        retry_delay: Delay between retries in seconds.
    """

    index: int
    retries: RetryCount
    drive_type: DriveTypeHBO
    safe_state: SafeState
    active_state: ActiveState
    retry_delay: int


@dataclass(frozen=True)
class DecodedSPIConfig:
    """Decoded SPI input configuration from ECU.

    Attributes:
        index: Input index (0-3).
        pullup: Whether internal pull-up is enabled.
        edge_select: Rising or falling edge trigger.
        upper_threshold: Voltage threshold in volts.
        glitch_filter: Glitch filter duration in microseconds.
    """

    index: int
    pullup: bool
    edge_select: SPIEdge
    upper_threshold: float
    glitch_filter: int


@dataclass(frozen=True)
class DecodedAVIConfig:
    """Decoded AVI input configuration from ECU.

    Attributes:
        index: Input index (0-3).
        pullup: Pull-up resistor configuration.
        switch_on_threshold: ON threshold voltage in volts.
        switch_off_threshold: OFF threshold voltage in volts.
    """

    index: int
    pullup: AVIPullup
    switch_on_threshold: float
    switch_off_threshold: float


@dataclass(frozen=True)
class DecodedSystemConfig:
    """Decoded system configuration from ECU.

    Attributes:
        ecr_status: Emergency Circuit Reset status.
        can_power: CAN power status (reserved).
        can_termination_bus1: CAN bus 1 termination enabled.
    """

    ecr_status: bool
    can_power: bool
    can_termination_bus1: bool


class PD16Protocol:
    """Protocol encoder/decoder for PD16 CAN communication.

    Handles encoding of status frames (PD16→ECU) and decoding of
    control/config frames (ECU→PD16) using the multiplexed message format.

    Attributes:
        device_id: The device identifier (A, B, C, or D).
        base_id: The base CAN ID for this device.

    Example:
        >>> protocol = PD16Protocol(device_id=DeviceID.A)
        >>> can_id, data = protocol.encode_device_status(device_info)
        >>> print(f"Sending to CAN ID 0x{can_id:03X}")
    """

    def __init__(self, device_id: DeviceID = DeviceID.A) -> None:
        """Initialize protocol for a specific device.

        Args:
            device_id: The PD16 device identifier.
        """
        self._device_id = device_id
        self._base_id = _BASE_IDS[device_id]

    @property
    def device_id(self) -> DeviceID:
        """The device identifier for this protocol instance."""
        return self._device_id

    @property
    def base_id(self) -> int:
        """The base CAN ID for this device."""
        return self._base_id

    def get_can_id(self, frame_type: FrameType) -> int:
        """Get the CAN ID for a specific frame type.

        Args:
            frame_type: The frame type.

        Returns:
            The CAN ID (base + offset).
        """
        return self._base_id + frame_type

    # =========================================================================
    # Mux ID Encoding/Decoding
    # =========================================================================

    @staticmethod
    def encode_mux_id(mux_type: MuxType, index: int) -> int:
        """Encode mux type and index into a single byte.

        The mux ID byte format is:
        - Bits 7-5: I/O type (MuxType)
        - Bits 4: Reserved (0)
        - Bits 3-0: I/O index

        Args:
            mux_type: The I/O type (OUTPUT_25A, OUTPUT_8A, etc.).
            index: The I/O index within the type.

        Returns:
            Encoded mux ID byte.

        Example:
            >>> PD16Protocol.encode_mux_id(MuxType.OUTPUT_8A, 5)
            37  # (1 << 5) | 5 = 0x25
        """
        return (mux_type << 5) | (index & 0x0F)

    @staticmethod
    def decode_mux_id(mux_byte: int) -> tuple[MuxType, int]:
        """Decode mux ID byte into type and index.

        Args:
            mux_byte: The mux ID byte from a CAN frame.

        Returns:
            Tuple of (mux_type, index).

        Example:
            >>> PD16Protocol.decode_mux_id(0x25)
            (MuxType.OUTPUT_8A, 5)
        """
        mux_type = MuxType((mux_byte >> 5) & 0x07)
        index = mux_byte & 0x0F
        return mux_type, index

    # =========================================================================
    # TX Frames: PD16 → ECU (Encoding)
    # =========================================================================

    def encode_input_status_spi(
        self,
        index: int,
        state: SPIInputState,
    ) -> tuple[int, bytes]:
        """Encode SPI input status frame.

        Args:
            index: SPI input index (0-3).
            state: Current state of the SPI input.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.INPUT_STATUS)
        data = bytearray(8)

        # Byte 0: Mux ID
        data[0] = self.encode_mux_id(MuxType.INPUT_SPI, index)

        # Byte 1: State (bit 0)
        data[1] = 1 if state.state else 0

        # Bytes 2-3: Voltage (x1000, big-endian)
        voltage_raw = int(state.voltage * 1000)
        data[2] = (voltage_raw >> 8) & 0xFF
        data[3] = voltage_raw & 0xFF

        # Bytes 4-5: Duty cycle (x10, big-endian)
        duty_raw = int(state.duty_cycle * 10)
        data[4] = (duty_raw >> 8) & 0xFF
        data[5] = duty_raw & 0xFF

        # Bytes 6-7: Frequency (big-endian)
        data[6] = (state.frequency >> 8) & 0xFF
        data[7] = state.frequency & 0xFF

        return can_id, bytes(data)

    def encode_input_status_avi(
        self,
        index: int,
        state: AVIInputState,
    ) -> tuple[int, bytes]:
        """Encode AVI input status frame.

        Args:
            index: AVI input index (0-3).
            state: Current state of the AVI input.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.INPUT_STATUS)
        data = bytearray(8)

        # Byte 0: Mux ID
        data[0] = self.encode_mux_id(MuxType.INPUT_AVI, index)

        # Byte 1: State (bit 0)
        data[1] = 1 if state.state else 0

        # Bytes 2-3: Voltage (x1000, big-endian)
        voltage_raw = int(state.voltage * 1000)
        data[2] = (voltage_raw >> 8) & 0xFF
        data[3] = voltage_raw & 0xFF

        # Bytes 4-7: Unused
        return can_id, bytes(data)

    def encode_output_status_25a(
        self,
        index: int,
        state: Output25AState,
    ) -> tuple[int, bytes]:
        """Encode 25A output status frame.

        Args:
            index: Output index (0-3).
            state: Current state of the 25A output.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.OUTPUT_STATUS)
        data = bytearray(8)

        # Byte 0: Mux ID
        data[0] = self.encode_mux_id(MuxType.OUTPUT_25A, index)

        # Byte 1: Load (0-100%)
        data[1] = int(state.load) & 0xFF

        # Bytes 2-3: Voltage (x1000, big-endian)
        voltage_raw = int(state.voltage * 1000)
        data[2] = (voltage_raw >> 8) & 0xFF
        data[3] = voltage_raw & 0xFF

        # Bytes 4-5: Low side current (x1000, big-endian)
        low_current_raw = int(state.low_side_current * 1000)
        data[4] = (low_current_raw >> 8) & 0xFF
        data[5] = low_current_raw & 0xFF

        # Byte 6: High side current (x1000, single byte - limited precision)
        high_current_raw = int(state.high_side_current * 1000) & 0xFF
        data[6] = high_current_raw

        # Byte 7: Retry count (bits 7-4) + Pin state (bits 3-0)
        data[7] = ((state.retry_count & 0x0F) << 4) | (state.pin_state & 0x0F)

        return can_id, bytes(data)

    def encode_output_status_8a(
        self,
        index: int,
        state: Output8AState,
    ) -> tuple[int, bytes]:
        """Encode 8A output status frame.

        Args:
            index: Output index (0-9).
            state: Current state of the 8A output.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.OUTPUT_STATUS)
        data = bytearray(8)

        # Byte 0: Mux ID
        data[0] = self.encode_mux_id(MuxType.OUTPUT_8A, index)

        # Byte 1: Retry count (bits 7-3) + Pin state (bits 2-0)
        data[1] = ((state.retry_count & 0x1F) << 3) | (state.pin_state & 0x07)

        # Bytes 2-3: Voltage (x1000, big-endian)
        voltage_raw = int(state.voltage * 1000)
        data[2] = (voltage_raw >> 8) & 0xFF
        data[3] = voltage_raw & 0xFF

        # Bytes 4-5: Current (x1000, big-endian)
        current_raw = int(state.current * 1000)
        data[4] = (current_raw >> 8) & 0xFF
        data[5] = current_raw & 0xFF

        # Byte 6: Load (0-100%)
        data[6] = int(state.load) & 0xFF

        return can_id, bytes(data)

    def encode_output_status_hbo(
        self,
        index: int,
        state: HalfBridgeState,
    ) -> tuple[int, bytes]:
        """Encode half-bridge output status frame.

        Args:
            index: Output index (0-1).
            state: Current state of the half-bridge output.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.OUTPUT_STATUS)
        data = bytearray(8)

        # Byte 0: Mux ID
        data[0] = self.encode_mux_id(MuxType.HALF_BRIDGE, index)

        # Byte 1: Retry count (bits 7-3) + Pin state (bits 2-0)
        data[1] = ((state.retry_count & 0x1F) << 3) | (state.pin_state & 0x07)

        # Bytes 2-3: Voltage (x1000, big-endian)
        voltage_raw = int(state.voltage * 1000)
        data[2] = (voltage_raw >> 8) & 0xFF
        data[3] = voltage_raw & 0xFF

        # Bytes 4-5: Low side current (x1000, big-endian)
        low_current_raw = int(state.low_side_current * 1000)
        data[4] = (low_current_raw >> 8) & 0xFF
        data[5] = low_current_raw & 0xFF

        # Bytes 6-7: High side current (x1000, big-endian)
        high_current_raw = int(state.high_side_current * 1000)
        data[6] = (high_current_raw >> 8) & 0xFF
        data[7] = high_current_raw & 0xFF

        return can_id, bytes(data)

    def encode_device_status(
        self,
        info: PD16DeviceInfo,
    ) -> tuple[int, bytes]:
        """Encode device status frame.

        Args:
            info: Device information including firmware version and status.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.DEVICE_STATUS)
        data = bytearray(8)

        # Byte 0: Status (bits 7-4) + USB connected (bit 3) + reserved + ID conflict (bit 1)
        data[0] = (
            ((info.device_status & 0x0F) << 4)
            | ((1 if info.usb_connected else 0) << 3)
            | ((1 if info.id_conflict else 0) << 1)
        )

        # Byte 1: Boot version (bits 7-3) + FW major (bits 1-0)
        data[1] = ((info.boot_version & 0x1F) << 3) | (info.fw_major & 0x03)

        # Bytes 2-4: FW minor, bugfix, release
        data[2] = info.fw_minor & 0xFF
        data[3] = info.fw_bugfix & 0xFF
        data[4] = info.fw_release & 0xFF

        return can_id, bytes(data)

    def encode_diagnostics_voltages(
        self,
        diagnostics: PD16Diagnostics,
    ) -> tuple[int, bytes]:
        """Encode diagnostics frame variant 0 (main voltages).

        Args:
            diagnostics: Diagnostic readings.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.DIAGNOSTICS)
        data = bytearray(8)

        # Byte 0: Mux ID = 0
        data[0] = 0

        # Byte 1: Ignition switch (bit 0)
        data[1] = 1 if diagnostics.ignition_switch else 0

        # Bytes 2-3: Main rail voltage (x1000)
        main_raw = int(diagnostics.main_rail_voltage * 1000)
        data[2] = (main_raw >> 8) & 0xFF
        data[3] = main_raw & 0xFF

        # Bytes 4-5: Protected rail voltage (x1000)
        protected_raw = int(diagnostics.protected_rail_voltage * 1000)
        data[4] = (protected_raw >> 8) & 0xFF
        data[5] = protected_raw & 0xFF

        # Bytes 6-7: ECR plug voltage (x1000)
        ecr_raw = int(diagnostics.ecr_plug_voltage * 1000)
        data[6] = (ecr_raw >> 8) & 0xFF
        data[7] = ecr_raw & 0xFF

        return can_id, bytes(data)

    def encode_diagnostics_internal_voltages(
        self,
        diagnostics: PD16Diagnostics,
    ) -> tuple[int, bytes]:
        """Encode diagnostics frame variant 1 (internal voltages).

        Args:
            diagnostics: Diagnostic readings.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.DIAGNOSTICS)
        data = bytearray(8)

        # Byte 0: Mux ID = 1
        data[0] = 1

        # Byte 1: Reserved
        data[1] = 0

        # Bytes 2-3: Boost voltage (x1000)
        boost_raw = int(diagnostics.boost_voltage * 1000)
        data[2] = (boost_raw >> 8) & 0xFF
        data[3] = boost_raw & 0xFF

        # Bytes 4-5: SEPIC voltage (x1000)
        sepic_raw = int(diagnostics.sepic_voltage * 1000)
        data[4] = (sepic_raw >> 8) & 0xFF
        data[5] = sepic_raw & 0xFF

        # Bytes 6-7: ECR plug current (mA)
        data[6] = (diagnostics.ecr_plug_current >> 8) & 0xFF
        data[7] = diagnostics.ecr_plug_current & 0xFF

        return can_id, bytes(data)

    def encode_diagnostics_more_voltages(
        self,
        diagnostics: PD16Diagnostics,
    ) -> tuple[int, bytes]:
        """Encode diagnostics frame variant 2 (more voltages).

        Args:
            diagnostics: Diagnostic readings.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.DIAGNOSTICS)
        data = bytearray(8)

        # Byte 0: Mux ID = 2
        data[0] = 2

        # Byte 1: Reserved
        data[1] = 0

        # Bytes 2-3: UVLO voltage (x1000)
        uvlo_raw = int(diagnostics.uvlo_voltage * 1000)
        data[2] = (uvlo_raw >> 8) & 0xFF
        data[3] = uvlo_raw & 0xFF

        # Bytes 4-5: Sensor ground voltage (x1000)
        sg_raw = int(diagnostics.sensor_ground_voltage * 1000)
        data[4] = (sg_raw >> 8) & 0xFF
        data[5] = sg_raw & 0xFF

        # Bytes 6-7: VDD voltage (x1000)
        vdd_raw = int(diagnostics.vdd_voltage * 1000)
        data[6] = (vdd_raw >> 8) & 0xFF
        data[7] = vdd_raw & 0xFF

        return can_id, bytes(data)

    def encode_diagnostics_temperatures(
        self,
        diagnostics: PD16Diagnostics,
    ) -> tuple[int, bytes]:
        """Encode diagnostics frame variant 3 (temperatures).

        Args:
            diagnostics: Diagnostic readings.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.DIAGNOSTICS)
        data = bytearray(8)

        # Byte 0: Mux ID = 3
        data[0] = 3

        # Bytes 1-5: Temperatures (degrees C)
        data[1] = diagnostics.main_rail_temperature & 0xFF
        data[2] = diagnostics.thermistor_1_temperature & 0xFF
        data[3] = diagnostics.thermistor_2_temperature & 0xFF
        data[4] = diagnostics.thermistor_3_temperature & 0xFF
        data[5] = diagnostics.cpu_temperature & 0xFF

        # Bytes 6-7: Total current draw (x10)
        current_raw = int(diagnostics.total_current_draw * 10)
        data[6] = (current_raw >> 8) & 0xFF
        data[7] = current_raw & 0xFF

        return can_id, bytes(data)

    def encode_diagnostics_battery(
        self,
        diagnostics: PD16Diagnostics,
    ) -> tuple[int, bytes]:
        """Encode diagnostics frame variant 4 (battery and temps).

        Args:
            diagnostics: Diagnostic readings.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.DIAGNOSTICS)
        data = bytearray(8)

        # Byte 0: Mux ID = 4
        data[0] = 4

        # Byte 1: Reserved
        data[1] = 0

        # Bytes 2-3: Battery voltage (x1000)
        batt_raw = int(diagnostics.battery_voltage * 1000)
        data[2] = (batt_raw >> 8) & 0xFF
        data[3] = batt_raw & 0xFF

        # Bytes 4-5: On time (seconds)
        data[4] = (diagnostics.on_time_seconds >> 8) & 0xFF
        data[5] = diagnostics.on_time_seconds & 0xFF

        # Byte 6: Temperature statuses
        # Bits 7-6: HCO25 3&4 temp status
        # Bits 5-4: HCO25 1&2 temp status
        # Bits 3-2: TVS temp status
        # Bits 1-0: Main rail temp status
        data[6] = (
            ((diagnostics.hco25_3_4_temp_status & 0x03) << 6)
            | ((diagnostics.hco25_1_2_temp_status & 0x03) << 4)
            | ((diagnostics.tvs_temp_status & 0x03) << 2)
            | (diagnostics.main_rail_temp_status & 0x03)
        )

        return can_id, bytes(data)

    def encode_diagnostics_serial(
        self,
        info: PD16DeviceInfo,
    ) -> tuple[int, bytes]:
        """Encode diagnostics frame variant 5 (serial number).

        The serial number is a 12-digit string encoded as 6 bytes,
        with each byte containing 2 BCD-encoded digits.

        Args:
            info: Device information containing serial number.

        Returns:
            Tuple of (CAN ID, 8-byte frame data).
        """
        can_id = self.get_can_id(FrameType.DIAGNOSTICS)
        data = bytearray(8)

        # Byte 0: Mux ID = 5
        data[0] = 5

        # Byte 1: Reserved
        data[1] = 0

        # Bytes 2-7: Serial number (12 digits as 6 BCD bytes)
        serial = info.serial_number.zfill(12)
        for i in range(6):
            high_digit = int(serial[i * 2]) if serial[i * 2].isdigit() else 0
            low_digit = int(serial[i * 2 + 1]) if serial[i * 2 + 1].isdigit() else 0
            data[2 + i] = (high_digit << 4) | low_digit

        return can_id, bytes(data)

    # =========================================================================
    # RX Frames: ECU → PD16 (Decoding)
    # =========================================================================

    def decode_output_control(self, data: bytes) -> DecodedOutputControl:
        """Decode output control command from ECU.

        Args:
            data: 8-byte CAN frame data.

        Returns:
            Decoded output control with type, index, duty cycle, and frequency.

        Raises:
            ValueError: If data is not 8 bytes.
        """
        if len(data) != 8:
            msg = f"Expected 8 bytes, got {len(data)}"
            raise ValueError(msg)

        mux_type, index = self.decode_mux_id(data[0])

        # Bytes 1-2: Duty cycle (x10, big-endian)
        duty_raw = (data[1] << 8) | data[2]
        duty_cycle = duty_raw / 10.0

        # Bytes 3-4: Frequency (big-endian)
        frequency = (data[3] << 8) | data[4]

        return DecodedOutputControl(
            mux_type=mux_type,
            index=index,
            duty_cycle=duty_cycle,
            frequency=frequency,
        )

    def decode_output_config(
        self, data: bytes
    ) -> (
        DecodedOutputConfig25A
        | DecodedOutputConfig8A
        | DecodedOutputConfigHBO
        | DecodedSPIConfig
        | DecodedAVIConfig
    ):
        """Decode output/input configuration from ECU.

        Args:
            data: 8-byte CAN frame data.

        Returns:
            Decoded configuration (type depends on mux type in byte 0).

        Raises:
            ValueError: If data is not 8 bytes or mux type is invalid.
        """
        if len(data) != 8:
            msg = f"Expected 8 bytes, got {len(data)}"
            raise ValueError(msg)

        mux_type, index = self.decode_mux_id(data[0])

        if mux_type == MuxType.OUTPUT_25A:
            return self._decode_output_config_25a(data, index)
        elif mux_type == MuxType.OUTPUT_8A:
            return self._decode_output_config_8a(data, index)
        elif mux_type == MuxType.HALF_BRIDGE:
            return self._decode_output_config_hbo(data, index)
        elif mux_type == MuxType.INPUT_SPI:
            return self._decode_spi_config(data, index)
        elif mux_type == MuxType.INPUT_AVI:
            return self._decode_avi_config(data, index)
        else:
            msg = f"Unknown mux type: {mux_type}"
            raise ValueError(msg)

    def _decode_output_config_25a(self, data: bytes, index: int) -> DecodedOutputConfig25A:
        """Decode 25A output configuration."""
        # Byte 1: Retries (bits 7-5), drive type (bits 4-3),
        #         safe state (bits 2-1), active state (bit 0)
        retries = RetryCount((data[1] >> 5) & 0x07)
        drive_type = DriveType25A((data[1] >> 3) & 0x03)
        safe_state = SafeState((data[1] >> 1) & 0x03)
        active_state = ActiveState(data[1] & 0x01)

        # Byte 2: Retry delay (seconds)
        retry_delay = data[2]

        # Byte 3: Fuse current (x0.2A)
        fuse_current = data[3] * 0.2

        # Byte 4: Soft start current (x0.2A)
        soft_start_current = data[4] * 0.2

        # Byte 5: Soft start duration (x0.1s)
        soft_start_duration = data[5] * 0.1

        return DecodedOutputConfig25A(
            index=index,
            retries=retries,
            drive_type=drive_type,
            safe_state=safe_state,
            active_state=active_state,
            retry_delay=retry_delay,
            fuse_current=fuse_current,
            soft_start_current=soft_start_current,
            soft_start_duration=soft_start_duration,
        )

    def _decode_output_config_8a(self, data: bytes, index: int) -> DecodedOutputConfig8A:
        """Decode 8A output configuration."""
        # Byte 1: Retries (bits 7-5), drive type (bits 4-3),
        #         safe state (bits 2-1), active state (bit 0)
        retries = RetryCount((data[1] >> 5) & 0x07)
        drive_type = DriveType8A((data[1] >> 3) & 0x03)
        safe_state = SafeState((data[1] >> 1) & 0x03)
        active_state = ActiveState(data[1] & 0x01)

        # Byte 2: Retry delay (seconds)
        retry_delay = data[2]

        # Byte 3: Fuse current (x0.2A)
        fuse_current = data[3] * 0.2

        return DecodedOutputConfig8A(
            index=index,
            retries=retries,
            drive_type=drive_type,
            safe_state=safe_state,
            active_state=active_state,
            retry_delay=retry_delay,
            fuse_current=fuse_current,
        )

    def _decode_output_config_hbo(self, data: bytes, index: int) -> DecodedOutputConfigHBO:
        """Decode half-bridge output configuration."""
        # Byte 1: Retries (bits 7-5), drive type (bits 4-3),
        #         safe state (bits 2-1), active state (bit 0)
        retries = RetryCount((data[1] >> 5) & 0x07)
        drive_type = DriveTypeHBO((data[1] >> 3) & 0x03)
        safe_state = SafeState((data[1] >> 1) & 0x03)
        active_state = ActiveState(data[1] & 0x01)

        # Byte 2: Retry delay (seconds)
        retry_delay = data[2]

        return DecodedOutputConfigHBO(
            index=index,
            retries=retries,
            drive_type=drive_type,
            safe_state=safe_state,
            active_state=active_state,
            retry_delay=retry_delay,
        )

    def _decode_spi_config(self, data: bytes, index: int) -> DecodedSPIConfig:
        """Decode SPI input configuration."""
        # Byte 1: Pullup (bit 1), edge select (bit 0)
        pullup = bool((data[1] >> 1) & 0x01)
        edge_select = SPIEdge(data[1] & 0x01)

        # Bytes 4-5: Upper threshold (x1000, big-endian)
        threshold_raw = (data[4] << 8) | data[5]
        upper_threshold = threshold_raw / 1000.0

        # Bytes 6-7: Glitch filter (microseconds, big-endian)
        glitch_filter = (data[6] << 8) | data[7]

        return DecodedSPIConfig(
            index=index,
            pullup=pullup,
            edge_select=edge_select,
            upper_threshold=upper_threshold,
            glitch_filter=glitch_filter,
        )

    def _decode_avi_config(self, data: bytes, index: int) -> DecodedAVIConfig:
        """Decode AVI input configuration."""
        # Byte 1: Pullup (bits 2-0)
        pullup = AVIPullup(data[1] & 0x07)

        # Bytes 2-3: Switch on threshold (x1000, big-endian)
        on_raw = (data[2] << 8) | data[3]
        switch_on_threshold = on_raw / 1000.0

        # Bytes 4-5: Switch off threshold (x1000, big-endian)
        off_raw = (data[4] << 8) | data[5]
        switch_off_threshold = off_raw / 1000.0

        return DecodedAVIConfig(
            index=index,
            pullup=pullup,
            switch_on_threshold=switch_on_threshold,
            switch_off_threshold=switch_off_threshold,
        )

    def decode_system_config(self, data: bytes) -> DecodedSystemConfig:
        """Decode system configuration from ECU.

        Args:
            data: 8-byte CAN frame data.

        Returns:
            Decoded system configuration.

        Raises:
            ValueError: If data is not 8 bytes.
        """
        if len(data) != 8:
            msg = f"Expected 8 bytes, got {len(data)}"
            raise ValueError(msg)

        # Byte 0: ECR status (bit 4), CAN power (bit 3), termination (bit 1)
        ecr_status = bool((data[0] >> 4) & 0x01)
        can_power = bool((data[0] >> 3) & 0x01)
        can_termination_bus1 = bool((data[0] >> 1) & 0x01)

        return DecodedSystemConfig(
            ecr_status=ecr_status,
            can_power=can_power,
            can_termination_bus1=can_termination_bus1,
        )

    def is_pd16_frame(self, can_id: int) -> bool:
        """Check if a CAN ID belongs to this PD16 device.

        Args:
            can_id: The CAN ID to check.

        Returns:
            True if the CAN ID is within this device's range.
        """
        return self._base_id <= can_id < self._base_id + 8

    def get_frame_type(self, can_id: int) -> FrameType | None:
        """Get the frame type from a CAN ID.

        Args:
            can_id: The CAN ID.

        Returns:
            The frame type, or None if not a valid PD16 frame.
        """
        if not self.is_pd16_frame(can_id):
            return None
        offset = can_id - self._base_id
        try:
            return FrameType(offset)
        except ValueError:
            return None
