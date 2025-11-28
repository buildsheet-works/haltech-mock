"""Tests for protocol loading and encoding/decoding."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from haltech_mock.models import ChannelDefinition, ProtocolDefinition
from haltech_mock.protocol import (
    ConversionParser,
    Decoder,
    Encoder,
    load_protocol,
)


class TestProtocolLoading:
    """Tests for protocol JSON loading."""

    def test_load_protocol_from_default_path(self) -> None:
        """Test loading protocol from default path."""
        protocol = load_protocol()
        assert isinstance(protocol, ProtocolDefinition)
        assert protocol.protocol.name == "Haltech CAN Broadcast Protocol"
        assert protocol.protocol.version == "2.35.0"

    def test_load_protocol_has_frames(self) -> None:
        """Test that loaded protocol has expected frames."""
        protocol = load_protocol()
        assert len(protocol.frames) > 0
        assert "0x360" in protocol.frames
        assert protocol.frames["0x360"].name == "Engine Core 1"

    def test_load_protocol_frame_has_channels(self) -> None:
        """Test that frames have channels."""
        protocol = load_protocol()
        frame = protocol.frames["0x360"]
        assert len(frame.channels) > 0
        channel_names = [c.name for c in frame.channels]
        assert "RPM" in channel_names

    def test_get_channel_by_name(self) -> None:
        """Test finding a channel by name."""
        protocol = load_protocol()
        result = protocol.get_channel("RPM")
        assert result is not None
        frame_id, channel = result
        assert frame_id == "0x360"
        assert channel.name == "RPM"

    def test_get_unknown_channel_returns_none(self) -> None:
        """Test that unknown channel returns None."""
        protocol = load_protocol()
        result = protocol.get_channel("NonExistentChannel")
        assert result is None


class TestConversionParser:
    """Tests for conversion expression parsing."""

    def test_identity_conversion(self) -> None:
        """Test identity conversion 'x'."""
        parser = ConversionParser("x")
        assert parser.forward(100) == 100
        assert parser.reverse(100) == 100

    def test_division_conversion(self) -> None:
        """Test division conversion 'x / 10'."""
        parser = ConversionParser("x / 10")
        assert parser.forward(1000) == 100
        assert parser.reverse(100) == 1000

    def test_multiplication_conversion(self) -> None:
        """Test multiplication conversion 'x * 10'."""
        parser = ConversionParser("x * 10")
        assert parser.forward(100) == 1000
        assert parser.reverse(1000) == 100

    def test_division_with_offset(self) -> None:
        """Test conversion with division and offset '(x / 10) - 101.3'."""
        parser = ConversionParser("(x / 10) - 101.3")
        # Forward: raw=1013 -> 1013/10 - 101.3 = 0
        assert abs(parser.forward(1013) - 0) < 0.01
        # Reverse: eng=0 -> (0 + 101.3) * 10 = 1013
        assert abs(parser.reverse(0) - 1013) < 0.01

    def test_complex_conversion(self) -> None:
        """Test complex conversion '(x * 11 / 50) - 101.3'."""
        parser = ConversionParser("(x * 11 / 50) - 101.3")
        # Forward: raw=460 -> 460 * 11/50 - 101.3 = 101.2 - 101.3 = -0.1
        assert abs(parser.forward(460) - (-0.1)) < 0.01


class TestEncoderDecoder:
    """Tests for encoding and decoding values."""

    @pytest.fixture
    def protocol(self) -> ProtocolDefinition:
        """Load protocol for tests."""
        return load_protocol()

    @pytest.fixture
    def encoder(self, protocol: ProtocolDefinition) -> Encoder:
        """Create encoder for tests."""
        return Encoder(protocol)

    @pytest.fixture
    def decoder(self, protocol: ProtocolDefinition) -> Decoder:
        """Create decoder for tests."""
        return Decoder(protocol)

    def test_encode_rpm(self, encoder: Encoder, protocol: ProtocolDefinition) -> None:
        """Test encoding RPM value."""
        result = protocol.get_channel("RPM")
        assert result is not None
        _, channel = result
        assert isinstance(channel, ChannelDefinition)

        encoded = encoder.encode_channel_value(channel, 3500)
        # RPM conversion is "x", so 3500 -> bytes for 3500
        # Big endian 16-bit: 0x0DAC
        assert encoded == bytes([0x0D, 0xAC])

    def test_decode_rpm(self, decoder: Decoder) -> None:
        """Test decoding RPM value from frame."""
        # Frame 0x360 with RPM in bytes 0-1
        data = bytes([0x0D, 0xAC, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
        values = decoder.decode_frame("0x360", data)
        assert abs(values["RPM"] - 3500) < 0.1

    def test_encode_decode_roundtrip(
        self,
        encoder: Encoder,
        decoder: Decoder,
        protocol: ProtocolDefinition,
    ) -> None:
        """Test that encoding then decoding returns original value."""
        result = protocol.get_channel("RPM")
        assert result is not None
        frame_id, channel = result
        assert isinstance(channel, ChannelDefinition)

        original = 5000.0
        encoded = encoder.encode_channel_value(channel, original)

        # Create full frame with encoded bytes
        data = bytearray(8)
        for i, byte_idx in enumerate(channel.bytes):
            data[byte_idx] = encoded[i]

        values = decoder.decode_frame(frame_id, bytes(data))
        assert abs(values["RPM"] - original) < 1


class TestHypothesisRoundtrip:
    """Property-based tests for encode/decode roundtrips."""

    @pytest.fixture
    def protocol(self) -> ProtocolDefinition:
        """Load protocol for tests."""
        return load_protocol()

    @pytest.fixture
    def encoder(self, protocol: ProtocolDefinition) -> Encoder:
        """Create encoder for tests."""
        return Encoder(protocol)

    @pytest.fixture
    def decoder(self, protocol: ProtocolDefinition) -> Decoder:
        """Create decoder for tests."""
        return Decoder(protocol)

    @given(rpm=st.integers(min_value=0, max_value=15000))
    def test_rpm_roundtrip(self, rpm: int) -> None:
        """Test RPM encode/decode roundtrip with hypothesis."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        result = protocol.get_channel("RPM")
        assert result is not None
        frame_id, channel = result
        assert isinstance(channel, ChannelDefinition)

        encoded = encoder.encode_channel_value(channel, float(rpm))
        data = bytearray(8)
        for i, byte_idx in enumerate(channel.bytes):
            data[byte_idx] = encoded[i]

        values = decoder.decode_frame(frame_id, bytes(data))
        # RPM is identity conversion, should roundtrip exactly
        assert values["RPM"] == rpm

    @given(throttle=st.floats(min_value=0, max_value=100, allow_nan=False))
    def test_throttle_roundtrip(self, throttle: float) -> None:
        """Test throttle position encode/decode roundtrip."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        result = protocol.get_channel("Throttle Position")
        assert result is not None
        frame_id, channel = result
        assert isinstance(channel, ChannelDefinition)

        encoded = encoder.encode_channel_value(channel, throttle)
        data = bytearray(8)
        for i, byte_idx in enumerate(channel.bytes):
            data[byte_idx] = encoded[i]

        values = decoder.decode_frame(frame_id, bytes(data))
        # Throttle has x/10 conversion, so precision is 0.1
        assert abs(values["Throttle Position"] - throttle) < 0.1
