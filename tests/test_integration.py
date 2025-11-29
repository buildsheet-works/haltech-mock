"""Integration tests for haltech-mock.

These tests verify full workflows from simulator configuration through
frame generation and validation. They focus on:
- Simulator -> Interface -> Frame validation
- Protocol encoding/decoding roundtrips
- Scenario playback produces expected frames
- End-to-end data integrity
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from haltech_mock.interfaces.stdout import CaptureInterface
from haltech_mock.protocol import Decoder, Encoder, load_protocol
from haltech_mock.simulator import HaltechSimulator


class TestSimulatorInterfaceIntegration:
    """Tests for simulator to interface integration."""

    def test_simulator_sends_frames_to_interface(self) -> None:
        """Simulator should send frames to the interface."""
        interface = CaptureInterface()
        sim = HaltechSimulator(interface=interface)

        sim.set_channel("RPM", 3500)
        sim.send_all_frames()

        assert interface.frame_count > 0
        # 0x360 is the frame containing RPM
        frames_360 = interface.get_frames_by_id(0x360)
        assert len(frames_360) >= 1

    def test_simulator_encodes_rpm_correctly(self) -> None:
        """Simulator should encode RPM correctly in frame 0x360."""
        interface = CaptureInterface()
        protocol = load_protocol()
        decoder = Decoder(protocol)
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        test_rpm = 4500
        sim.set_channel("RPM", test_rpm)
        sim.send_all_frames()

        frames_360 = interface.get_frames_by_id(0x360)
        assert len(frames_360) >= 1

        decoded = decoder.decode_frame("0x360", frames_360[0])
        assert "RPM" in decoded
        # Allow small tolerance for encoding/decoding
        assert abs(decoded["RPM"] - test_rpm) < 1

    def test_simulator_encodes_multiple_channels(self) -> None:
        """Simulator should correctly encode multiple channels."""
        interface = CaptureInterface()
        protocol = load_protocol()
        decoder = Decoder(protocol)
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        # Set multiple channels in frame 0x360
        sim.set_channel("RPM", 3000)
        sim.set_channel("Manifold Pressure", 101.3)
        sim.set_channel("Throttle Position", 25.5)
        sim.send_all_frames()

        frames_360 = interface.get_frames_by_id(0x360)
        decoded = decoder.decode_frame("0x360", frames_360[0])

        assert abs(decoded["RPM"] - 3000) < 1
        assert abs(decoded["Manifold Pressure"] - 101.3) < 0.5
        assert abs(decoded["Throttle Position"] - 25.5) < 0.5

    def test_simulator_context_manager_closes_interface(self) -> None:
        """Simulator context manager should close interface on exit."""
        interface = CaptureInterface()

        with HaltechSimulator(interface=interface) as sim:
            sim.set_channel("RPM", 1000)
            sim.send_all_frames()

        assert not interface.is_open

    def test_simulator_unit_conversion_celsius(self) -> None:
        """Simulator should convert Celsius to Kelvin correctly."""
        interface = CaptureInterface()
        protocol = load_protocol()
        decoder = Decoder(protocol)
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        # 85°C should be 358.15K
        sim.set_channel("Coolant Temperature", 85, units="C")
        sim.send_all_frames()

        # Coolant temp is in frame 0x3E0
        frames = interface.get_frames_by_id(0x3E0)
        if frames:
            decoded = decoder.decode_frame("0x3E0", frames[0])
            if "Coolant Temperature" in decoded:
                # The conversion from Kelvin should give ~358K
                assert 355 < decoded["Coolant Temperature"] < 365

    def test_simulator_unit_conversion_psi(self) -> None:
        """Simulator should convert PSI to kPa correctly."""
        interface = CaptureInterface()
        sim = HaltechSimulator(interface=interface)

        # 14.7 PSI should be approximately 101.3 kPa
        sim.set_channel("Oil Pressure", 14.7, units="psi")
        assert abs(sim.get_channel("Oil Pressure") - 101.3) < 0.5


class TestEncoderDecoderRoundtrip:
    """Tests for encoding/decoding roundtrip integrity."""

    def test_rpm_roundtrip(self) -> None:
        """RPM encoding/decoding roundtrip should preserve value."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        values = {"RPM": 5500}
        encoded = encoder.encode_frame("0x360", values)
        decoded = decoder.decode_frame("0x360", encoded)

        assert abs(decoded["RPM"] - 5500) < 1

    @given(st.integers(min_value=0, max_value=16000))
    @settings(max_examples=100)
    def test_rpm_roundtrip_property(self, rpm: int) -> None:
        """Property test: RPM roundtrip preserves value for all valid RPMs."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        values = {"RPM": float(rpm)}
        encoded = encoder.encode_frame("0x360", values)
        decoded = decoder.decode_frame("0x360", encoded)

        assert abs(decoded["RPM"] - rpm) < 1

    def test_throttle_position_roundtrip(self) -> None:
        """Throttle position encoding/decoding roundtrip should preserve value."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        values = {"Throttle Position": 75.5}
        encoded = encoder.encode_frame("0x360", values)
        decoded = decoder.decode_frame("0x360", encoded)

        assert abs(decoded["Throttle Position"] - 75.5) < 0.5

    @given(st.floats(min_value=0.0, max_value=100.0))
    @settings(max_examples=50)
    def test_throttle_position_roundtrip_property(self, throttle: float) -> None:
        """Property test: Throttle position roundtrip preserves value."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        values = {"Throttle Position": throttle}
        encoded = encoder.encode_frame("0x360", values)
        decoded = decoder.decode_frame("0x360", encoded)

        assert abs(decoded["Throttle Position"] - throttle) < 0.5

    def test_battery_voltage_roundtrip(self) -> None:
        """Battery voltage encoding/decoding roundtrip should preserve value."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        values = {"Battery Voltage": 13.8}
        encoded = encoder.encode_frame("0x372", values)
        decoded = decoder.decode_frame("0x372", encoded)

        assert abs(decoded["Battery Voltage"] - 13.8) < 0.1

    def test_multiple_channels_same_frame_roundtrip(self) -> None:
        """Multiple channels in same frame should all roundtrip correctly."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        # Frame 0x360 has RPM, Manifold Pressure, Throttle Position, and more
        values = {
            "RPM": 3500,
            "Manifold Pressure": 120.0,
            "Throttle Position": 45.0,
        }
        encoded = encoder.encode_frame("0x360", values)
        decoded = decoder.decode_frame("0x360", encoded)

        assert abs(decoded["RPM"] - 3500) < 1
        assert abs(decoded["Manifold Pressure"] - 120.0) < 0.5
        assert abs(decoded["Throttle Position"] - 45.0) < 0.5

    def test_knock_retard_roundtrip(self) -> None:
        """Knock retard encoding/decoding roundtrip should preserve value."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        # Knock retard is unsigned in the protocol (represents retard amount)
        values = {"Knock Retard Bank 1": 5.0}
        encoded = encoder.encode_frame("0x36A", values)
        decoded = decoder.decode_frame("0x36A", encoded)

        assert abs(decoded["Knock Retard Bank 1"] - 5.0) < 0.5


class TestBitFieldIntegration:
    """Tests for bit field encoding/decoding in full workflow."""

    def test_status_flags_roundtrip(self) -> None:
        """Status flag bit fields should roundtrip correctly."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        # Frame 0x3E4 has many status flags
        values = {
            "Check Engine Light": True,
            "Launch Control Active": True,
        }
        encoded = encoder.encode_frame("0x3E4", values)
        decoded = decoder.decode_frame("0x3E4", encoded)

        assert decoded.get("Check Engine Light") is True
        assert decoded.get("Launch Control Active") is True

    def test_simulator_sets_bit_flags(self) -> None:
        """Simulator should correctly set bit flag channels."""
        interface = CaptureInterface()
        protocol = load_protocol()
        decoder = Decoder(protocol)
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        sim.set_channel("Check Engine Light", True)
        sim.send_all_frames()

        frames = interface.get_frames_by_id(0x3E4)
        if frames:
            decoded = decoder.decode_frame("0x3E4", frames[0])
            assert decoded.get("Check Engine Light") is True


class TestProtocolValidation:
    """Tests for protocol definition integrity."""

    def test_all_frames_encodable(self) -> None:
        """All protocol frames should be encodable without error."""
        protocol = load_protocol()
        encoder = Encoder(protocol)

        for frame_id in protocol.frames:
            # Should not raise
            encoded = encoder.encode_frame(frame_id, {})
            assert len(encoded) == 8

    def test_all_frames_decodable(self) -> None:
        """All protocol frames should be decodable without error."""
        protocol = load_protocol()
        decoder = Decoder(protocol)

        for frame_id in protocol.frames:
            # Should not raise with all zeros
            decoded = decoder.decode_frame(frame_id, b"\x00" * 8)
            assert isinstance(decoded, dict)

    def test_frame_id_formats_consistent(self) -> None:
        """Frame IDs should be accepted in both string and int format."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        # Test with 0x360
        values = {"RPM": 3000}

        # String format
        encoded_str = encoder.encode_frame("0x360", values)
        decoded_str = decoder.decode_frame("0x360", encoded_str)

        # Integer format
        encoded_int = encoder.encode_frame(0x360, values)
        decoded_int = decoder.decode_frame(0x360, encoded_int)

        assert encoded_str == encoded_int
        assert decoded_str == decoded_int


class TestEdgeCases:
    """Tests for edge cases and boundary conditions."""

    def test_zero_rpm_encodes_correctly(self) -> None:
        """Zero RPM should encode and decode correctly."""
        interface = CaptureInterface()
        protocol = load_protocol()
        decoder = Decoder(protocol)
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        sim.set_channel("RPM", 0)
        sim.send_all_frames()

        frames = interface.get_frames_by_id(0x360)
        decoded = decoder.decode_frame("0x360", frames[0])
        assert decoded["RPM"] == 0

    def test_max_rpm_encodes_correctly(self) -> None:
        """Maximum RPM should encode correctly without overflow."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        # 16-bit unsigned max for RPM channel = 65535 raw
        # With conversion x/1, that's 65535 RPM
        # Most real engines max around 15000-20000
        values = {"RPM": 15000}
        encoded = encoder.encode_frame("0x360", values)
        decoded = decoder.decode_frame("0x360", encoded)

        assert abs(decoded["RPM"] - 15000) < 1

    def test_encoder_handles_missing_channels(self) -> None:
        """Encoder should handle frames with only some channels set."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        # Only set one channel, others should be zero
        values = {"RPM": 3500}
        encoded = encoder.encode_frame("0x360", values)
        decoded = decoder.decode_frame("0x360", encoded)

        assert abs(decoded["RPM"] - 3500) < 1
        # Other channels should be at their zero-encoded value
        assert decoded["Throttle Position"] == 0

    def test_unknown_frame_id_raises(self) -> None:
        """Unknown frame ID should raise ValueError."""
        protocol = load_protocol()
        encoder = Encoder(protocol)
        decoder = Decoder(protocol)

        with pytest.raises(ValueError, match="Unknown frame"):
            encoder.encode_frame("0xFFF", {"RPM": 1000})

        with pytest.raises(ValueError, match="Unknown frame"):
            decoder.decode_frame("0xFFF", b"\x00" * 8)

    def test_invalid_data_length_raises(self) -> None:
        """Decoder should raise on invalid data length."""
        protocol = load_protocol()
        decoder = Decoder(protocol)

        with pytest.raises(ValueError, match="Expected 8 bytes"):
            decoder.decode_frame("0x360", b"\x00" * 4)

    def test_unknown_channel_in_simulator_raises(self) -> None:
        """Setting unknown channel should raise ValueError."""
        interface = CaptureInterface()
        sim = HaltechSimulator(interface=interface)

        with pytest.raises(ValueError, match="Unknown channel"):
            sim.set_channel("Nonexistent Channel", 100)


class TestFrameSchedulerIntegration:
    """Tests for frame scheduler integration with simulator."""

    def test_scheduler_groups_frames_by_rate(self) -> None:
        """Scheduler should correctly group frames by transmission rate."""
        interface = CaptureInterface()
        sim = HaltechSimulator(interface=interface)

        rates = sim._scheduler.get_rates()
        # Protocol should have at least one rate
        assert len(rates) > 0

        for rate in rates:
            frames = sim._scheduler.get_frames_for_rate(rate)
            assert len(frames) > 0
            assert all(f.startswith("0x") for f in frames)

    def test_run_once_sends_frames(self) -> None:
        """_run_once should send frames that are due."""
        interface = CaptureInterface()
        sim = HaltechSimulator(interface=interface)

        # First run should send all frames (initialized with -inf time)
        sim._run_once()

        # Should have sent at least some frames
        assert interface.frame_count > 0

    def test_multiple_send_all_frames_increments_count(self) -> None:
        """Calling send_all_frames multiple times should increment frame count."""
        interface = CaptureInterface()
        sim = HaltechSimulator(interface=interface)

        sim.send_all_frames()
        count1 = interface.frame_count

        sim.send_all_frames()
        count2 = interface.frame_count

        assert count2 == count1 * 2


class TestStateManagement:
    """Tests for simulator state management."""

    def test_state_persists_across_sends(self) -> None:
        """Channel values should persist across multiple send_all_frames calls."""
        interface = CaptureInterface()
        protocol = load_protocol()
        decoder = Decoder(protocol)
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        sim.set_channel("RPM", 4000)
        sim.send_all_frames()

        frames1 = interface.get_frames_by_id(0x360)
        decoded1 = decoder.decode_frame("0x360", frames1[-1])

        interface.clear()
        sim.send_all_frames()

        frames2 = interface.get_frames_by_id(0x360)
        decoded2 = decoder.decode_frame("0x360", frames2[-1])

        assert abs(decoded1["RPM"] - decoded2["RPM"]) < 1

    def test_channel_update_reflected_in_next_send(self) -> None:
        """Updated channel values should be reflected in next frame send."""
        interface = CaptureInterface()
        protocol = load_protocol()
        decoder = Decoder(protocol)
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        sim.set_channel("RPM", 2000)
        sim.send_all_frames()

        frames1 = interface.get_frames_by_id(0x360)
        decoded1 = decoder.decode_frame("0x360", frames1[-1])

        sim.set_channel("RPM", 6000)
        interface.clear()
        sim.send_all_frames()

        frames2 = interface.get_frames_by_id(0x360)
        decoded2 = decoder.decode_frame("0x360", frames2[-1])

        assert abs(decoded1["RPM"] - 2000) < 1
        assert abs(decoded2["RPM"] - 6000) < 1

    def test_get_channel_returns_set_value(self) -> None:
        """get_channel should return value that was set."""
        interface = CaptureInterface()
        sim = HaltechSimulator(interface=interface)

        sim.set_channel("RPM", 5500)
        assert abs(sim.get_channel("RPM") - 5500) < 1

        sim.set_channel("Throttle Position", 67.5)
        assert abs(sim.get_channel("Throttle Position") - 67.5) < 0.1
