"""Tests for SocketCAN interfaces.

These tests mock the python-can library to test the interface logic
without requiring actual CAN hardware.
"""

from __future__ import annotations

import sys
from unittest.mock import MagicMock

from haltech_mock.interfaces.socketcan import SocketCANInterface, VirtualCANInterface


class TestSocketCANInterface:
    """Tests for SocketCANInterface."""

    def test_lazy_open_creates_bus_on_first_send(self) -> None:
        """Bus should be created on first send, not in __init__."""
        interface = SocketCANInterface(channel="vcan0")

        # Bus should not exist yet
        assert interface._bus is None
        assert not interface.is_open

    def test_close_before_open_no_error(self) -> None:
        """close() before bus is opened should not raise."""
        interface = SocketCANInterface(channel="vcan0")

        # Should not raise
        interface.close()

        assert interface._bus is None

    def test_channel_property(self) -> None:
        """channel property should return the channel name."""
        interface = SocketCANInterface(channel="can1")
        assert interface.channel == "can1"

    def test_frame_count_starts_at_zero(self) -> None:
        """frame_count should start at 0."""
        interface = SocketCANInterface(channel="vcan0")
        assert interface.frame_count == 0

    def test_is_open_false_initially(self) -> None:
        """is_open should be False before bus is opened."""
        interface = SocketCANInterface(channel="vcan0")
        assert not interface.is_open


class TestSocketCANInterfaceWithMocking:
    """Tests for SocketCANInterface that require mocking python-can."""

    def setup_method(self) -> None:
        """Set up mock can module."""
        self.mock_can = MagicMock()
        self.mock_bus = MagicMock()
        self.mock_can.Bus.return_value = self.mock_bus
        self.original_modules = sys.modules.copy()
        sys.modules["can"] = self.mock_can

    def teardown_method(self) -> None:
        """Restore original modules."""
        sys.modules.clear()
        sys.modules.update(self.original_modules)

    def test_send_creates_bus_once(self) -> None:
        """_ensure_open should only create bus once."""
        interface = SocketCANInterface(channel="vcan0")

        # First send creates bus
        interface.send(0x360, b"\x00" * 8)
        assert self.mock_can.Bus.call_count == 1

        # Second send reuses bus
        interface.send(0x360, b"\x00" * 8)
        assert self.mock_can.Bus.call_count == 1

    def test_send_increments_frame_count(self) -> None:
        """frame_count should increment on each send."""
        interface = SocketCANInterface(channel="vcan0")

        assert interface.frame_count == 0
        interface.send(0x360, b"\x00" * 8)
        assert interface.frame_count == 1
        interface.send(0x360, b"\x00" * 8)
        assert interface.frame_count == 2

    def test_send_creates_correct_message(self) -> None:
        """send() should create Message with correct parameters."""
        interface = SocketCANInterface(channel="vcan0")
        interface.send(0x360, b"\x01\x02\x03\x04\x05\x06\x07\x08")

        # Check Message was created with correct args
        self.mock_can.Message.assert_called_once_with(
            arbitration_id=0x360,
            data=b"\x01\x02\x03\x04\x05\x06\x07\x08",
            is_extended_id=False,
        )

    def test_close_shuts_down_bus(self) -> None:
        """close() should shut down the bus."""
        interface = SocketCANInterface(channel="vcan0")
        interface.send(0x360, b"\x00" * 8)  # Opens bus

        interface.close()

        self.mock_bus.shutdown.assert_called_once()
        assert interface._bus is None

    def test_double_close_no_error(self) -> None:
        """Calling close() twice should not raise."""
        interface = SocketCANInterface(channel="vcan0")
        interface.send(0x360, b"\x00" * 8)

        interface.close()
        interface.close()  # Should not raise

        # shutdown should only be called once
        self.mock_bus.shutdown.assert_called_once()

    def test_receive_returns_message(self) -> None:
        """receive() should return (arbitration_id, data) tuple."""
        mock_message = MagicMock()
        mock_message.arbitration_id = 0x360
        mock_message.data = bytearray([0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08])
        self.mock_bus.recv.return_value = mock_message

        interface = SocketCANInterface(channel="vcan0")
        result = interface.receive(timeout=1.0)

        assert result is not None
        can_id, data = result
        assert can_id == 0x360
        assert data == bytes([0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08])

    def test_receive_timeout_returns_none(self) -> None:
        """receive() should return None on timeout."""
        self.mock_bus.recv.return_value = None

        interface = SocketCANInterface(channel="vcan0")
        result = interface.receive(timeout=0.0)

        assert result is None

    def test_receive_passes_timeout(self) -> None:
        """receive() should pass timeout to bus.recv()."""
        self.mock_bus.recv.return_value = None

        interface = SocketCANInterface(channel="vcan0")
        interface.receive(timeout=5.0)

        self.mock_bus.recv.assert_called_once_with(timeout=5.0)

    def test_is_open_true_after_send(self) -> None:
        """is_open should be True after bus is opened."""
        interface = SocketCANInterface(channel="vcan0")
        interface.send(0x360, b"\x00" * 8)

        assert interface.is_open

    def test_is_open_false_after_close(self) -> None:
        """is_open should be False after close()."""
        interface = SocketCANInterface(channel="vcan0")
        interface.send(0x360, b"\x00" * 8)
        interface.close()

        assert not interface.is_open

    def test_bus_creation_parameters(self) -> None:
        """Bus should be created with correct parameters."""
        interface = SocketCANInterface(
            channel="can0",
            bitrate=500_000,
            receive_own_messages=True,
        )
        interface.send(0x360, b"\x00" * 8)

        self.mock_can.Bus.assert_called_once_with(
            channel="can0",
            interface="socketcan",
            bitrate=500_000,
            receive_own_messages=True,
        )


class TestVirtualCANInterfaceWithMocking:
    """Tests for VirtualCANInterface that require mocking python-can."""

    def setup_method(self) -> None:
        """Set up mock can module."""
        self.mock_can = MagicMock()
        self.mock_bus = MagicMock()
        self.mock_can.Bus.return_value = self.mock_bus
        self.original_modules = sys.modules.copy()
        sys.modules["can"] = self.mock_can

    def teardown_method(self) -> None:
        """Restore original modules."""
        sys.modules.clear()
        sys.modules.update(self.original_modules)

    def test_defaults_to_vcan0(self) -> None:
        """VirtualCANInterface should default to vcan0."""
        interface = VirtualCANInterface()
        interface.send(0x360, b"\x00" * 8)

        self.mock_can.Bus.assert_called_once()
        call_kwargs = self.mock_can.Bus.call_args[1]
        assert call_kwargs["channel"] == "vcan0"

    def test_bitrate_is_zero(self) -> None:
        """VirtualCANInterface should use bitrate=0."""
        interface = VirtualCANInterface()
        interface.send(0x360, b"\x00" * 8)

        call_kwargs = self.mock_can.Bus.call_args[1]
        assert call_kwargs["bitrate"] == 0

    def test_receive_own_messages_default_true(self) -> None:
        """VirtualCANInterface should default to receive_own_messages=True."""
        interface = VirtualCANInterface()
        interface.send(0x360, b"\x00" * 8)

        call_kwargs = self.mock_can.Bus.call_args[1]
        assert call_kwargs["receive_own_messages"] is True

    def test_custom_channel(self) -> None:
        """VirtualCANInterface should support custom channel."""
        interface = VirtualCANInterface(channel="vcan1")
        interface.send(0x360, b"\x00" * 8)

        call_kwargs = self.mock_can.Bus.call_args[1]
        assert call_kwargs["channel"] == "vcan1"
