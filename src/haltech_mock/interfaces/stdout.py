"""Stdout CAN interface for debugging and piping.

This module provides CAN interface implementations that output to text
streams rather than actual CAN hardware. Useful for debugging, testing,
and piping frame data to other tools.

Example:
    Printing frames to stdout in candump format::

        interface = StdoutInterface()
        interface.send(0x360, bytes([0x0D, 0xAC, ...]))
        # Output: (1234567890.123456) stdout 360#0DAC...
"""

from __future__ import annotations

import sys
from typing import TextIO


class StdoutInterface:
    """CAN interface that prints frames to stdout in candump format.

    Outputs frames in a format compatible with Linux candump utility,
    making it easy to debug and pipe to other CAN tools.

    Attributes:
        frame_count: Number of frames sent since creation.

    Example:
        >>> interface = StdoutInterface(show_timestamp=False)
        >>> interface.send(0x360, b'\\x0d\\xac\\x00\\x00\\x00\\x00\\x00\\x00')
        stdout 360#0DAC00000000000
    """

    def __init__(
        self,
        *,
        output: TextIO | None = None,
        interface_name: str = "stdout",
        show_timestamp: bool = True,
    ) -> None:
        """Initialize stdout interface.

        Args:
            output: Output stream to write to. Defaults to sys.stdout.
            interface_name: Interface name to display in output.
            show_timestamp: Whether to include Unix timestamps in output.
        """
        self._output = output or sys.stdout
        self._interface_name = interface_name
        self._show_timestamp = show_timestamp
        self._is_open = True
        self._frame_count = 0

    def send(self, arbitration_id: int, data: bytes) -> None:
        """Send a CAN frame by printing to stdout.

        Args:
            arbitration_id: CAN arbitration ID
            data: Frame data (up to 8 bytes)
        """
        if not self._is_open:
            msg = "Interface is closed"
            raise RuntimeError(msg)

        # Format: interface arbitration_id#data_hex
        # Example: vcan0 360#0DAC03E8...
        data_hex = "".join(f"{b:02X}" for b in data)

        if self._show_timestamp:
            import time

            timestamp = time.time()
            line = f"({timestamp:.6f}) {self._interface_name} {arbitration_id:03X}#{data_hex}"
        else:
            line = f"{self._interface_name} {arbitration_id:03X}#{data_hex}"

        print(line, file=self._output)
        self._output.flush()
        self._frame_count += 1

    def close(self) -> None:
        """Close the interface."""
        self._is_open = False

    @property
    def is_open(self) -> bool:
        """Check if the interface is open."""
        return self._is_open

    @property
    def frame_count(self) -> int:
        """Get the number of frames sent."""
        return self._frame_count


class NullInterface:
    """CAN interface that discards all frames silently.

    Useful for testing, benchmarking, and dry-run scenarios where
    you want to exercise the code without any I/O overhead.

    Attributes:
        frame_count: Number of frames sent (even though discarded).

    Example:
        >>> interface = NullInterface()
        >>> interface.send(0x360, b'\\x00' * 8)  # Silently discarded
        >>> interface.frame_count
        1
    """

    def __init__(self) -> None:
        """Initialize null interface."""
        self._is_open = True
        self._frame_count = 0

    def send(self, arbitration_id: int, data: bytes) -> None:  # noqa: ARG002
        """Discard a CAN frame.

        Args:
            arbitration_id: CAN arbitration ID (ignored)
            data: Frame data (ignored)
        """
        if not self._is_open:
            msg = "Interface is closed"
            raise RuntimeError(msg)
        self._frame_count += 1

    def close(self) -> None:
        """Close the interface."""
        self._is_open = False

    @property
    def is_open(self) -> bool:
        """Check if the interface is open."""
        return self._is_open

    @property
    def frame_count(self) -> int:
        """Get the number of frames sent."""
        return self._frame_count


class CaptureInterface:
    """CAN interface that records all frames for testing verification.

    Records arbitration ID and data for each frame sent, allowing tests
    to verify correct frame content without I/O overhead.

    Attributes:
        frame_count: Number of frames captured.
        frames: List of (arbitration_id, data) tuples.

    Example:
        >>> interface = CaptureInterface()
        >>> interface.send(0x360, b'\\x0d\\xac\\x00\\x00')
        >>> interface.frames
        [(0x360, b'\\x0d\\xac\\x00\\x00')]
        >>> interface.get_frames_by_id(0x360)
        [b'\\x0d\\xac\\x00\\x00']
    """

    def __init__(self) -> None:
        """Initialize capture interface."""
        self._frames: list[tuple[int, bytes]] = []
        self._is_open = True

    def send(self, arbitration_id: int, data: bytes) -> None:
        """Capture a CAN frame.

        Args:
            arbitration_id: CAN arbitration ID
            data: Frame data (up to 8 bytes)

        Raises:
            RuntimeError: If interface is closed.
        """
        if not self._is_open:
            msg = "Interface is closed"
            raise RuntimeError(msg)
        self._frames.append((arbitration_id, data))

    def close(self) -> None:
        """Close the interface."""
        self._is_open = False

    @property
    def is_open(self) -> bool:
        """Check if the interface is open."""
        return self._is_open

    @property
    def frame_count(self) -> int:
        """Get the number of frames captured."""
        return len(self._frames)

    @property
    def frames(self) -> list[tuple[int, bytes]]:
        """Get a copy of all captured frames."""
        return self._frames.copy()

    def get_frames_by_id(self, can_id: int) -> list[bytes]:
        """Get frame data for a specific CAN ID.

        Args:
            can_id: The CAN arbitration ID to filter by.

        Returns:
            List of frame data bytes matching the CAN ID.
        """
        return [data for (id_, data) in self._frames if id_ == can_id]

    def clear(self) -> None:
        """Clear all captured frames."""
        self._frames.clear()
