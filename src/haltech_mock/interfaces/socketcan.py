"""SocketCAN interfaces for Linux CAN bus support."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import can


class SocketCANInterface:
    """CAN interface using python-can with SocketCAN.

    Works with both virtual CAN (vcan) and real CAN hardware on Linux.
    """

    def __init__(
        self,
        channel: str = "vcan0",
        bitrate: int = 1_000_000,
        *,
        receive_own_messages: bool = False,
    ) -> None:
        """Initialize SocketCAN interface.

        Args:
            channel: CAN interface name (e.g., 'vcan0', 'can0')
            bitrate: Bus bitrate in bits per second
            receive_own_messages: Whether to receive messages we send
        """
        self._channel = channel
        self._bitrate = bitrate
        self._receive_own_messages = receive_own_messages
        self._bus: can.BusABC | None = None
        self._frame_count = 0

    def _ensure_open(self) -> can.BusABC:
        """Ensure the bus is open and return it."""
        if self._bus is None:
            import can

            self._bus = can.Bus(
                channel=self._channel,
                interface="socketcan",
                bitrate=self._bitrate,
                receive_own_messages=self._receive_own_messages,
            )
        return self._bus

    def send(self, arbitration_id: int, data: bytes) -> None:
        """Send a CAN frame.

        Args:
            arbitration_id: CAN arbitration ID
            data: Frame data (up to 8 bytes)
        """
        import can

        bus = self._ensure_open()
        message = can.Message(
            arbitration_id=arbitration_id,
            data=data,
            is_extended_id=False,
        )
        bus.send(message)
        self._frame_count += 1

    def receive(self, timeout: float | None = None) -> tuple[int, bytes] | None:
        """Receive a CAN frame.

        Args:
            timeout: Timeout in seconds (None for blocking)

        Returns:
            Tuple of (arbitration_id, data) or None if timeout
        """
        bus = self._ensure_open()
        message = bus.recv(timeout=timeout)
        if message is None:
            return None
        return (message.arbitration_id, bytes(message.data))

    def close(self) -> None:
        """Close the interface."""
        if self._bus is not None:
            self._bus.shutdown()
            self._bus = None

    @property
    def is_open(self) -> bool:
        """Check if the interface is open."""
        return self._bus is not None

    @property
    def frame_count(self) -> int:
        """Get the number of frames sent."""
        return self._frame_count

    @property
    def channel(self) -> str:
        """Get the channel name."""
        return self._channel


class VirtualCANInterface(SocketCANInterface):
    """Convenience class for virtual CAN interfaces.

    Same as SocketCANInterface but with vcan-friendly defaults.
    """

    def __init__(
        self,
        channel: str = "vcan0",
        *,
        receive_own_messages: bool = True,
    ) -> None:
        """Initialize virtual CAN interface.

        Args:
            channel: Virtual CAN interface name (e.g., 'vcan0')
            receive_own_messages: Whether to receive messages we send
        """
        # Virtual CAN doesn't use bitrate
        super().__init__(
            channel=channel,
            bitrate=0,
            receive_own_messages=receive_own_messages,
        )
