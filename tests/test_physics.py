"""Tests for the physics-based engine model."""

from __future__ import annotations

from typing import TYPE_CHECKING

from haltech_mock.interfaces.stdout import NullInterface
from haltech_mock.physics import (
    EngineConfig,
    PhysicsEngine,
    TransmissionConfig,
    VehicleConfig,
    create_physics_simulator,
)
from haltech_mock.simulator import HaltechSimulator

if TYPE_CHECKING:
    from haltech_mock.models.protocol import ProtocolDefinition


class TestEngineConfig:
    """Tests for EngineConfig dataclass."""

    def test_default_values(self) -> None:
        """Verify default configuration values."""
        config = EngineConfig()
        assert config.idle_rpm == 850.0
        assert config.redline_rpm == 7000.0
        assert config.rev_limit_rpm == 7500.0
        assert config.peak_torque_rpm == 4500.0

    def test_custom_values(self) -> None:
        """Verify custom configuration values."""
        config = EngineConfig(idle_rpm=1000, redline_rpm=9000)
        assert config.idle_rpm == 1000
        assert config.redline_rpm == 9000


class TestTransmissionConfig:
    """Tests for TransmissionConfig dataclass."""

    def test_default_gear_ratios(self) -> None:
        """Verify default gear ratios."""
        config = TransmissionConfig()
        assert len(config.gear_ratios) == 7  # Neutral + 6 gears
        assert config.gear_ratios[0] == 0.0  # Neutral

    def test_custom_gear_ratios(self) -> None:
        """Verify custom gear ratios."""
        ratios = [0.0, 3.0, 2.0, 1.5, 1.0]
        config = TransmissionConfig(gear_ratios=ratios)
        assert config.gear_ratios == ratios


class TestVehicleConfig:
    """Tests for VehicleConfig dataclass."""

    def test_default_values(self) -> None:
        """Verify default vehicle values."""
        config = VehicleConfig()
        assert config.mass_kg == 1400.0
        assert config.drag_coefficient == 0.35


class TestPhysicsEngine:
    """Tests for PhysicsEngine class."""

    def test_initial_state(self, protocol: ProtocolDefinition) -> None:
        """Verify physics engine initial state."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = PhysicsEngine(sim)

        assert physics.throttle == 0.0
        assert physics.gear == 0
        assert physics.rpm == 850.0  # Idle
        assert physics.speed_kmh == 0.0

    def test_set_throttle(self, protocol: ProtocolDefinition) -> None:
        """Verify throttle setting."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = PhysicsEngine(sim)

        physics.set_throttle(0.5)
        assert physics.throttle == 0.5

        # Test clamping
        physics.set_throttle(1.5)
        assert physics.throttle == 1.0

        physics.set_throttle(-0.5)
        assert physics.throttle == 0.0

    def test_set_gear(self, protocol: ProtocolDefinition) -> None:
        """Verify gear setting."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = PhysicsEngine(sim)

        physics.set_gear(3)
        assert physics.gear == 3

        # Test clamping
        physics.set_gear(-1)
        assert physics.gear == 0

        physics.set_gear(100)
        assert physics.gear == 6  # Max gear

    def test_rpm_increases_with_throttle(self, protocol: ProtocolDefinition) -> None:
        """Verify RPM increases when throttle is applied."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = PhysicsEngine(sim)

        initial_rpm = physics.rpm
        physics.set_throttle(0.8)

        # Simulate for 1 second
        for _ in range(50):
            physics.update(0.02)

        assert physics.rpm > initial_rpm

    def test_rpm_returns_to_idle(self, protocol: ProtocolDefinition) -> None:
        """Verify RPM returns to idle when throttle is released."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = PhysicsEngine(sim)

        # Rev up
        physics.set_throttle(1.0)
        for _ in range(25):
            physics.update(0.02)

        # Release throttle
        physics.set_throttle(0.0)
        for _ in range(100):
            physics.update(0.02)

        # Should be close to idle
        assert abs(physics.rpm - 850.0) < 200.0

    def test_temperatures_warm_up(self, protocol: ProtocolDefinition) -> None:
        """Verify temperatures increase over time."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = PhysicsEngine(sim)

        initial_coolant = physics.coolant_temp_k
        initial_oil = physics.oil_temp_k

        # Run with some load
        physics.set_throttle(0.5)
        for _ in range(500):  # 10 seconds
            physics.update(0.02)

        assert physics.coolant_temp_k > initial_coolant
        assert physics.oil_temp_k > initial_oil

    def test_speed_increases_in_gear(self, protocol: ProtocolDefinition) -> None:
        """Verify vehicle speed increases when in gear with throttle."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = PhysicsEngine(sim)

        physics.set_gear(1)
        physics.set_throttle(0.6)

        for _ in range(100):  # 2 seconds
            physics.update(0.02)

        assert physics.speed_kmh > 0.0

    def test_speed_stays_zero_in_neutral(self, protocol: ProtocolDefinition) -> None:
        """Verify vehicle doesn't accelerate in neutral."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = PhysicsEngine(sim)

        physics.set_gear(0)  # Neutral
        physics.set_throttle(1.0)

        for _ in range(50):
            physics.update(0.02)

        assert physics.speed_kmh == 0.0

    def test_engine_stop_and_start(self, protocol: ProtocolDefinition) -> None:
        """Verify engine stop and start."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = PhysicsEngine(sim)

        physics.stop_engine()
        assert physics.rpm == 0.0

        physics.start_engine()
        assert physics.rpm == 850.0  # Idle

    def test_sync_to_simulator(self, protocol: ProtocolDefinition) -> None:
        """Verify physics state syncs to simulator."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = PhysicsEngine(sim)

        physics.set_throttle(0.5)
        physics.set_gear(2)
        physics.update(0.02)

        # Check simulator state was updated
        assert sim.state.throttle_position == 50.0
        assert sim.state.gear == 2

    def test_clutch_disengaged(self, protocol: ProtocolDefinition) -> None:
        """Verify clutch behavior."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = PhysicsEngine(sim)

        physics.set_gear(1)
        physics.set_clutch(False)  # Clutch out
        physics.set_throttle(0.5)

        for _ in range(50):
            physics.update(0.02)

        # Should not accelerate with clutch out
        assert physics.speed_kmh == 0.0


class TestPhysicsPresets:
    """Tests for physics simulator presets."""

    def test_street_preset(self, protocol: ProtocolDefinition) -> None:
        """Verify street preset configuration."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = create_physics_simulator(sim, performance="street")

        assert physics._engine.idle_rpm == 850.0
        assert physics._engine.redline_rpm == 7000.0

    def test_sport_preset(self, protocol: ProtocolDefinition) -> None:
        """Verify sport preset configuration."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = create_physics_simulator(sim, performance="sport")

        assert physics._engine.idle_rpm == 950
        assert physics._engine.redline_rpm == 8000

    def test_race_preset(self, protocol: ProtocolDefinition) -> None:
        """Verify race preset configuration."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        physics = create_physics_simulator(sim, performance="race")

        assert physics._engine.idle_rpm == 1200
        assert physics._engine.redline_rpm == 9000
