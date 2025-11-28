"""Pydantic models for haltech-mock."""

from __future__ import annotations

from haltech_mock.models.channel import (
    BitFieldDefinition,
    BitPosition,
    BitRange,
    ChannelDefinition,
    ChannelType,
)
from haltech_mock.models.engine_state import EngineState
from haltech_mock.models.protocol import (
    FrameDefinition,
    ProtocolDefinition,
    ProtocolMetadata,
)
from haltech_mock.models.scenario import (
    ChannelValue,
    GearSequence,
    Scenario,
    Stage,
    Transition,
    TransitionType,
)

__all__ = [
    "BitFieldDefinition",
    "BitPosition",
    "BitRange",
    "ChannelDefinition",
    "ChannelType",
    "ChannelValue",
    "EngineState",
    "FrameDefinition",
    "GearSequence",
    "ProtocolDefinition",
    "ProtocolMetadata",
    "Scenario",
    "Stage",
    "Transition",
    "TransitionType",
]
