"""haltech-mock: Simulate Haltech ECU CAN bus data for testing."""

from __future__ import annotations

from haltech_mock.models.engine_state import EngineState
from haltech_mock.physics import PhysicsEngine, create_physics_simulator
from haltech_mock.protocol import Decoder, Encoder, load_protocol
from haltech_mock.scenario import (
    ScenarioRunner,
    create_acceleration_scenario,
    create_battery_warning_scenario,
    create_idle_scenario,
    create_low_oil_pressure_scenario,
    create_overheating_scenario,
    create_redline_scenario,
    create_track_lap_scenario,
    create_track_session_scenario,
    create_warmup_scenario,
)
from haltech_mock.simulator import FrameScheduler, HaltechSimulator

__version__ = "0.1.1"

__all__: list[str] = [
    "Decoder",
    "Encoder",
    "EngineState",
    "FrameScheduler",
    "HaltechSimulator",
    "PhysicsEngine",
    "ScenarioRunner",
    "__version__",
    "create_acceleration_scenario",
    "create_battery_warning_scenario",
    "create_idle_scenario",
    "create_low_oil_pressure_scenario",
    "create_overheating_scenario",
    "create_physics_simulator",
    "create_redline_scenario",
    "create_track_lap_scenario",
    "create_track_session_scenario",
    "create_warmup_scenario",
    "load_protocol",
]
