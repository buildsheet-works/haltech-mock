"""Simulators for Haltech CAN devices.

This package contains simulator implementations for various Haltech devices:
- PD16: Power Distribution Module simulator with bidirectional communication

Example:
    Running a PD16 simulator::

        from haltech_mock.simulators.pd16 import PD16Simulator
        from haltech_mock.protocols.pd16 import DeviceID
        from haltech_mock.interfaces import SocketCANInterface

        interface = SocketCANInterface("vcan0")
        sim = PD16Simulator(interface=interface, device_id=DeviceID.A)
        sim.start()
"""

from __future__ import annotations

from haltech_mock.simulators.pd16 import PD16Simulator

__all__ = [
    "PD16Simulator",
]
