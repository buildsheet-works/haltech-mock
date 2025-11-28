"""Scenario runner for orchestrating simulation sequences.

This module provides functionality to run predefined scenarios that
simulate various driving conditions like startup, acceleration, cruising,
and track sessions.

Example:
    Running a scenario with the simulator::

        from haltech_mock import HaltechSimulator
        from haltech_mock.scenario import ScenarioRunner
        from haltech_mock.interfaces import StdoutInterface

        interface = StdoutInterface()
        sim = HaltechSimulator(interface=interface)
        runner = ScenarioRunner(sim)

        scenario = Scenario.from_json_file("scenarios/startup.json")
        await runner.run(scenario)
"""

from __future__ import annotations

import asyncio
import math
import random
import time
from typing import TYPE_CHECKING

from haltech_mock.models.scenario import (
    ChannelValue,
    GearSequence,
    Scenario,
    Stage,
    Transition,
)

if TYPE_CHECKING:
    from haltech_mock.simulator import HaltechSimulator


class InterpolationCurves:
    """Collection of interpolation curve functions.

    Provides various easing functions for smooth value transitions
    between scenario stages.

    Example:
        >>> curves = InterpolationCurves()
        >>> curves.get_value("ease_in", 0.5, 0, 100)  # 50% through ease-in
        25.0
    """

    @staticmethod
    def linear(t: float, start: float, end: float) -> float:
        """Linear interpolation.

        Args:
            t: Progress from 0 to 1.
            start: Starting value.
            end: Ending value.

        Returns:
            Linearly interpolated value.
        """
        return start + (end - start) * t

    @staticmethod
    def exponential(t: float, start: float, end: float) -> float:
        """Exponential interpolation (slow start, fast end).

        Args:
            t: Progress from 0 to 1.
            start: Starting value.
            end: Ending value.

        Returns:
            Exponentially interpolated value.
        """
        return start + (end - start) * (t * t)

    @staticmethod
    def ease_in(t: float, start: float, end: float) -> float:
        """Ease-in interpolation (slow start).

        Args:
            t: Progress from 0 to 1.
            start: Starting value.
            end: Ending value.

        Returns:
            Ease-in interpolated value.
        """
        return start + (end - start) * (t * t * t)

    @staticmethod
    def ease_out(t: float, start: float, end: float) -> float:
        """Ease-out interpolation (slow end).

        Args:
            t: Progress from 0 to 1.
            start: Starting value.
            end: Ending value.

        Returns:
            Ease-out interpolated value.
        """
        t_inv = 1 - t
        return start + (end - start) * (1 - t_inv * t_inv * t_inv)

    @staticmethod
    def ease_in_out(t: float, start: float, end: float) -> float:
        """Ease-in-out interpolation (smooth start and end).

        Args:
            t: Progress from 0 to 1.
            start: Starting value.
            end: Ending value.

        Returns:
            Ease-in-out interpolated value.
        """
        if t < 0.5:
            return start + (end - start) * (4 * t * t * t)
        t_adj = -2 * t + 2
        return start + (end - start) * (1 - (t_adj * t_adj * t_adj) / 2)

    @classmethod
    def get_value(
        cls,
        curve: str,
        t: float,
        start: float,
        end: float,
    ) -> float:
        """Get interpolated value for a named curve.

        Args:
            curve: Curve name ("linear", "exponential", "ease_in", etc.).
            t: Progress from 0 to 1.
            start: Starting value.
            end: Ending value.

        Returns:
            Interpolated value according to the curve.
        """
        curves = {
            "linear": cls.linear,
            "exponential": cls.exponential,
            "ease_in": cls.ease_in,
            "ease_out": cls.ease_out,
            "ease_in_out": cls.ease_in_out,
        }
        func = curves.get(curve, cls.linear)
        return func(t, start, end)


class VariationGenerator:
    """Generates value variations for realistic simulation.

    Supports sine wave, noise, and random walk variations to add
    realism to static channel values.

    Attributes:
        seed: Random seed for reproducibility.

    Example:
        >>> gen = VariationGenerator(seed=42)
        >>> gen.apply_variation(100, 90, 110, "sine", 0.5, 2.0)  # Sine at t=0.5
        110.0
    """

    def __init__(self, seed: int | None = None) -> None:
        """Initialize the variation generator.

        Args:
            seed: Optional random seed for reproducibility.
        """
        self._rng = random.Random(seed)
        self._walk_values: dict[str, float] = {}

    def reset(self) -> None:
        """Reset the generator state."""
        self._walk_values.clear()

    def apply_variation(
        self,
        base_value: float,
        min_value: float,
        max_value: float,
        variation_type: str,
        current_time: float,
        period: float,
        channel_name: str = "",
    ) -> float:
        """Apply variation to a base value.

        Args:
            base_value: The base value to vary.
            min_value: Minimum allowed value.
            max_value: Maximum allowed value.
            variation_type: Type of variation ("none", "sine", "noise", "random_walk").
            current_time: Current time in seconds.
            period: Period for sine variation.
            channel_name: Channel name for random walk state tracking.

        Returns:
            The varied value, clamped to the specified range.
        """
        if variation_type == "none":
            return base_value

        if variation_type == "sine":
            amplitude = (max_value - min_value) / 2
            center = (max_value + min_value) / 2
            phase = (current_time / period) * 2 * math.pi
            return center + amplitude * math.sin(phase)

        if variation_type == "noise":
            # Add random noise within range
            noise = self._rng.gauss(0, (max_value - min_value) / 6)
            return max(min_value, min(max_value, base_value + noise))

        if variation_type == "random_walk":
            # Random walk with bounds
            key = channel_name or str(id(self))
            current = self._walk_values.get(key, base_value)
            step = self._rng.gauss(0, (max_value - min_value) / 20)
            new_value = max(min_value, min(max_value, current + step))
            self._walk_values[key] = new_value
            return new_value

        return base_value


class ScenarioRunner:
    """Runs scenario sequences through the simulator.

    Manages the execution of multi-stage scenarios, applying channel
    values, transitions, and variations as specified.

    Attributes:
        simulator: The HaltechSimulator instance to control.
        is_running: Whether a scenario is currently running.

    Example:
        >>> runner = ScenarioRunner(simulator)
        >>> await runner.run(scenario)
        >>> runner.stop()  # Can be called from another coroutine
    """

    def __init__(
        self,
        simulator: HaltechSimulator,
        *,
        tick_rate_hz: float = 50.0,
        seed: int | None = None,
    ) -> None:
        """Initialize the scenario runner.

        Args:
            simulator: The HaltechSimulator instance to control.
            tick_rate_hz: How often to update values per second.
            seed: Optional random seed for reproducible variations.
        """
        self._simulator = simulator
        self._tick_rate_hz = tick_rate_hz
        self._tick_interval = 1.0 / tick_rate_hz
        self._variation_gen = VariationGenerator(seed=seed)
        self._is_running = False
        self._should_stop = False
        self._current_scenario: Scenario | None = None
        self._current_stage_index = 0
        self._stage_start_time = 0.0

    @property
    def is_running(self) -> bool:
        """Check if a scenario is currently running."""
        return self._is_running

    @property
    def current_scenario(self) -> Scenario | None:
        """Get the currently running scenario."""
        return self._current_scenario

    @property
    def current_stage_index(self) -> int:
        """Get the current stage index."""
        return self._current_stage_index

    def stop(self) -> None:
        """Signal the runner to stop.

        Safe to call even if not running. The scenario will complete
        the current tick before stopping.
        """
        self._should_stop = True

    async def run(self, scenario: Scenario) -> None:
        """Run a complete scenario.

        Executes all stages in sequence, applying channel values and
        transitions. If the scenario is set to loop, it will repeat
        until stop() is called.

        Args:
            scenario: The scenario to run.

        Example:
            >>> await runner.run(scenario)
        """
        self._current_scenario = scenario
        self._is_running = True
        self._should_stop = False
        self._variation_gen.reset()

        try:
            while not self._should_stop:
                for stage_idx, stage in enumerate(scenario.stages):
                    if self._should_stop:
                        break
                    self._current_stage_index = stage_idx
                    await self._run_stage(stage)

                if not scenario.loop:
                    break
        finally:
            self._is_running = False
            self._current_scenario = None

    async def _run_stage(self, stage: Stage) -> None:
        """Run a single stage.

        Args:
            stage: The stage to execute.
        """
        self._stage_start_time = time.monotonic()
        stage_end_time = self._stage_start_time + stage.duration
        gear_state = self._init_gear_state(stage)

        while not self._should_stop:
            current_time = time.monotonic()
            if current_time >= stage_end_time:
                break

            elapsed = current_time - self._stage_start_time
            progress = elapsed / stage.duration

            # Apply static channel values with variations
            self._apply_channel_values(stage, elapsed)

            # Apply transitions
            self._apply_transitions(stage, progress)

            # Handle gear sequences
            self._apply_gear_sequence(stage, elapsed, gear_state)

            await asyncio.sleep(self._tick_interval)

    def _init_gear_state(self, stage: Stage) -> dict[str, int]:
        """Initialize gear sequence state for a stage.

        Args:
            stage: The stage to initialize gear state for.

        Returns:
            Dictionary mapping channel names to current gear index.
        """
        return {name: 0 for name in stage.transitions if self._is_gear_sequence(stage, name)}

    def _is_gear_sequence(self, stage: Stage, channel_name: str) -> bool:
        """Check if a transition is a gear sequence.

        Args:
            stage: The stage containing the transition.
            channel_name: Name of the channel to check.

        Returns:
            True if the transition is a GearSequence.
        """
        transition = stage.transitions.get(channel_name)
        return isinstance(transition, GearSequence)

    def _apply_channel_values(self, stage: Stage, elapsed: float) -> None:
        """Apply static channel values with variations.

        Args:
            stage: The current stage.
            elapsed: Time elapsed in this stage.
        """
        for channel_name, channel_value in stage.channels.items():
            value = self._get_channel_value(channel_value, elapsed, channel_name)
            self._simulator.set_channel(
                channel_name,
                value,
                units=channel_value.units,
            )

    def _get_channel_value(
        self,
        channel_value: ChannelValue,
        elapsed: float,
        channel_name: str,
    ) -> float:
        """Calculate the current value for a channel.

        Args:
            channel_value: The channel value specification.
            elapsed: Time elapsed in the current stage.
            channel_name: Name of the channel.

        Returns:
            The calculated value.
        """
        if channel_value.value is not None:
            base = channel_value.value
            # Apply variation if specified
            if channel_value.variation != "none" and channel_value.range is not None:
                return self._variation_gen.apply_variation(
                    base,
                    channel_value.range[0],
                    channel_value.range[1],
                    channel_value.variation,
                    elapsed,
                    channel_value.period,
                    channel_name,
                )
            return base

        if channel_value.range is not None:
            min_val, max_val = channel_value.range
            base = (min_val + max_val) / 2
            return self._variation_gen.apply_variation(
                base,
                min_val,
                max_val,
                channel_value.variation,
                elapsed,
                channel_value.period,
                channel_name,
            )

        return 0.0

    def _apply_transitions(self, stage: Stage, progress: float) -> None:
        """Apply value transitions.

        Args:
            stage: The current stage.
            progress: Progress through the stage (0 to 1).
        """
        for channel_name, transition in stage.transitions.items():
            if isinstance(transition, Transition):
                value = InterpolationCurves.get_value(
                    transition.curve,
                    progress,
                    transition.from_value,
                    transition.to_value,
                )
                self._simulator.set_channel(channel_name, value)

    def _apply_gear_sequence(
        self,
        stage: Stage,
        elapsed: float,
        gear_state: dict[str, int],
    ) -> None:
        """Apply gear sequence transitions.

        Args:
            stage: The current stage.
            elapsed: Time elapsed in this stage.
            gear_state: Mutable dictionary tracking gear indices.
        """
        for channel_name, transition in stage.transitions.items():
            if isinstance(transition, GearSequence):
                gear_idx = int(elapsed / transition.interval) % len(transition.sequence)
                if gear_idx != gear_state[channel_name]:
                    gear_state[channel_name] = gear_idx
                gear = transition.sequence[gear_idx]
                self._simulator.set_channel(channel_name, gear)


def create_idle_scenario(duration: float = 30.0) -> Scenario:
    """Create a simple idle scenario.

    Creates a scenario with engine at idle with realistic variations
    in RPM and temperatures.

    Args:
        duration: How long to run the idle in seconds.

    Returns:
        A Scenario instance for idle simulation.

    Example:
        >>> scenario = create_idle_scenario(60.0)
        >>> await runner.run(scenario)
    """
    return Scenario(
        name="Idle",
        description="Engine idling with realistic variations",
        stages=[
            Stage(
                name="Idle",
                duration=duration,
                channels={
                    "RPM": ChannelValue(
                        range=(800.0, 900.0),
                        variation="sine",
                        period=2.0,
                    ),
                    "Coolant Temperature": ChannelValue(
                        range=(356.0, 360.0),  # ~83-87°C in Kelvin
                        variation="random_walk",
                    ),
                    "Oil Pressure": ChannelValue(
                        range=(200.0, 250.0),
                        variation="noise",
                    ),
                    "Throttle Position": ChannelValue(value=0.0),
                    "Battery Voltage": ChannelValue(
                        range=(14.0, 14.4),
                        variation="noise",
                    ),
                },
            ),
        ],
    )


def create_acceleration_scenario(
    start_rpm: float = 1500.0,
    end_rpm: float = 7000.0,
    duration: float = 5.0,
) -> Scenario:
    """Create an acceleration scenario.

    Simulates smooth acceleration from low to high RPM with
    corresponding throttle position changes.

    Args:
        start_rpm: Starting RPM.
        end_rpm: Target RPM.
        duration: Duration of acceleration in seconds.

    Returns:
        A Scenario instance for acceleration simulation.

    Example:
        >>> scenario = create_acceleration_scenario(2000, 7500, 4.0)
        >>> await runner.run(scenario)
    """
    return Scenario(
        name="Acceleration",
        description=f"Acceleration from {start_rpm} to {end_rpm} RPM",
        stages=[
            Stage(
                name="Accelerate",
                duration=duration,
                channels={
                    "Coolant Temperature": ChannelValue(value=358.15),
                    "Oil Pressure": ChannelValue(value=400.0),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": start_rpm, "to": end_rpm, "curve": "ease_in"}
                    ),
                    "Throttle Position": Transition.model_validate(
                        {"from": 20.0, "to": 100.0, "curve": "ease_out"}
                    ),
                },
            ),
        ],
    )


# =============================================================================
# WARNING CONDITION SCENARIOS
# =============================================================================


def create_overheating_scenario(
    duration: float = 30.0,
    *,
    start_temp_k: float = 363.15,  # 90°C - normal operating
    end_temp_k: float = 393.15,  # 120°C - overheating
) -> Scenario:
    """Create an overheating scenario.

    Simulates engine overheating with rising coolant temperature,
    thermo fans activating, and warning lights triggering.

    Args:
        duration: Total duration of the scenario in seconds.
        start_temp_k: Starting coolant temperature in Kelvin (default 90°C).
        end_temp_k: Ending coolant temperature in Kelvin (default 120°C).

    Returns:
        A Scenario instance for overheating simulation.

    Example:
        >>> scenario = create_overheating_scenario(60.0)
        >>> await runner.run(scenario)
    """
    return Scenario(
        name="Overheating",
        description="Engine overheating with warning lights and fan activation",
        stages=[
            # Normal operation
            Stage(
                name="Normal Operation",
                duration=duration * 0.3,
                channels={
                    "RPM": ChannelValue(
                        range=(850.0, 900.0),
                        variation="sine",
                        period=2.0,
                    ),
                    "Oil Pressure": ChannelValue(
                        range=(300.0, 350.0),
                        variation="noise",
                    ),
                    "Thermo Fan 1": ChannelValue(value=0.0),
                    "Check Engine Light": ChannelValue(value=0.0),
                    "Battery Voltage": ChannelValue(value=14.2),
                },
                transitions={
                    "Coolant Temperature": Transition.model_validate(
                        {"from": start_temp_k, "to": start_temp_k + 5, "curve": "linear"}
                    ),
                },
            ),
            # Fan 1 activates (95°C)
            Stage(
                name="Fan 1 Active",
                duration=duration * 0.2,
                channels={
                    "RPM": ChannelValue(
                        range=(850.0, 920.0),
                        variation="sine",
                        period=2.0,
                    ),
                    "Oil Pressure": ChannelValue(
                        range=(280.0, 320.0),
                        variation="noise",
                    ),
                    "Thermo Fan 1": ChannelValue(value=1.0),
                    "Thermo Fan 2": ChannelValue(value=0.0),
                    "Check Engine Light": ChannelValue(value=0.0),
                },
                transitions={
                    "Coolant Temperature": Transition.model_validate(
                        {"from": 368.15, "to": 378.15, "curve": "linear"}  # 95°C -> 105°C
                    ),
                },
            ),
            # Fan 2 activates, temperature still rising
            Stage(
                name="Fan 2 Active",
                duration=duration * 0.2,
                channels={
                    "RPM": ChannelValue(
                        range=(850.0, 950.0),
                        variation="sine",
                        period=1.5,
                    ),
                    "Oil Pressure": ChannelValue(
                        range=(250.0, 300.0),
                        variation="noise",
                    ),
                    "Thermo Fan 1": ChannelValue(value=1.0),
                    "Thermo Fan 2": ChannelValue(value=1.0),
                    "Check Engine Light": ChannelValue(value=0.0),
                },
                transitions={
                    "Coolant Temperature": Transition.model_validate(
                        {"from": 378.15, "to": 388.15, "curve": "linear"}  # 105°C -> 115°C
                    ),
                },
            ),
            # Critical - Check engine light on
            Stage(
                name="Critical Overheating",
                duration=duration * 0.3,
                channels={
                    "RPM": ChannelValue(
                        range=(800.0, 1000.0),
                        variation="noise",
                    ),
                    "Oil Pressure": ChannelValue(
                        range=(200.0, 280.0),
                        variation="noise",
                    ),
                    "Thermo Fan 1": ChannelValue(value=1.0),
                    "Thermo Fan 2": ChannelValue(value=1.0),
                    "Thermo Fan 3": ChannelValue(value=1.0),
                    "Check Engine Light": ChannelValue(value=1.0),
                },
                transitions={
                    "Coolant Temperature": Transition.model_validate(
                        {"from": 388.15, "to": end_temp_k, "curve": "ease_out"}
                    ),
                },
            ),
        ],
    )


def create_low_oil_pressure_scenario(duration: float = 20.0) -> Scenario:
    """Create a low oil pressure warning scenario.

    Simulates oil pressure dropping to dangerous levels with
    warning light activation.

    Args:
        duration: Total duration of the scenario in seconds.

    Returns:
        A Scenario instance for low oil pressure simulation.

    Example:
        >>> scenario = create_low_oil_pressure_scenario(30.0)
        >>> await runner.run(scenario)
    """
    return Scenario(
        name="Low Oil Pressure",
        description="Oil pressure dropping with warning light activation",
        stages=[
            # Normal oil pressure
            Stage(
                name="Normal Pressure",
                duration=duration * 0.3,
                channels={
                    "RPM": ChannelValue(
                        range=(2500.0, 3000.0),
                        variation="sine",
                        period=3.0,
                    ),
                    "Coolant Temperature": ChannelValue(value=358.15),  # 85°C
                    "Oil Temperature": ChannelValue(value=373.15),  # 100°C
                    "Oil Pressure Light": ChannelValue(value=0.0),
                    "Check Engine Light": ChannelValue(value=0.0),
                },
                transitions={
                    "Oil Pressure": Transition.model_validate(
                        {"from": 400.0, "to": 350.0, "curve": "linear"}
                    ),
                },
            ),
            # Pressure dropping
            Stage(
                name="Pressure Dropping",
                duration=duration * 0.3,
                channels={
                    "RPM": ChannelValue(
                        range=(2500.0, 3000.0),
                        variation="sine",
                        period=3.0,
                    ),
                    "Coolant Temperature": ChannelValue(value=358.15),
                    "Oil Temperature": ChannelValue(value=378.15),  # Rising to 105°C
                    "Oil Pressure Light": ChannelValue(value=0.0),
                    "Check Engine Light": ChannelValue(value=0.0),
                },
                transitions={
                    "Oil Pressure": Transition.model_validate(
                        {"from": 350.0, "to": 150.0, "curve": "ease_in"}
                    ),
                },
            ),
            # Warning light on
            Stage(
                name="Warning Active",
                duration=duration * 0.4,
                channels={
                    "RPM": ChannelValue(
                        range=(2000.0, 2500.0),
                        variation="noise",
                    ),
                    "Coolant Temperature": ChannelValue(value=363.15),  # 90°C
                    "Oil Temperature": ChannelValue(value=383.15),  # 110°C
                    "Oil Pressure Light": ChannelValue(value=1.0),
                    "Check Engine Light": ChannelValue(value=1.0),
                },
                transitions={
                    "Oil Pressure": Transition.model_validate(
                        {"from": 150.0, "to": 80.0, "curve": "linear"}  # Critically low
                    ),
                },
            ),
        ],
    )


def create_redline_scenario(
    redline_rpm: float = 7500.0,
    duration: float = 15.0,
) -> Scenario:
    """Create a redline/rev-limiter scenario.

    Simulates aggressive acceleration hitting the rev limiter,
    with auxiliary RPM limiter activation.

    Args:
        redline_rpm: The redline RPM value.
        duration: Total duration of the scenario in seconds.

    Returns:
        A Scenario instance for redline simulation.

    Example:
        >>> scenario = create_redline_scenario(8000.0, 20.0)
        >>> await runner.run(scenario)
    """
    return Scenario(
        name="Redline",
        description=f"Hitting the rev limiter at {redline_rpm} RPM",
        stages=[
            # Build-up
            Stage(
                name="Acceleration",
                duration=duration * 0.5,
                channels={
                    "Coolant Temperature": ChannelValue(value=358.15),
                    "Oil Pressure": ChannelValue(
                        range=(350.0, 450.0),
                        variation="noise",
                    ),
                    "Aux RPM Limiter Active": ChannelValue(value=0.0),
                    "Engine Limiting Active": ChannelValue(value=0.0),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 4000.0, "to": redline_rpm - 500, "curve": "ease_in"}
                    ),
                    "Throttle Position": Transition.model_validate(
                        {"from": 50.0, "to": 100.0, "curve": "linear"}
                    ),
                    "Injector Duty Cycle Primary": Transition.model_validate(
                        {"from": 40.0, "to": 85.0, "curve": "ease_in"}
                    ),
                },
            ),
            # At redline with limiter active
            Stage(
                name="At Redline",
                duration=duration * 0.5,
                channels={
                    "Coolant Temperature": ChannelValue(value=363.15),  # 90°C
                    "Oil Pressure": ChannelValue(
                        range=(400.0, 500.0),
                        variation="noise",
                    ),
                    "Throttle Position": ChannelValue(value=100.0),
                    "Aux RPM Limiter Active": ChannelValue(value=1.0),
                    "Engine Limiting Active": ChannelValue(value=1.0),
                    "Injector Duty Cycle Primary": ChannelValue(
                        range=(80.0, 95.0),
                        variation="noise",
                    ),
                },
                transitions={
                    # RPM bouncing off limiter
                    "RPM": Transition.model_validate(
                        {"from": redline_rpm - 500, "to": redline_rpm, "curve": "ease_out"}
                    ),
                },
            ),
        ],
    )


def create_battery_warning_scenario(duration: float = 20.0) -> Scenario:
    """Create a battery/charging system warning scenario.

    Simulates alternator failure with dropping voltage and warning light.

    Args:
        duration: Total duration of the scenario in seconds.

    Returns:
        A Scenario instance for battery warning simulation.

    Example:
        >>> scenario = create_battery_warning_scenario(30.0)
        >>> await runner.run(scenario)
    """
    return Scenario(
        name="Battery Warning",
        description="Alternator failure with dropping voltage",
        stages=[
            # Normal operation
            Stage(
                name="Normal Charging",
                duration=duration * 0.3,
                channels={
                    "RPM": ChannelValue(
                        range=(2000.0, 2500.0),
                        variation="sine",
                        period=4.0,
                    ),
                    "Coolant Temperature": ChannelValue(value=358.15),
                    "Oil Pressure": ChannelValue(value=350.0),
                    "Battery Light": ChannelValue(value=0.0),
                },
                transitions={
                    "Battery Voltage": Transition.model_validate(
                        {"from": 14.2, "to": 13.8, "curve": "linear"}
                    ),
                },
            ),
            # Voltage dropping
            Stage(
                name="Voltage Dropping",
                duration=duration * 0.3,
                channels={
                    "RPM": ChannelValue(
                        range=(2000.0, 2500.0),
                        variation="sine",
                        period=4.0,
                    ),
                    "Coolant Temperature": ChannelValue(value=358.15),
                    "Oil Pressure": ChannelValue(value=350.0),
                    "Battery Light": ChannelValue(value=0.0),
                },
                transitions={
                    "Battery Voltage": Transition.model_validate(
                        {"from": 13.8, "to": 12.5, "curve": "ease_in"}
                    ),
                },
            ),
            # Warning light on
            Stage(
                name="Battery Warning",
                duration=duration * 0.4,
                channels={
                    "RPM": ChannelValue(
                        range=(1800.0, 2200.0),
                        variation="noise",
                    ),
                    "Coolant Temperature": ChannelValue(value=358.15),
                    "Oil Pressure": ChannelValue(value=320.0),
                    "Battery Light": ChannelValue(value=1.0),
                },
                transitions={
                    "Battery Voltage": Transition.model_validate(
                        {"from": 12.5, "to": 11.5, "curve": "linear"}
                    ),
                },
            ),
        ],
    )


# =============================================================================
# REALISTIC DRIVING SCENARIOS
# =============================================================================


def create_warmup_scenario(duration: float = 120.0) -> Scenario:
    """Create a cold start warmup scenario.

    Simulates starting a cold engine and warming up to operating
    temperature with realistic behavior like high idle, fast warm-up
    enrichment, and gradual temperature rise.

    Args:
        duration: Total warmup duration in seconds.

    Returns:
        A Scenario instance for warmup simulation.

    Example:
        >>> scenario = create_warmup_scenario(180.0)  # 3 minute warmup
        >>> await runner.run(scenario)
    """
    cold_temp_k = 283.15  # 10°C
    warm_temp_k = 363.15  # 90°C

    return Scenario(
        name="Cold Start Warmup",
        description="Engine warming up from cold start",
        stages=[
            # Initial cold start - high idle
            Stage(
                name="Cold Start",
                duration=duration * 0.15,
                channels={
                    "Throttle Position": ChannelValue(value=0.0),
                    "Oil Pressure": ChannelValue(
                        range=(250.0, 300.0),  # Lower when cold
                        variation="noise",
                    ),
                    "Battery Voltage": ChannelValue(value=14.4),  # Higher charging cold
                    "Wideband Lambda 1": ChannelValue(value=0.85),  # Rich for cold start
                    "Injector Duty Cycle Primary": ChannelValue(
                        range=(8.0, 12.0),
                        variation="noise",
                    ),
                    "Thermo Fan 1": ChannelValue(value=0.0),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 1200.0, "to": 1100.0, "curve": "ease_out"}
                    ),
                    "Coolant Temperature": Transition.model_validate(
                        {"from": cold_temp_k, "to": cold_temp_k + 15, "curve": "linear"}
                    ),
                    "Oil Temperature": Transition.model_validate(
                        {"from": cold_temp_k, "to": cold_temp_k + 10, "curve": "linear"}
                    ),
                },
            ),
            # Early warmup - still elevated idle
            Stage(
                name="Early Warmup",
                duration=duration * 0.25,
                channels={
                    "Throttle Position": ChannelValue(value=0.0),
                    "Oil Pressure": ChannelValue(
                        range=(280.0, 330.0),
                        variation="noise",
                    ),
                    "Battery Voltage": ChannelValue(value=14.3),
                    "Wideband Lambda 1": ChannelValue(
                        range=(0.88, 0.95),
                        variation="random_walk",
                    ),
                    "Injector Duty Cycle Primary": ChannelValue(
                        range=(6.0, 10.0),
                        variation="noise",
                    ),
                    "Thermo Fan 1": ChannelValue(value=0.0),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 1100.0, "to": 950.0, "curve": "ease_out"}
                    ),
                    "Coolant Temperature": Transition.model_validate(
                        {"from": cold_temp_k + 15, "to": 323.15, "curve": "ease_in"}  # -> 50°C
                    ),
                    "Oil Temperature": Transition.model_validate(
                        {"from": cold_temp_k + 10, "to": 313.15, "curve": "linear"}  # -> 40°C
                    ),
                },
            ),
            # Mid warmup - approaching normal
            Stage(
                name="Mid Warmup",
                duration=duration * 0.35,
                channels={
                    "Throttle Position": ChannelValue(value=0.0),
                    "Oil Pressure": ChannelValue(
                        range=(300.0, 380.0),
                        variation="noise",
                    ),
                    "Battery Voltage": ChannelValue(value=14.2),
                    "Wideband Lambda 1": ChannelValue(
                        range=(0.95, 1.02),
                        variation="random_walk",
                    ),
                    "Injector Duty Cycle Primary": ChannelValue(
                        range=(4.0, 7.0),
                        variation="noise",
                    ),
                    "Thermo Fan 1": ChannelValue(value=0.0),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 950.0, "to": 850.0, "curve": "ease_out"}
                    ),
                    "Coolant Temperature": Transition.model_validate(
                        {"from": 323.15, "to": 348.15, "curve": "ease_in"}  # 50°C -> 75°C
                    ),
                    "Oil Temperature": Transition.model_validate(
                        {"from": 313.15, "to": 343.15, "curve": "linear"}  # 40°C -> 70°C
                    ),
                },
            ),
            # Final warmup - at operating temp
            Stage(
                name="Operating Temperature",
                duration=duration * 0.25,
                channels={
                    "Throttle Position": ChannelValue(value=0.0),
                    "Oil Pressure": ChannelValue(
                        range=(320.0, 380.0),
                        variation="noise",
                    ),
                    "Battery Voltage": ChannelValue(
                        range=(14.0, 14.3),
                        variation="noise",
                    ),
                    "Wideband Lambda 1": ChannelValue(
                        range=(0.98, 1.02),
                        variation="sine",
                        period=3.0,
                    ),
                    "Injector Duty Cycle Primary": ChannelValue(
                        range=(3.0, 5.0),
                        variation="noise",
                    ),
                    "Thermo Fan 1": ChannelValue(value=0.0),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 850.0, "to": 830.0, "curve": "linear"}
                    ),
                    "Coolant Temperature": Transition.model_validate(
                        {"from": 348.15, "to": warm_temp_k, "curve": "ease_out"}  # -> 90°C
                    ),
                    "Oil Temperature": Transition.model_validate(
                        {"from": 343.15, "to": 363.15, "curve": "linear"}  # -> 90°C
                    ),
                },
            ),
        ],
    )


def create_track_lap_scenario(lap_duration: float = 90.0) -> Scenario:
    """Create a single track lap scenario.

    Simulates a track lap with varying conditions: straights,
    braking zones, corners, and acceleration out of turns.

    Args:
        lap_duration: Duration of one lap in seconds.

    Returns:
        A Scenario instance for track lap simulation.

    Example:
        >>> scenario = create_track_lap_scenario(80.0)
        >>> await runner.run(scenario)
    """
    return Scenario(
        name="Track Lap",
        description="Single track lap with straights, braking, and corners",
        stages=[
            # Start/finish straight - full throttle
            Stage(
                name="Main Straight",
                duration=lap_duration * 0.15,
                channels={
                    "Throttle Position": ChannelValue(value=100.0),
                    "Coolant Temperature": ChannelValue(
                        range=(358.15, 368.15),
                        variation="noise",
                    ),
                    "Oil Temperature": ChannelValue(
                        range=(373.15, 383.15),
                        variation="noise",
                    ),
                    "Oil Pressure": ChannelValue(
                        range=(400.0, 480.0),
                        variation="noise",
                    ),
                    "Brake Pedal Switch": ChannelValue(value=0.0),
                    "Wideband Lambda 1": ChannelValue(
                        range=(0.82, 0.88),
                        variation="noise",
                    ),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 5500.0, "to": 7200.0, "curve": "ease_in"}
                    ),
                    "Vehicle Speed": Transition.model_validate(
                        {"from": 160.0, "to": 220.0, "curve": "ease_in"}
                    ),
                    "Injector Duty Cycle Primary": Transition.model_validate(
                        {"from": 65.0, "to": 88.0, "curve": "ease_in"}
                    ),
                },
            ),
            # Heavy braking zone
            Stage(
                name="Braking Zone",
                duration=lap_duration * 0.08,
                channels={
                    "Coolant Temperature": ChannelValue(value=365.15),
                    "Oil Temperature": ChannelValue(value=378.15),
                    "Brake Pedal Switch": ChannelValue(value=1.0),
                    "Wideband Lambda 1": ChannelValue(
                        range=(0.95, 1.05),
                        variation="noise",
                    ),
                    "Decel Cut Active": ChannelValue(value=1.0),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 7200.0, "to": 4000.0, "curve": "ease_out"}
                    ),
                    "Throttle Position": Transition.model_validate(
                        {"from": 100.0, "to": 0.0, "curve": "ease_out"}
                    ),
                    "Vehicle Speed": Transition.model_validate(
                        {"from": 220.0, "to": 80.0, "curve": "ease_out"}
                    ),
                    "Oil Pressure": Transition.model_validate(
                        {"from": 450.0, "to": 280.0, "curve": "ease_out"}
                    ),
                    "Brake Pressure": Transition.model_validate(
                        {"from": 0.0, "to": 8000.0, "curve": "ease_in"}
                    ),
                },
            ),
            # Slow corner
            Stage(
                name="Slow Corner",
                duration=lap_duration * 0.12,
                channels={
                    "Coolant Temperature": ChannelValue(value=363.15),
                    "Oil Temperature": ChannelValue(value=378.15),
                    "Oil Pressure": ChannelValue(
                        range=(280.0, 350.0),
                        variation="noise",
                    ),
                    "Brake Pedal Switch": ChannelValue(value=0.0),
                    "Decel Cut Active": ChannelValue(value=0.0),
                    "Wideband Lambda 1": ChannelValue(
                        range=(0.92, 1.0),
                        variation="noise",
                    ),
                    "Brake Pressure": ChannelValue(value=0.0),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 4000.0, "to": 3500.0, "curve": "linear"}
                    ),
                    "Throttle Position": Transition.model_validate(
                        {"from": 0.0, "to": 25.0, "curve": "ease_in"}
                    ),
                    "Vehicle Speed": Transition.model_validate(
                        {"from": 80.0, "to": 70.0, "curve": "linear"}
                    ),
                    "Lateral G": Transition.model_validate(
                        {"from": 0.0, "to": 12.0, "curve": "ease_in_out"}  # ~1.2G
                    ),
                },
            ),
            # Exit and short straight
            Stage(
                name="Corner Exit",
                duration=lap_duration * 0.12,
                channels={
                    "Coolant Temperature": ChannelValue(
                        range=(358.15, 365.15),
                        variation="noise",
                    ),
                    "Oil Temperature": ChannelValue(value=378.15),
                    "Brake Pedal Switch": ChannelValue(value=0.0),
                    "Wideband Lambda 1": ChannelValue(
                        range=(0.85, 0.92),
                        variation="noise",
                    ),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 3500.0, "to": 6500.0, "curve": "ease_in"}
                    ),
                    "Throttle Position": Transition.model_validate(
                        {"from": 25.0, "to": 100.0, "curve": "ease_out"}
                    ),
                    "Vehicle Speed": Transition.model_validate(
                        {"from": 70.0, "to": 180.0, "curve": "ease_in"}
                    ),
                    "Oil Pressure": Transition.model_validate(
                        {"from": 320.0, "to": 450.0, "curve": "ease_in"}
                    ),
                    "Lateral G": Transition.model_validate(
                        {"from": 12.0, "to": 0.0, "curve": "ease_out"}
                    ),
                    "Injector Duty Cycle Primary": Transition.model_validate(
                        {"from": 35.0, "to": 78.0, "curve": "ease_in"}
                    ),
                },
            ),
            # Medium speed section
            Stage(
                name="Esses",
                duration=lap_duration * 0.18,
                channels={
                    "Coolant Temperature": ChannelValue(
                        range=(360.15, 368.15),
                        variation="random_walk",
                    ),
                    "Oil Temperature": ChannelValue(value=378.15),
                    "Brake Pedal Switch": ChannelValue(value=0.0),
                    "Wideband Lambda 1": ChannelValue(
                        range=(0.88, 0.98),
                        variation="random_walk",
                    ),
                    "Brake Pressure": ChannelValue(value=0.0),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 6500.0, "to": 5500.0, "curve": "ease_in_out"}
                    ),
                    "Throttle Position": Transition.model_validate(
                        {"from": 100.0, "to": 70.0, "curve": "ease_in_out"}
                    ),
                    "Vehicle Speed": Transition.model_validate(
                        {"from": 180.0, "to": 150.0, "curve": "ease_in_out"}
                    ),
                    "Lateral G": Transition.model_validate(
                        {"from": 0.0, "to": 8.0, "curve": "ease_in_out"}
                    ),
                },
            ),
            # Another braking zone
            Stage(
                name="Braking Zone 2",
                duration=lap_duration * 0.07,
                channels={
                    "Coolant Temperature": ChannelValue(value=365.15),
                    "Oil Temperature": ChannelValue(value=380.15),
                    "Brake Pedal Switch": ChannelValue(value=1.0),
                    "Wideband Lambda 1": ChannelValue(value=1.0),
                    "Decel Cut Active": ChannelValue(value=1.0),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 5500.0, "to": 3800.0, "curve": "ease_out"}
                    ),
                    "Throttle Position": Transition.model_validate(
                        {"from": 70.0, "to": 0.0, "curve": "linear"}
                    ),
                    "Vehicle Speed": Transition.model_validate(
                        {"from": 150.0, "to": 90.0, "curve": "ease_out"}
                    ),
                    "Oil Pressure": Transition.model_validate(
                        {"from": 420.0, "to": 300.0, "curve": "linear"}
                    ),
                    "Brake Pressure": Transition.model_validate(
                        {"from": 0.0, "to": 6000.0, "curve": "ease_in"}
                    ),
                    "Lateral G": Transition.model_validate(
                        {"from": 8.0, "to": 2.0, "curve": "linear"}
                    ),
                },
            ),
            # Hairpin
            Stage(
                name="Hairpin",
                duration=lap_duration * 0.10,
                channels={
                    "Coolant Temperature": ChannelValue(value=363.15),
                    "Oil Temperature": ChannelValue(value=378.15),
                    "Oil Pressure": ChannelValue(
                        range=(260.0, 320.0),
                        variation="noise",
                    ),
                    "Brake Pedal Switch": ChannelValue(value=0.0),
                    "Decel Cut Active": ChannelValue(value=0.0),
                    "Wideband Lambda 1": ChannelValue(
                        range=(0.90, 1.0),
                        variation="noise",
                    ),
                    "Brake Pressure": ChannelValue(value=0.0),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 3800.0, "to": 3200.0, "curve": "linear"}
                    ),
                    "Throttle Position": Transition.model_validate(
                        {"from": 0.0, "to": 30.0, "curve": "ease_in"}
                    ),
                    "Vehicle Speed": Transition.model_validate(
                        {"from": 90.0, "to": 55.0, "curve": "ease_out"}
                    ),
                    "Lateral G": Transition.model_validate(
                        {"from": 2.0, "to": 14.0, "curve": "ease_in"}  # ~1.4G max
                    ),
                },
            ),
            # Back straight - building speed
            Stage(
                name="Back Straight",
                duration=lap_duration * 0.18,
                channels={
                    "Coolant Temperature": ChannelValue(
                        range=(358.15, 365.15),
                        variation="noise",
                    ),
                    "Oil Temperature": ChannelValue(
                        range=(375.15, 383.15),
                        variation="noise",
                    ),
                    "Brake Pedal Switch": ChannelValue(value=0.0),
                    "Wideband Lambda 1": ChannelValue(
                        range=(0.82, 0.88),
                        variation="noise",
                    ),
                },
                transitions={
                    "RPM": Transition.model_validate(
                        {"from": 3200.0, "to": 7000.0, "curve": "ease_in"}
                    ),
                    "Throttle Position": Transition.model_validate(
                        {"from": 30.0, "to": 100.0, "curve": "ease_out"}
                    ),
                    "Vehicle Speed": Transition.model_validate(
                        {"from": 55.0, "to": 200.0, "curve": "ease_in"}
                    ),
                    "Oil Pressure": Transition.model_validate(
                        {"from": 300.0, "to": 460.0, "curve": "ease_in"}
                    ),
                    "Lateral G": Transition.model_validate(
                        {"from": 14.0, "to": 0.0, "curve": "ease_out"}
                    ),
                    "Injector Duty Cycle Primary": Transition.model_validate(
                        {"from": 30.0, "to": 85.0, "curve": "ease_in"}
                    ),
                },
            ),
        ],
    )


def create_track_session_scenario(
    laps: int = 3,
    lap_duration: float = 90.0,
) -> Scenario:
    """Create a multi-lap track session scenario.

    Creates a series of track laps that can loop, simulating an
    extended track session with increasing temperatures.

    Args:
        laps: Number of laps to simulate.
        lap_duration: Duration of each lap in seconds.

    Returns:
        A Scenario instance for track session simulation.

    Example:
        >>> scenario = create_track_session_scenario(5, 80.0)
        >>> await runner.run(scenario)
    """
    single_lap = create_track_lap_scenario(lap_duration)

    # For multi-lap, we create a scenario that loops
    return Scenario(
        name=f"Track Session ({laps} laps)",
        description=f"{laps} lap track session with realistic conditions",
        loop=True,  # Will need to be stopped manually or use duration
        stages=list(single_lap.stages),
    )
