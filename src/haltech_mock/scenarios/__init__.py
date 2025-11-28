"""Scenario definitions and runners for Haltech device simulations.

This package contains scenario support for various Haltech devices:
- PD16: Power Distribution Module scenarios

Example:
    Running a PD16 scenario::

        from haltech_mock.simulators.pd16 import PD16Simulator
        from haltech_mock.scenarios.pd16 import PD16ScenarioRunner, create_lights_scenario
        from haltech_mock.interfaces import SocketCANInterface

        interface = SocketCANInterface("vcan0")
        sim = PD16Simulator(interface=interface)
        runner = PD16ScenarioRunner(sim)

        scenario = create_lights_scenario()
        await runner.run(scenario)
"""

from __future__ import annotations

from haltech_mock.scenarios.pd16 import (
    PD16Scenario,
    PD16ScenarioRunner,
    PD16Stage,
    create_cooling_scenario,
    create_fault_scenario,
    create_fuel_pump_scenario,
    create_lights_scenario,
    create_startup_scenario,
)

__all__ = [
    "PD16Scenario",
    "PD16ScenarioRunner",
    "PD16Stage",
    "create_cooling_scenario",
    "create_fault_scenario",
    "create_fuel_pump_scenario",
    "create_lights_scenario",
    "create_startup_scenario",
]
