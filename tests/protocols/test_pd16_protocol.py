"""Tests for the PD16 protocol encoder/decoder.

Uses hypothesis for property-based testing of encoding/decoding roundtrips.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from haltech_mock.models.pd16 import (
    AVIInputState,
    HalfBridgeState,
    Output8AState,
    Output25AState,
    PD16DeviceInfo,
    PD16Diagnostics,
    PinState,
    SPIInputState,
)
from haltech_mock.models.pd16.enums import (
    ActiveState,
    DeviceStatus,
    DriveType25A,
    MuxType,
    RetryCount,
    SafeState,
    SPIEdge,
)
from haltech_mock.protocols.pd16 import (
    DeviceID,
    FrameType,
    PD16Protocol,
)

# =============================================================================
# Test fixtures and strategies
# =============================================================================


@pytest.fixture
def protocol() -> PD16Protocol:
    """Create a protocol instance for testing."""
    return PD16Protocol(device_id=DeviceID.A)


# Hypothesis strategies for state objects
output_25a_state_strategy = st.builds(
    Output25AState,
    duty_cycle=st.floats(min_value=0.0, max_value=100.0, allow_nan=False),
    frequency=st.integers(min_value=0, max_value=1000),
    voltage=st.floats(min_value=0.0, max_value=16.0, allow_nan=False),
    low_side_current=st.floats(min_value=0.0, max_value=50.0, allow_nan=False),
    high_side_current=st.floats(min_value=0.0, max_value=0.255, allow_nan=False),  # Single byte
    load=st.floats(min_value=0.0, max_value=100.0, allow_nan=False),
    pin_state=st.sampled_from(list(PinState)),
    retry_count=st.integers(min_value=0, max_value=15),  # 4 bits
)

output_8a_state_strategy = st.builds(
    Output8AState,
    duty_cycle=st.floats(min_value=0.0, max_value=100.0, allow_nan=False),
    frequency=st.integers(min_value=0, max_value=1000),
    voltage=st.floats(min_value=0.0, max_value=16.0, allow_nan=False),
    current=st.floats(min_value=0.0, max_value=8.0, allow_nan=False),
    load=st.floats(min_value=0.0, max_value=100.0, allow_nan=False),
    pin_state=st.sampled_from(
        [PinState.OPERATIONAL, PinState.HIGH_CURRENT, PinState.OVER_CURRENT, PinState.SHORT_CIRCUIT]
    ),  # 3 bits
    retry_count=st.integers(min_value=0, max_value=30),
)

hbo_state_strategy = st.builds(
    HalfBridgeState,
    duty_cycle=st.floats(min_value=0.0, max_value=100.0, allow_nan=False),
    frequency=st.integers(min_value=0, max_value=1000),
    voltage=st.floats(min_value=0.0, max_value=16.0, allow_nan=False),
    low_side_current=st.floats(min_value=0.0, max_value=50.0, allow_nan=False),
    high_side_current=st.floats(min_value=0.0, max_value=50.0, allow_nan=False),
    pin_state=st.sampled_from(
        [PinState.OPERATIONAL, PinState.HIGH_CURRENT, PinState.OVER_CURRENT, PinState.SHORT_CIRCUIT]
    ),
    retry_count=st.integers(min_value=0, max_value=31),
)

spi_input_state_strategy = st.builds(
    SPIInputState,
    state=st.booleans(),
    voltage=st.floats(min_value=0.0, max_value=5.0, allow_nan=False),
    duty_cycle=st.floats(min_value=0.0, max_value=100.0, allow_nan=False),
    frequency=st.integers(min_value=0, max_value=1000),
)

avi_input_state_strategy = st.builds(
    AVIInputState,
    state=st.booleans(),
    voltage=st.floats(min_value=0.0, max_value=5.0, allow_nan=False),
)


# =============================================================================
# Mux ID tests
# =============================================================================


class TestMuxIdEncoding:
    """Tests for mux ID encoding and decoding."""

    def test_encode_decode_roundtrip_all_types(self) -> None:
        """Verify roundtrip for all mux types."""
        for mux_type in MuxType:
            for index in range(16):
                encoded = PD16Protocol.encode_mux_id(mux_type, index)
                decoded_type, decoded_index = PD16Protocol.decode_mux_id(encoded)
                assert decoded_type == mux_type
                assert decoded_index == index

    @given(
        mux_type=st.sampled_from(list(MuxType)),
        index=st.integers(min_value=0, max_value=15),
    )
    def test_encode_decode_roundtrip_hypothesis(self, mux_type: MuxType, index: int) -> None:
        """Property-based test for mux ID roundtrip."""
        encoded = PD16Protocol.encode_mux_id(mux_type, index)
        decoded_type, decoded_index = PD16Protocol.decode_mux_id(encoded)
        assert decoded_type == mux_type
        assert decoded_index == index

    def test_mux_id_bit_layout(self) -> None:
        """Verify mux ID has correct bit layout."""
        # Type in bits 7-5, index in bits 3-0
        # OUTPUT_25A = 0, so type bits are 000
        assert PD16Protocol.encode_mux_id(MuxType.OUTPUT_25A, 0) == 0b00000000
        assert PD16Protocol.encode_mux_id(MuxType.OUTPUT_25A, 3) == 0b00000011

        # OUTPUT_8A = 1, so type bits are 001
        assert PD16Protocol.encode_mux_id(MuxType.OUTPUT_8A, 0) == 0b00100000
        assert PD16Protocol.encode_mux_id(MuxType.OUTPUT_8A, 5) == 0b00100101

        # INPUT_AVI = 4, so type bits are 100
        assert PD16Protocol.encode_mux_id(MuxType.INPUT_AVI, 2) == 0b10000010


# =============================================================================
# Device ID and CAN ID tests
# =============================================================================


class TestDeviceIdAndCanId:
    """Tests for device ID and CAN ID handling."""

    def test_base_ids(self) -> None:
        """Verify base CAN IDs for each device."""
        assert PD16Protocol(DeviceID.A).base_id == 0x6D0
        assert PD16Protocol(DeviceID.B).base_id == 0x6D8
        assert PD16Protocol(DeviceID.C).base_id == 0x6E0
        assert PD16Protocol(DeviceID.D).base_id == 0x6E8

    def test_get_can_id(self) -> None:
        """Verify CAN ID calculation for frame types."""
        protocol = PD16Protocol(DeviceID.A)
        assert protocol.get_can_id(FrameType.OUTPUT_CONTROL) == 0x6D0
        assert protocol.get_can_id(FrameType.OUTPUT_CONFIG) == 0x6D1
        assert protocol.get_can_id(FrameType.SYSTEM_CONFIG) == 0x6D2
        assert protocol.get_can_id(FrameType.INPUT_STATUS) == 0x6D3
        assert protocol.get_can_id(FrameType.OUTPUT_STATUS) == 0x6D4
        assert protocol.get_can_id(FrameType.DEVICE_STATUS) == 0x6D5
        assert protocol.get_can_id(FrameType.DIAGNOSTICS) == 0x6D6

    def test_is_pd16_frame(self) -> None:
        """Verify frame identification."""
        protocol = PD16Protocol(DeviceID.A)
        # Valid range 0x6D0 - 0x6D7
        assert protocol.is_pd16_frame(0x6D0)
        assert protocol.is_pd16_frame(0x6D7)
        assert not protocol.is_pd16_frame(0x6CF)
        assert not protocol.is_pd16_frame(0x6D8)

    def test_get_frame_type(self) -> None:
        """Verify frame type extraction."""
        protocol = PD16Protocol(DeviceID.B)
        assert protocol.get_frame_type(0x6D8) == FrameType.OUTPUT_CONTROL
        assert protocol.get_frame_type(0x6DB) == FrameType.INPUT_STATUS
        assert protocol.get_frame_type(0x6D0) is None  # Device A, not B


# =============================================================================
# Output control encoding/decoding tests
# =============================================================================


class TestOutputControlRoundtrip:
    """Tests for output control encoding/decoding roundtrips."""

    @given(
        mux_type=st.sampled_from([MuxType.OUTPUT_25A, MuxType.OUTPUT_8A, MuxType.HALF_BRIDGE]),
        index=st.integers(min_value=0, max_value=9),
        duty_cycle=st.floats(min_value=0.0, max_value=100.0, allow_nan=False),
        frequency=st.integers(min_value=0, max_value=1000),
    )
    @settings(max_examples=100)
    def test_output_control_roundtrip(
        self,
        mux_type: MuxType,
        index: int,
        duty_cycle: float,
        frequency: int,
    ) -> None:
        """Verify output control encode/decode roundtrip."""
        # Encode the command (simulating ECU sending to PD16)
        data = bytearray(8)
        data[0] = PD16Protocol.encode_mux_id(mux_type, index)
        duty_raw = int(duty_cycle * 10)
        data[1] = (duty_raw >> 8) & 0xFF
        data[2] = duty_raw & 0xFF
        data[3] = (frequency >> 8) & 0xFF
        data[4] = frequency & 0xFF

        # Decode the command
        protocol = PD16Protocol()
        result = protocol.decode_output_control(bytes(data))

        assert result.mux_type == mux_type
        assert result.index == index
        # Allow small floating point tolerance
        assert abs(result.duty_cycle - (duty_raw / 10.0)) < 0.01
        assert result.frequency == frequency


# =============================================================================
# Input status encoding tests
# =============================================================================


class TestInputStatusEncoding:
    """Tests for input status encoding."""

    @given(
        index=st.integers(min_value=0, max_value=3),
        state=spi_input_state_strategy,
    )
    @settings(max_examples=50)
    def test_spi_input_status_encoding(
        self,
        index: int,
        state: SPIInputState,
    ) -> None:
        """Verify SPI input status encoding produces valid frame."""
        protocol = PD16Protocol()
        can_id, data = protocol.encode_input_status_spi(index, state)

        assert can_id == protocol.get_can_id(FrameType.INPUT_STATUS)
        assert len(data) == 8

        # Verify mux ID
        mux_type, mux_index = PD16Protocol.decode_mux_id(data[0])
        assert mux_type == MuxType.INPUT_SPI
        assert mux_index == index

        # Verify state bit
        assert (data[1] & 0x01) == (1 if state.state else 0)

    @given(
        index=st.integers(min_value=0, max_value=3),
        state=avi_input_state_strategy,
    )
    @settings(max_examples=50)
    def test_avi_input_status_encoding(
        self,
        index: int,
        state: AVIInputState,
    ) -> None:
        """Verify AVI input status encoding produces valid frame."""
        protocol = PD16Protocol()
        can_id, data = protocol.encode_input_status_avi(index, state)

        assert can_id == protocol.get_can_id(FrameType.INPUT_STATUS)
        assert len(data) == 8

        # Verify mux ID
        mux_type, mux_index = PD16Protocol.decode_mux_id(data[0])
        assert mux_type == MuxType.INPUT_AVI
        assert mux_index == index


# =============================================================================
# Output status encoding tests
# =============================================================================


class TestOutputStatusEncoding:
    """Tests for output status encoding."""

    @given(
        index=st.integers(min_value=0, max_value=3),
        state=output_25a_state_strategy,
    )
    @settings(max_examples=50)
    def test_25a_output_status_encoding(
        self,
        index: int,
        state: Output25AState,
    ) -> None:
        """Verify 25A output status encoding produces valid frame."""
        protocol = PD16Protocol()
        can_id, data = protocol.encode_output_status_25a(index, state)

        assert can_id == protocol.get_can_id(FrameType.OUTPUT_STATUS)
        assert len(data) == 8

        # Verify mux ID
        mux_type, mux_index = PD16Protocol.decode_mux_id(data[0])
        assert mux_type == MuxType.OUTPUT_25A
        assert mux_index == index

        # Verify load byte
        assert data[1] == int(state.load) & 0xFF

    @given(
        index=st.integers(min_value=0, max_value=9),
        state=output_8a_state_strategy,
    )
    @settings(max_examples=50)
    def test_8a_output_status_encoding(
        self,
        index: int,
        state: Output8AState,
    ) -> None:
        """Verify 8A output status encoding produces valid frame."""
        protocol = PD16Protocol()
        can_id, data = protocol.encode_output_status_8a(index, state)

        assert can_id == protocol.get_can_id(FrameType.OUTPUT_STATUS)
        assert len(data) == 8

        # Verify mux ID
        mux_type, mux_index = PD16Protocol.decode_mux_id(data[0])
        assert mux_type == MuxType.OUTPUT_8A
        assert mux_index == index

    @given(
        index=st.integers(min_value=0, max_value=1),
        state=hbo_state_strategy,
    )
    @settings(max_examples=50)
    def test_hbo_output_status_encoding(
        self,
        index: int,
        state: HalfBridgeState,
    ) -> None:
        """Verify half-bridge output status encoding produces valid frame."""
        protocol = PD16Protocol()
        can_id, data = protocol.encode_output_status_hbo(index, state)

        assert can_id == protocol.get_can_id(FrameType.OUTPUT_STATUS)
        assert len(data) == 8

        # Verify mux ID
        mux_type, mux_index = PD16Protocol.decode_mux_id(data[0])
        assert mux_type == MuxType.HALF_BRIDGE
        assert mux_index == index


# =============================================================================
# Device status encoding tests
# =============================================================================


class TestDeviceStatusEncoding:
    """Tests for device status encoding."""

    def test_device_status_basic(self) -> None:
        """Test device status encoding with default values."""
        protocol = PD16Protocol()
        info = PD16DeviceInfo()
        can_id, data = protocol.encode_device_status(info)

        assert can_id == protocol.get_can_id(FrameType.DEVICE_STATUS)
        assert len(data) == 8

        # Default: IN_FIRMWARE (1), not USB connected, no ID conflict
        status = (data[0] >> 4) & 0x0F
        assert status == DeviceStatus.IN_FIRMWARE

    def test_device_status_with_usb(self) -> None:
        """Test device status with USB connected."""
        protocol = PD16Protocol()
        info = PD16DeviceInfo(usb_connected=True)
        _, data = protocol.encode_device_status(info)

        usb_bit = (data[0] >> 3) & 0x01
        assert usb_bit == 1

    def test_device_status_firmware_version(self) -> None:
        """Test device status firmware version encoding."""
        protocol = PD16Protocol()
        info = PD16DeviceInfo(
            fw_major=2,
            fw_minor=35,
            fw_bugfix=1,
            fw_release=42,
        )
        _, data = protocol.encode_device_status(info)

        assert (data[1] & 0x03) == 2  # fw_major in bits 1-0
        assert data[2] == 35  # fw_minor
        assert data[3] == 1  # fw_bugfix
        assert data[4] == 42  # fw_release


# =============================================================================
# Diagnostics encoding tests
# =============================================================================


class TestDiagnosticsEncoding:
    """Tests for diagnostics frame encoding."""

    def test_diagnostics_voltages(self) -> None:
        """Test diagnostics mux 0 (main voltages)."""
        protocol = PD16Protocol()
        diag = PD16Diagnostics(
            ignition_switch=True,
            main_rail_voltage=13.8,
            protected_rail_voltage=13.7,
            ecr_plug_voltage=13.6,
        )
        can_id, data = protocol.encode_diagnostics_voltages(diag)

        assert can_id == protocol.get_can_id(FrameType.DIAGNOSTICS)
        assert data[0] == 0  # Mux ID 0
        assert data[1] == 1  # Ignition on

    def test_diagnostics_temperatures(self) -> None:
        """Test diagnostics mux 3 (temperatures)."""
        protocol = PD16Protocol()
        diag = PD16Diagnostics(
            main_rail_temperature=50,
            thermistor_1_temperature=45,
            thermistor_2_temperature=48,
            thermistor_3_temperature=47,
            cpu_temperature=55,
            total_current_draw=25.5,
        )
        _, data = protocol.encode_diagnostics_temperatures(diag)

        assert data[0] == 3  # Mux ID 3
        assert data[1] == 50  # Main rail temp
        assert data[2] == 45  # Thermistor 1
        assert data[5] == 55  # CPU temp

    def test_diagnostics_serial_number(self) -> None:
        """Test diagnostics mux 5 (serial number)."""
        protocol = PD16Protocol()
        info = PD16DeviceInfo(serial_number="123456789012")
        _, data = protocol.encode_diagnostics_serial(info)

        assert data[0] == 5  # Mux ID 5
        # Serial number encoded as BCD pairs
        assert data[2] == 0x12  # Digits 1-2
        assert data[3] == 0x34  # Digits 3-4
        assert data[4] == 0x56  # Digits 5-6


# =============================================================================
# Configuration decoding tests
# =============================================================================


class TestConfigDecoding:
    """Tests for configuration frame decoding."""

    def test_decode_25a_config(self) -> None:
        """Test 25A output configuration decoding."""
        protocol = PD16Protocol()

        # Build a config frame
        data = bytearray(8)
        data[0] = PD16Protocol.encode_mux_id(MuxType.OUTPUT_25A, 2)
        # Byte 1: retries=5 (011), drive=high_side (01), safe=inactive (00), active=high (1)
        data[1] = (3 << 5) | (1 << 3) | (0 << 1) | 1
        data[2] = 10  # retry delay
        data[3] = 125  # fuse current = 125 * 0.2 = 25A
        data[4] = 50  # soft start current = 50 * 0.2 = 10A
        data[5] = 20  # soft start duration = 20 * 0.1 = 2s

        result = protocol.decode_output_config(bytes(data))

        assert result.index == 2
        assert result.retries == RetryCount.RETRY_5
        assert result.drive_type == DriveType25A.HIGH_SIDE
        assert result.safe_state == SafeState.INACTIVE
        assert result.active_state == ActiveState.HIGH
        assert result.retry_delay == 10
        assert abs(result.fuse_current - 25.0) < 0.01
        assert abs(result.soft_start_current - 10.0) < 0.01
        assert abs(result.soft_start_duration - 2.0) < 0.01

    def test_decode_spi_config(self) -> None:
        """Test SPI input configuration decoding."""
        protocol = PD16Protocol()

        data = bytearray(8)
        data[0] = PD16Protocol.encode_mux_id(MuxType.INPUT_SPI, 1)
        data[1] = (1 << 1) | 1  # pullup=True, edge=rising
        data[4] = 0x09  # threshold high byte
        data[5] = 0xC4  # threshold low byte = 2500 = 2.5V
        data[6] = 0x00  # glitch high byte
        data[7] = 0x64  # glitch low byte = 100us

        result = protocol.decode_output_config(bytes(data))

        assert result.index == 1
        assert result.pullup is True
        assert result.edge_select == SPIEdge.RISING
        assert abs(result.upper_threshold - 2.5) < 0.01
        assert result.glitch_filter == 100

    def test_decode_system_config(self) -> None:
        """Test system configuration decoding."""
        protocol = PD16Protocol()

        # Byte 0: ECR (bit 4), CAN power (bit 3), termination (bit 1)
        data = bytes([0b00010010, 0, 0, 0, 0, 0, 0, 0])

        result = protocol.decode_system_config(data)

        assert result.ecr_status is True
        assert result.can_power is False
        assert result.can_termination_bus1 is True


# =============================================================================
# Error handling tests
# =============================================================================


class TestErrorHandling:
    """Tests for error handling in protocol methods."""

    def test_decode_output_control_wrong_length(self) -> None:
        """Verify error on wrong data length."""
        protocol = PD16Protocol()
        with pytest.raises(ValueError, match="Expected 8 bytes"):
            protocol.decode_output_control(bytes(5))

    def test_decode_output_config_wrong_length(self) -> None:
        """Verify error on wrong data length."""
        protocol = PD16Protocol()
        with pytest.raises(ValueError, match="Expected 8 bytes"):
            protocol.decode_output_config(bytes(7))

    def test_decode_system_config_wrong_length(self) -> None:
        """Verify error on wrong data length."""
        protocol = PD16Protocol()
        with pytest.raises(ValueError, match="Expected 8 bytes"):
            protocol.decode_system_config(bytes(4))
