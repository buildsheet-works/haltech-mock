"""CAN bus interface abstractions and implementations."""

from __future__ import annotations

from haltech_mock.interfaces.base import CANInterface, CANInterfaceWithReceive
from haltech_mock.interfaces.socketcan import SocketCANInterface, VirtualCANInterface
from haltech_mock.interfaces.stdout import NullInterface, StdoutInterface

__all__ = [
    "CANInterface",
    "CANInterfaceWithReceive",
    "NullInterface",
    "SocketCANInterface",
    "StdoutInterface",
    "VirtualCANInterface",
]
