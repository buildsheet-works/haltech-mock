"""Base CAN interface protocol and types.

This module defines the abstract interface that all CAN implementations
must follow. Uses Python's Protocol for structural subtyping (duck typing).

Example:
    Implementing a custom CAN interface::

        class MyCANInterface:
            def send(self, arbitration_id: int, data: bytes) -> None:
                # Send frame over custom hardware
                ...

            def close(self) -> None:
                # Clean up resources
                ...

            @property
            def is_open(self) -> bool:
                return self._connected
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class CANInterface(Protocol):
    """Protocol defining the minimal CAN bus interface for sending frames.

    This is a structural protocol - any class implementing these methods
    is considered a valid CANInterface without explicit inheritance.

    Implementations can target virtual CAN (vcan), real hardware (socketcan),
    or debug output (stdout).
    """

    def send(self, arbitration_id: int, data: bytes) -> None:
        """Send a CAN frame to the bus.

        Args:
            arbitration_id: CAN arbitration ID (11-bit standard or 29-bit extended).
            data: Frame payload data (up to 8 bytes for standard CAN).

        Raises:
            RuntimeError: If the interface is not open.
        """
        ...

    def close(self) -> None:
        """Close the interface and release any resources.

        After calling close(), the interface should not be used for sending.
        """
        ...

    @property
    def is_open(self) -> bool:
        """Check if the interface is open and ready for communication.

        Returns:
            True if the interface is ready to send/receive frames.
        """
        ...


@runtime_checkable
class CANInterfaceWithReceive(CANInterface, Protocol):
    """Extended protocol for interfaces that support receiving CAN frames.

    Adds receive capability to the base CANInterface for bidirectional
    communication.
    """

    def receive(self, timeout: float | None = None) -> tuple[int, bytes] | None:
        """Receive a CAN frame from the bus.

        Args:
            timeout: Maximum time to wait in seconds. None for blocking wait.

        Returns:
            Tuple of (arbitration_id, data) if a frame is received,
            None if timeout expires without receiving a frame.
        """
        ...
