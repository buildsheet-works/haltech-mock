"""Scenario definition models for simulation sequences."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class ChannelValue(BaseModel):
    """A static or dynamic channel value for scenario stages.

    Can represent either a fixed value or a range with variation.
    """

    value: float | None = Field(default=None, description="Static value")
    units: str | None = Field(
        default=None,
        description="Units for auto-conversion (e.g., 'C' for Celsius)",
    )
    range: tuple[float, float] | None = Field(
        default=None,
        description="Value range for variation (min, max)",
    )
    variation: Literal["none", "sine", "noise", "random_walk"] = Field(
        default="none",
        description="Type of value variation",
    )
    period: float = Field(
        default=1.0,
        ge=0.01,
        description="Period in seconds for sine variation",
    )

    model_config = {"frozen": True}

    @model_validator(mode="after")
    def validate_value_or_range(self) -> ChannelValue:
        """Ensure either value or range is specified."""
        if self.value is None and self.range is None:
            msg = "Either 'value' or 'range' must be specified"
            raise ValueError(msg)
        if self.value is not None and self.range is not None:
            msg = "Cannot specify both 'value' and 'range'"
            raise ValueError(msg)
        return self


class Transition(BaseModel):
    """Defines how a value changes over the duration of a stage.

    Supports various interpolation curves for smooth transitions.
    """

    from_value: float = Field(..., alias="from", description="Starting value")
    to_value: float = Field(..., alias="to", description="Ending value")
    curve: Literal["linear", "exponential", "ease_in", "ease_out", "ease_in_out"] = Field(
        default="linear",
        description="Interpolation curve type",
    )

    model_config = {"frozen": True, "populate_by_name": True}


class GearSequence(BaseModel):
    """Sequence of gear changes during a stage."""

    sequence: list[int] = Field(..., min_length=1, description="Gear sequence")
    interval: float = Field(
        ...,
        gt=0,
        description="Seconds between gear changes",
    )

    model_config = {"frozen": True}


# Type for transition specifications
TransitionType = Transition | GearSequence


class Stage(BaseModel):
    """A single stage within a scenario.

    Stages define channel values and transitions for a specific duration.
    """

    name: str = Field(..., min_length=1, description="Stage name")
    duration: float = Field(..., gt=0, description="Stage duration in seconds")
    channels: dict[str, ChannelValue] = Field(
        default_factory=dict,
        description="Channel values for this stage",
    )
    transitions: dict[str, TransitionType] = Field(
        default_factory=dict,
        description="Value transitions during this stage",
    )

    model_config = {"frozen": True}

    @field_validator("channels", mode="before")
    @classmethod
    def normalize_channels(cls, v: dict[str, Any]) -> dict[str, ChannelValue]:
        """Allow simple float values or full ChannelValue objects."""
        result: dict[str, ChannelValue] = {}
        for key, val in v.items():
            if isinstance(val, (int, float)):
                result[key] = ChannelValue(value=float(val))
            elif isinstance(val, dict):
                result[key] = ChannelValue(**val)
            elif isinstance(val, ChannelValue):
                result[key] = val
            else:
                msg = f"Invalid channel value type: {type(val)}"
                raise TypeError(msg)
        return result

    @field_validator("transitions", mode="before")
    @classmethod
    def normalize_transitions(cls, v: dict[str, Any]) -> dict[str, TransitionType]:
        """Parse transition specifications."""
        result: dict[str, TransitionType] = {}
        for key, val in v.items():
            if isinstance(val, dict):
                if "sequence" in val:
                    result[key] = GearSequence(**val)
                else:
                    result[key] = Transition(**val)
            elif isinstance(val, (Transition, GearSequence)):
                result[key] = val
            else:
                msg = f"Invalid transition type: {type(val)}"
                raise TypeError(msg)
        return result


class Scenario(BaseModel):
    """Complete scenario definition for simulation sequences.

    A scenario consists of one or more stages that execute sequentially,
    optionally looping.
    """

    name: str = Field(..., min_length=1, description="Scenario name")
    description: str = Field(default="", description="Scenario description")
    duration: float | None = Field(
        default=None,
        description="Total duration in seconds (None = sum of stages)",
    )
    loop: bool = Field(default=False, description="Whether to loop the scenario")
    stages: list[Stage] = Field(..., min_length=1, description="Scenario stages")

    model_config = {"frozen": True}

    @classmethod
    def from_json_file(cls, path: str | Path) -> Scenario:
        """Load a scenario from a JSON file."""
        import json

        file_path = Path(path)
        with file_path.open() as f:
            data: dict[str, Any] = json.load(f)
        return cls.model_validate(data)

    @property
    def total_duration(self) -> float:
        """Calculate total duration from stages."""
        if self.duration is not None:
            return self.duration
        return sum(stage.duration for stage in self.stages)
