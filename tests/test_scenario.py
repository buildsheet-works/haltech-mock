"""Tests for the scenario runner."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from haltech_mock.interfaces.stdout import NullInterface
from haltech_mock.models.scenario import ChannelValue, Scenario, Stage, Transition
from haltech_mock.scenario import (
    InterpolationCurves,
    ScenarioRunner,
    VariationGenerator,
    create_acceleration_scenario,
    create_idle_scenario,
)
from haltech_mock.simulator import HaltechSimulator

if TYPE_CHECKING:
    from haltech_mock.models.protocol import ProtocolDefinition


class TestInterpolationCurves:
    """Tests for InterpolationCurves class."""

    def test_linear_interpolation(self) -> None:
        """Verify linear interpolation."""
        assert InterpolationCurves.linear(0.0, 0, 100) == 0.0
        assert InterpolationCurves.linear(0.5, 0, 100) == 50.0
        assert InterpolationCurves.linear(1.0, 0, 100) == 100.0

    def test_linear_with_negative_range(self) -> None:
        """Verify linear works with negative values."""
        assert InterpolationCurves.linear(0.5, -100, 100) == 0.0

    def test_exponential_interpolation(self) -> None:
        """Verify exponential interpolation (slow start)."""
        assert InterpolationCurves.exponential(0.0, 0, 100) == 0.0
        assert InterpolationCurves.exponential(0.5, 0, 100) == 25.0
        assert InterpolationCurves.exponential(1.0, 0, 100) == 100.0

    def test_ease_in_interpolation(self) -> None:
        """Verify ease-in interpolation (cubic)."""
        assert InterpolationCurves.ease_in(0.0, 0, 100) == 0.0
        assert InterpolationCurves.ease_in(0.5, 0, 100) == 12.5
        assert InterpolationCurves.ease_in(1.0, 0, 100) == 100.0

    def test_ease_out_interpolation(self) -> None:
        """Verify ease-out interpolation."""
        assert InterpolationCurves.ease_out(0.0, 0, 100) == 0.0
        assert InterpolationCurves.ease_out(1.0, 0, 100) == 100.0
        # Should be faster than linear at midpoint
        assert InterpolationCurves.ease_out(0.5, 0, 100) > 50.0

    def test_ease_in_out_interpolation(self) -> None:
        """Verify ease-in-out interpolation."""
        assert InterpolationCurves.ease_in_out(0.0, 0, 100) == 0.0
        assert InterpolationCurves.ease_in_out(0.5, 0, 100) == 50.0
        assert InterpolationCurves.ease_in_out(1.0, 0, 100) == 100.0

    def test_get_value_by_name(self) -> None:
        """Verify get_value dispatches to correct curve."""
        assert InterpolationCurves.get_value("linear", 0.5, 0, 100) == 50.0
        assert InterpolationCurves.get_value("exponential", 0.5, 0, 100) == 25.0
        # Unknown curve defaults to linear
        assert InterpolationCurves.get_value("unknown", 0.5, 0, 100) == 50.0


class TestVariationGenerator:
    """Tests for VariationGenerator class."""

    def test_no_variation(self) -> None:
        """Verify 'none' variation returns base value."""
        gen = VariationGenerator(seed=42)
        result = gen.apply_variation(100.0, 90.0, 110.0, "none", 0.0, 1.0)
        assert result == 100.0

    def test_sine_variation(self) -> None:
        """Verify sine variation oscillates correctly."""
        gen = VariationGenerator()
        # At t=0, sin(0)=0, so value should be at center
        result_0 = gen.apply_variation(100.0, 90.0, 110.0, "sine", 0.0, 1.0)
        assert abs(result_0 - 100.0) < 0.01
        # At t=0.25 (quarter period), sin(π/2)=1, so value should be at max
        result_quarter = gen.apply_variation(100.0, 90.0, 110.0, "sine", 0.25, 1.0)
        assert abs(result_quarter - 110.0) < 0.01

    def test_noise_variation_bounded(self) -> None:
        """Verify noise variation stays within bounds most of the time."""
        gen = VariationGenerator(seed=42)
        values = [
            gen.apply_variation(100.0, 90.0, 110.0, "noise", float(i), 1.0) for i in range(100)
        ]
        # Most values should be within bounds (allowing for some outliers)
        within_bounds = sum(1 for v in values if 85 <= v <= 115)
        assert within_bounds >= 95

    def test_random_walk_deterministic_with_seed(self) -> None:
        """Verify random walk is reproducible with seed."""
        gen1 = VariationGenerator(seed=42)
        gen2 = VariationGenerator(seed=42)
        values1 = [
            gen1.apply_variation(100.0, 90.0, 110.0, "random_walk", float(i), 1.0, "test")
            for i in range(10)
        ]
        values2 = [
            gen2.apply_variation(100.0, 90.0, 110.0, "random_walk", float(i), 1.0, "test")
            for i in range(10)
        ]
        assert values1 == values2

    def test_reset_clears_walk_state(self) -> None:
        """Verify reset clears random walk state."""
        gen = VariationGenerator(seed=42)
        # Do some random walks
        for i in range(5):
            gen.apply_variation(100.0, 90.0, 110.0, "random_walk", float(i), 1.0, "test")
        gen.reset()
        # After reset, should start fresh
        value = gen.apply_variation(100.0, 90.0, 110.0, "random_walk", 0.0, 1.0, "test")
        # First value should be close to base (small random step)
        assert 80 <= value <= 120


class TestScenarioRunner:
    """Tests for ScenarioRunner class."""

    def test_runner_properties(self, protocol: ProtocolDefinition) -> None:
        """Verify runner initial properties."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        runner = ScenarioRunner(sim)

        assert not runner.is_running
        assert runner.current_scenario is None
        assert runner.current_stage_index == 0

    @pytest.mark.asyncio
    async def test_run_simple_scenario(self, protocol: ProtocolDefinition) -> None:
        """Verify running a simple scenario."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        runner = ScenarioRunner(sim, tick_rate_hz=100.0)

        scenario = Scenario(
            name="Test",
            stages=[
                Stage(
                    name="Stage 1",
                    duration=0.1,
                    channels={"RPM": ChannelValue(value=3000.0)},
                ),
            ],
        )

        await runner.run(scenario)

        # After scenario completes, check state
        assert not runner.is_running
        assert sim.get_channel("RPM") == 3000.0

    @pytest.mark.asyncio
    async def test_run_with_transition(self, protocol: ProtocolDefinition) -> None:
        """Verify running a scenario with transitions."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        runner = ScenarioRunner(sim, tick_rate_hz=100.0)

        scenario = Scenario(
            name="Test",
            stages=[
                Stage(
                    name="Accelerate",
                    duration=0.1,
                    transitions={
                        "RPM": Transition.model_validate(
                            {"from": 1000.0, "to": 5000.0, "curve": "linear"}
                        ),
                    },
                ),
            ],
        )

        await runner.run(scenario)

        # After scenario completes, RPM should be at or near end value
        assert sim.get_channel("RPM") >= 4500.0

    @pytest.mark.asyncio
    async def test_stop_scenario(self, protocol: ProtocolDefinition) -> None:
        """Verify stopping a running scenario."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)
        runner = ScenarioRunner(sim, tick_rate_hz=100.0)

        scenario = Scenario(
            name="Test",
            loop=True,  # Loop forever until stopped
            stages=[
                Stage(
                    name="Loop",
                    duration=0.1,
                    channels={"RPM": ChannelValue(value=2000.0)},
                ),
            ],
        )

        # Start scenario in background
        task = asyncio.create_task(runner.run(scenario))

        # Wait briefly then stop
        await asyncio.sleep(0.05)
        runner.stop()

        # Wait for task to complete
        await task

        assert not runner.is_running


class TestScenarioFactories:
    """Tests for scenario factory functions."""

    def test_create_idle_scenario(self) -> None:
        """Verify idle scenario creation."""
        scenario = create_idle_scenario(30.0)

        assert scenario.name == "Idle"
        assert len(scenario.stages) == 1
        assert scenario.stages[0].duration == 30.0
        assert "RPM" in scenario.stages[0].channels

    def test_create_acceleration_scenario(self) -> None:
        """Verify acceleration scenario creation."""
        scenario = create_acceleration_scenario(2000.0, 7000.0, 5.0)

        assert scenario.name == "Acceleration"
        assert len(scenario.stages) == 1
        assert scenario.stages[0].duration == 5.0
        assert "RPM" in scenario.stages[0].transitions
