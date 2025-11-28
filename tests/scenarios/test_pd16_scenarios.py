"""Tests for PD16 scenario definitions and runner."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock

import pytest

from haltech_mock.models.pd16.enums import MuxType, PinState
from haltech_mock.scenarios.pd16 import (
    OutputTarget,
    PD16Scenario,
    PD16ScenarioRunner,
    PD16Stage,
    create_cooling_scenario,
    create_fault_scenario,
    create_fuel_pump_scenario,
    create_lights_scenario,
    create_startup_scenario,
)


class TestOutputTarget:
    """Tests for OutputTarget model."""

    def test_basic_output_target(self) -> None:
        """Test creating a basic output target."""
        target = OutputTarget(
            output_type=MuxType.OUTPUT_8A,
            index=0,
            duty_cycle=50.0,
        )
        assert target.output_type == MuxType.OUTPUT_8A
        assert target.index == 0
        assert target.duty_cycle == 50.0
        assert target.from_duty is None
        assert target.pin_state is None

    def test_output_target_with_transition(self) -> None:
        """Test output target with transition (from_duty)."""
        target = OutputTarget(
            output_type=MuxType.OUTPUT_25A,
            index=1,
            duty_cycle=100.0,
            from_duty=0.0,
        )
        assert target.from_duty == 0.0
        assert target.duty_cycle == 100.0

    def test_output_target_with_fault(self) -> None:
        """Test output target with fault injection."""
        target = OutputTarget(
            output_type=MuxType.OUTPUT_8A,
            index=5,
            duty_cycle=0.0,
            pin_state=PinState.SHORT_CIRCUIT,
        )
        assert target.pin_state == PinState.SHORT_CIRCUIT

    def test_output_target_frozen(self) -> None:
        """Test that OutputTarget is immutable."""
        from pydantic import ValidationError

        target = OutputTarget(
            output_type=MuxType.OUTPUT_8A,
            index=0,
            duty_cycle=50.0,
        )
        with pytest.raises(ValidationError):
            target.duty_cycle = 75.0


class TestPD16Stage:
    """Tests for PD16Stage model."""

    def test_basic_stage(self) -> None:
        """Test creating a basic stage."""
        stage = PD16Stage(
            name="Test Stage",
            duration=5.0,
            outputs=[],
        )
        assert stage.name == "Test Stage"
        assert stage.duration == 5.0
        assert stage.outputs == []

    def test_stage_with_outputs(self) -> None:
        """Test stage with multiple outputs."""
        stage = PD16Stage(
            name="Multiple Outputs",
            duration=3.0,
            outputs=[
                OutputTarget(output_type=MuxType.OUTPUT_8A, index=0, duty_cycle=100.0),
                OutputTarget(output_type=MuxType.OUTPUT_8A, index=1, duty_cycle=50.0),
            ],
        )
        assert len(stage.outputs) == 2

    def test_stage_duration_must_be_positive(self) -> None:
        """Test that stage duration must be positive."""
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PD16Stage(name="Invalid", duration=0.0, outputs=[])


class TestPD16Scenario:
    """Tests for PD16Scenario model."""

    def test_basic_scenario(self) -> None:
        """Test creating a basic scenario."""
        scenario = PD16Scenario(
            name="Test Scenario",
            description="A test scenario",
            stages=[
                PD16Stage(name="Stage 1", duration=1.0, outputs=[]),
            ],
            loop=False,
        )
        assert scenario.name == "Test Scenario"
        assert scenario.description == "A test scenario"
        assert len(scenario.stages) == 1
        assert scenario.loop is False

    def test_scenario_with_loop(self) -> None:
        """Test scenario with loop enabled."""
        scenario = PD16Scenario(
            name="Looping",
            stages=[PD16Stage(name="Stage", duration=1.0, outputs=[])],
            loop=True,
        )
        assert scenario.loop is True


class TestPD16ScenarioRunner:
    """Tests for PD16ScenarioRunner."""

    @pytest.fixture
    def mock_simulator(self) -> MagicMock:
        """Create a mock PD16 simulator."""
        sim = MagicMock()
        sim.set_output_25a = MagicMock()
        sim.set_output_8a = MagicMock()
        sim.set_output_hbo = MagicMock()
        sim.inject_fault = MagicMock()
        return sim

    def test_runner_initial_state(self, mock_simulator: MagicMock) -> None:
        """Test runner initial state."""
        runner = PD16ScenarioRunner(mock_simulator)
        assert runner.is_running is False
        assert runner.current_scenario is None
        assert runner.current_stage_index == 0

    @pytest.mark.asyncio
    async def test_run_simple_scenario(self, mock_simulator: MagicMock) -> None:
        """Test running a simple scenario."""
        runner = PD16ScenarioRunner(mock_simulator, tick_rate_hz=100.0)

        scenario = PD16Scenario(
            name="Simple",
            stages=[
                PD16Stage(
                    name="On",
                    duration=0.05,  # 50ms
                    outputs=[
                        OutputTarget(
                            output_type=MuxType.OUTPUT_8A,
                            index=0,
                            duty_cycle=100.0,
                        ),
                    ],
                ),
            ],
        )

        await runner.run(scenario)

        assert runner.is_running is False
        mock_simulator.set_output_8a.assert_called()

    @pytest.mark.asyncio
    async def test_run_scenario_with_transition(self, mock_simulator: MagicMock) -> None:
        """Test running scenario with duty cycle transition."""
        runner = PD16ScenarioRunner(mock_simulator, tick_rate_hz=100.0)

        scenario = PD16Scenario(
            name="Transition",
            stages=[
                PD16Stage(
                    name="Ramp Up",
                    duration=0.05,
                    outputs=[
                        OutputTarget(
                            output_type=MuxType.OUTPUT_25A,
                            index=0,
                            duty_cycle=100.0,
                            from_duty=0.0,
                        ),
                    ],
                ),
            ],
        )

        await runner.run(scenario)

        # Should have been called multiple times during transition
        assert mock_simulator.set_output_25a.call_count > 1

    @pytest.mark.asyncio
    async def test_stop_scenario(self, mock_simulator: MagicMock) -> None:
        """Test stopping a running scenario."""
        runner = PD16ScenarioRunner(mock_simulator, tick_rate_hz=100.0)

        scenario = PD16Scenario(
            name="Long Running",
            stages=[
                PD16Stage(name="Long", duration=10.0, outputs=[]),
            ],
            loop=True,
        )

        async def stop_after_delay() -> None:
            await asyncio.sleep(0.05)
            runner.stop()

        # Run scenario and stop it concurrently
        await asyncio.gather(runner.run(scenario), stop_after_delay())

        assert runner.is_running is False

    @pytest.mark.asyncio
    async def test_fault_injection(self, mock_simulator: MagicMock) -> None:
        """Test fault injection during scenario."""
        runner = PD16ScenarioRunner(mock_simulator, tick_rate_hz=100.0)

        scenario = PD16Scenario(
            name="Fault",
            stages=[
                PD16Stage(
                    name="Fault Stage",
                    duration=0.05,
                    outputs=[
                        OutputTarget(
                            output_type=MuxType.OUTPUT_8A,
                            index=5,
                            duty_cycle=50.0,
                            pin_state=PinState.OVER_CURRENT,
                        ),
                    ],
                ),
            ],
        )

        await runner.run(scenario)

        mock_simulator.inject_fault.assert_called_with(
            MuxType.OUTPUT_8A,
            5,
            PinState.OVER_CURRENT,
        )


class TestScenarioFactories:
    """Tests for built-in scenario factory functions."""

    def test_create_lights_scenario(self) -> None:
        """Test lights scenario creation."""
        scenario = create_lights_scenario()
        assert scenario.name == "Lights Demo"
        assert len(scenario.stages) > 0
        assert scenario.loop is False

        # Check that it uses 8A outputs
        for stage in scenario.stages:
            for output in stage.outputs:
                assert output.output_type == MuxType.OUTPUT_8A

    def test_create_lights_scenario_custom_durations(self) -> None:
        """Test lights scenario with custom durations."""
        scenario = create_lights_scenario(
            parking_duration=10.0,
            low_beam_duration=15.0,
        )
        # Verify the scenario was created (detailed timing checked in other tests)
        assert scenario is not None

    def test_create_cooling_scenario(self) -> None:
        """Test cooling scenario creation."""
        scenario = create_cooling_scenario()
        assert scenario.name == "Cooling Fan"
        assert len(scenario.stages) > 0

        # Check that it uses 25A output (for fan motor)
        found_25a = False
        for stage in scenario.stages:
            for output in stage.outputs:
                if output.output_type == MuxType.OUTPUT_25A:
                    found_25a = True
        assert found_25a

    def test_create_fuel_pump_scenario(self) -> None:
        """Test fuel pump scenario creation."""
        scenario = create_fuel_pump_scenario()
        assert scenario.name == "Fuel Pump"

        # Should have prime, pause, run, shutdown stages
        assert len(scenario.stages) == 4

    def test_create_fault_scenario(self) -> None:
        """Test fault scenario creation."""
        scenario = create_fault_scenario()
        assert scenario.name == "Fault Demo"

        # Should include various fault states
        fault_states_found: set[PinState] = set()
        for stage in scenario.stages:
            for output in stage.outputs:
                if output.pin_state is not None:
                    fault_states_found.add(output.pin_state)

        # Should have at least operational and some faults
        assert PinState.OPERATIONAL in fault_states_found
        assert len(fault_states_found) >= 3

    def test_create_startup_scenario(self) -> None:
        """Test startup scenario creation."""
        scenario = create_startup_scenario()
        assert scenario.name == "Startup"

        # Should include boot and test stages
        stage_names = [s.name for s in scenario.stages]
        assert "Boot" in stage_names
        assert "Ready" in stage_names

    def test_all_scenarios_have_valid_structure(self) -> None:
        """Test that all scenarios have valid structure."""
        scenarios = [
            create_lights_scenario(),
            create_cooling_scenario(),
            create_fuel_pump_scenario(),
            create_fault_scenario(),
            create_startup_scenario(),
        ]

        for scenario in scenarios:
            assert scenario.name
            assert len(scenario.stages) > 0
            for stage in scenario.stages:
                assert stage.name
                assert stage.duration > 0
                for output in stage.outputs:
                    assert output.index >= 0
                    assert 0 <= output.duty_cycle <= 100
