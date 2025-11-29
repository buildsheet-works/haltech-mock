"""Tests for stdout interfaces.

These tests focus on defensive testing - catching bugs before users do.
"""

from __future__ import annotations

import io
from unittest.mock import MagicMock

import pytest

from haltech_mock.interfaces.stdout import CaptureInterface, NullInterface, StdoutInterface


class TestStdoutInterface:
    """Tests for StdoutInterface."""

    def test_send_after_close_raises(self) -> None:
        """Sending after close should raise RuntimeError."""
        output = io.StringIO()
        interface = StdoutInterface(output=output)

        interface.close()

        with pytest.raises(RuntimeError, match="Interface is closed"):
            interface.send(0x360, b"\x00" * 8)

    def test_is_open_changes_after_close(self) -> None:
        """is_open should be False after close()."""
        interface = StdoutInterface()

        assert interface.is_open
        interface.close()
        assert not interface.is_open

    def test_frame_count_increments(self) -> None:
        """frame_count should increment on each send."""
        output = io.StringIO()
        interface = StdoutInterface(output=output)

        assert interface.frame_count == 0
        interface.send(0x360, b"\x00" * 8)
        assert interface.frame_count == 1
        interface.send(0x360, b"\x00" * 8)
        assert interface.frame_count == 2

    def test_frame_format_matches_candump(self) -> None:
        """Output should match candump format."""
        output = io.StringIO()
        interface = StdoutInterface(output=output, show_timestamp=False, interface_name="vcan0")

        interface.send(0x360, bytes([0x0D, 0xAC, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]))

        line = output.getvalue().strip()
        assert line == "vcan0 360#0DAC000000000000"

    def test_timestamp_included_when_enabled(self) -> None:
        """Output should include timestamp when show_timestamp=True."""
        output = io.StringIO()
        interface = StdoutInterface(output=output, show_timestamp=True)

        interface.send(0x360, b"\x00" * 8)

        line = output.getvalue().strip()
        # Timestamp format: (1234567890.123456)
        assert line.startswith("(")
        assert ")" in line

    def test_timestamp_excluded_when_disabled(self) -> None:
        """Output should not include timestamp when show_timestamp=False."""
        output = io.StringIO()
        interface = StdoutInterface(output=output, show_timestamp=False)

        interface.send(0x360, b"\x00" * 8)

        line = output.getvalue().strip()
        assert not line.startswith("(")

    def test_custom_interface_name(self) -> None:
        """Custom interface name should appear in output."""
        output = io.StringIO()
        interface = StdoutInterface(output=output, show_timestamp=False, interface_name="can1")

        interface.send(0x360, b"\x00" * 8)

        line = output.getvalue().strip()
        assert line.startswith("can1 ")

    def test_custom_output_stream(self) -> None:
        """Custom output stream should receive frames."""
        output = io.StringIO()
        interface = StdoutInterface(output=output)

        interface.send(0x360, b"\x00" * 8)

        assert len(output.getvalue()) > 0

    def test_hex_formatting_all_values(self) -> None:
        """All byte values should format correctly as hex."""
        output = io.StringIO()
        interface = StdoutInterface(output=output, show_timestamp=False)

        # Test edge values: 0x00, 0x0F, 0xF0, 0xFF
        interface.send(0x360, bytes([0x00, 0x0F, 0xF0, 0xFF, 0x00, 0x00, 0x00, 0x00]))

        line = output.getvalue().strip()
        # Should have 000FF0FF padded with zeros
        assert "000FF0FF00000000" in line

    def test_flush_called_after_send(self) -> None:
        """flush() should be called after each send."""
        mock_output = MagicMock()
        interface = StdoutInterface(output=mock_output)

        interface.send(0x360, b"\x00" * 8)

        mock_output.flush.assert_called()


class TestNullInterface:
    """Tests for NullInterface."""

    def test_send_after_close_raises(self) -> None:
        """Sending after close should raise RuntimeError."""
        interface = NullInterface()
        interface.close()

        with pytest.raises(RuntimeError, match="Interface is closed"):
            interface.send(0x360, b"\x00" * 8)

    def test_is_open_changes_after_close(self) -> None:
        """is_open should be False after close()."""
        interface = NullInterface()

        assert interface.is_open
        interface.close()
        assert not interface.is_open

    def test_frame_count_increments(self) -> None:
        """frame_count should increment even though frames are discarded."""
        interface = NullInterface()

        assert interface.frame_count == 0
        interface.send(0x360, b"\x00" * 8)
        assert interface.frame_count == 1
        interface.send(0x360, b"\x00" * 8)
        assert interface.frame_count == 2

    def test_send_is_silent(self) -> None:
        """send() should not produce any output."""
        interface = NullInterface()

        # Should complete without any side effects
        interface.send(0x360, b"\x00" * 8)
        interface.send(0xFFF, b"\xff" * 8)

        assert interface.frame_count == 2


class TestCaptureInterface:
    """Tests for CaptureInterface."""

    def test_send_after_close_raises(self) -> None:
        """Sending after close should raise RuntimeError."""
        interface = CaptureInterface()
        interface.close()

        with pytest.raises(RuntimeError, match="Interface is closed"):
            interface.send(0x360, b"\x00" * 8)

    def test_is_open_changes_after_close(self) -> None:
        """is_open should be False after close()."""
        interface = CaptureInterface()

        assert interface.is_open
        interface.close()
        assert not interface.is_open

    def test_frame_count_increments(self) -> None:
        """frame_count should increment on each send."""
        interface = CaptureInterface()

        assert interface.frame_count == 0
        interface.send(0x360, b"\x00" * 8)
        assert interface.frame_count == 1

    def test_frames_captured(self) -> None:
        """frames property should contain all sent frames."""
        interface = CaptureInterface()

        interface.send(0x360, b"\x01\x02\x03\x04\x05\x06\x07\x08")
        interface.send(0x361, b"\x11\x12\x13\x14\x15\x16\x17\x18")

        frames = interface.frames
        assert len(frames) == 2
        assert frames[0] == (0x360, b"\x01\x02\x03\x04\x05\x06\x07\x08")
        assert frames[1] == (0x361, b"\x11\x12\x13\x14\x15\x16\x17\x18")

    def test_frames_returns_copy(self) -> None:
        """frames property should return a copy, not the internal list."""
        interface = CaptureInterface()
        interface.send(0x360, b"\x00" * 8)

        frames = interface.frames
        frames.clear()  # Modify the returned list

        # Internal list should be unchanged
        assert interface.frame_count == 1

    def test_get_frames_by_id(self) -> None:
        """get_frames_by_id should filter frames correctly."""
        interface = CaptureInterface()

        interface.send(0x360, b"\x01" * 8)
        interface.send(0x361, b"\x02" * 8)
        interface.send(0x360, b"\x03" * 8)

        frames_360 = interface.get_frames_by_id(0x360)
        assert len(frames_360) == 2
        assert frames_360[0] == b"\x01" * 8
        assert frames_360[1] == b"\x03" * 8

        frames_361 = interface.get_frames_by_id(0x361)
        assert len(frames_361) == 1

    def test_get_frames_by_id_empty(self) -> None:
        """get_frames_by_id should return empty list for unknown ID."""
        interface = CaptureInterface()
        interface.send(0x360, b"\x00" * 8)

        frames = interface.get_frames_by_id(0xFFF)
        assert frames == []

    def test_clear(self) -> None:
        """clear() should remove all captured frames."""
        interface = CaptureInterface()
        interface.send(0x360, b"\x00" * 8)
        interface.send(0x361, b"\x00" * 8)

        assert interface.frame_count == 2

        interface.clear()

        assert interface.frame_count == 0
        assert interface.frames == []
