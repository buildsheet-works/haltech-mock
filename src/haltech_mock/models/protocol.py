"""Protocol definition models for Haltech CAN bus.

This module defines the complete protocol structure including frames,
metadata, and typical value ranges. The protocol definition is typically
loaded from a JSON file that describes all CAN frames and their contents.

Example:
    Loading a protocol from JSON::

        from haltech_mock.protocol import load_protocol
        protocol = load_protocol()
        print(protocol.protocol.version)  # "2.35.0"
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from haltech_mock.models.channel import (
    BitFieldDefinition,
    BitPosition,
    BitRange,
    ChannelDefinition,
    ChannelType,
)


class FrameDefinition(BaseModel):
    """Definition of a CAN frame containing multiple channels.

    Each frame is identified by its CAN arbitration ID and contains one
    or more channels that share the 8-byte payload. Frames are transmitted
    at a specific rate (e.g., 50Hz for engine core data).

    Attributes:
        name: Human-readable frame name (e.g., "Engine Core 1").
        rate_hz: Transmission frequency in Hz (typically 5-50Hz).
        channels: List of channel definitions within this frame.

    Example:
        >>> frame = FrameDefinition(
        ...     name="Engine Core 1",
        ...     rate_hz=50,
        ...     channels=[rpm_channel, throttle_channel],
        ... )
    """

    name: str = Field(..., min_length=1, description="Frame name")
    rate_hz: int = Field(
        ...,
        ge=1,
        le=100,
        description="Transmission rate in Hz",
    )
    channels: list[ChannelType] = Field(
        default_factory=list,
        description="Channels contained in this frame",
    )

    model_config = {"frozen": True}

    @field_validator("channels", mode="before")
    @classmethod
    def parse_channels(cls, v: list[dict[str, Any]]) -> list[ChannelType]:
        """Parse channel dictionaries into appropriate model types.

        Automatically determines whether each channel dict represents a
        ChannelDefinition (multi-byte value) or BitFieldDefinition (bit flag)
        based on the presence of the 'bits' key.

        Args:
            v: List of channel dictionaries from JSON.

        Returns:
            List of typed channel definitions.
        """
        result: list[ChannelType] = []
        for item in v:
            if "bits" in item:
                # It's a bit field
                bits_data = item["bits"]
                if isinstance(bits_data, dict):
                    if "bits" in bits_data:
                        # BitRange format: {"byte": 6, "bits": "7:4"}
                        item["bits"] = BitRange(**bits_data)
                    else:
                        # BitPosition format: {"byte": 1, "bit": 7}
                        item["bits"] = BitPosition(**bits_data)
                result.append(BitFieldDefinition(**item))
            else:
                # It's a regular channel
                result.append(ChannelDefinition(**item))
        return result


class ProtocolMetadata(BaseModel):
    """Metadata about the CAN protocol configuration.

    Contains bus-level settings and protocol identification information
    that applies to all frames.

    Attributes:
        name: Protocol name (e.g., "Haltech CAN Broadcast Protocol").
        version: Protocol version string (e.g., "2.35.0").
        bus_speed_bps: CAN bus bitrate (typically 1,000,000 for Haltech).
        id_bits: CAN ID width - 11 for standard, 29 for extended.
        endianness: Byte order for multi-byte values ("big" or "little").
        notes: Additional protocol notes and caveats.
    """

    name: str = Field(..., description="Protocol name")
    version: str = Field(..., description="Protocol version")
    bus_speed_bps: int = Field(
        default=1_000_000,
        description="CAN bus speed in bits per second",
    )
    id_bits: Literal[11, 29] = Field(
        default=11,
        description="CAN ID bit width (11 for standard, 29 for extended)",
    )
    endianness: Literal["big", "little"] = Field(
        default="big",
        description="Byte order for multi-byte values",
    )
    notes: list[str] = Field(
        default_factory=list,
        description="Additional protocol notes",
    )

    model_config = {"frozen": True}


class TypicalRange(BaseModel):
    """Typical value ranges for a channel.

    Provides reference values for idle, normal operation, and warning
    thresholds used for realistic simulation and validation.
    """

    model_config = {"frozen": True, "extra": "allow"}


class ProtocolDefinition(BaseModel):
    """Complete protocol definition including all frames and metadata.

    This is the root model representing the entire Haltech CAN protocol
    specification. It contains all frame definitions, conversion formulas,
    and typical operating ranges.

    Attributes:
        protocol: Bus-level metadata and configuration.
        frames: Frame definitions keyed by hex CAN ID (e.g., "0x360").
        unit_conversions: Common unit conversion formulas.
        typical_ranges: Expected value ranges for channels.

    Example:
        >>> protocol = ProtocolDefinition.model_validate(json_data)
        >>> rpm_info = protocol.get_channel("RPM")
        >>> if rpm_info:
        ...     frame_id, channel = rpm_info
        ...     print(f"RPM is in frame {frame_id}")
    """

    protocol: ProtocolMetadata = Field(..., description="Protocol metadata")
    frames: dict[str, FrameDefinition] = Field(
        ...,
        description="Frame definitions keyed by hex CAN ID (e.g., '0x360')",
    )
    unit_conversions: dict[str, str] = Field(
        default_factory=dict,
        description="Common unit conversion formulas",
    )
    typical_ranges: dict[str, dict[str, Annotated[float | int, Field()]]] = Field(
        default_factory=dict,
        description="Typical value ranges for channels",
    )

    model_config = {"frozen": True}

    @model_validator(mode="after")
    def validate_frame_ids(self) -> ProtocolDefinition:
        """Validate that all frame IDs are valid hex strings.

        Raises:
            ValueError: If any frame ID doesn't start with "0x" or isn't valid hex.

        Returns:
            The validated protocol definition.
        """
        for frame_id in self.frames:
            if not frame_id.startswith("0x"):
                msg = f"Frame ID must start with '0x': {frame_id}"
                raise ValueError(msg)
            try:
                int(frame_id, 16)
            except ValueError as e:
                msg = f"Invalid hex frame ID: {frame_id}"
                raise ValueError(msg) from e
        return self

    def get_frame(self, frame_id: str | int) -> FrameDefinition | None:
        """Get a frame definition by its CAN ID.

        Args:
            frame_id: CAN ID as hex string (e.g., "0x360") or integer (e.g., 864).

        Returns:
            The frame definition if found, None otherwise.

        Example:
            >>> frame = protocol.get_frame("0x360")
            >>> frame = protocol.get_frame(0x360)  # Also works
        """
        if isinstance(frame_id, int):
            frame_id = f"0x{frame_id:X}"
        return self.frames.get(frame_id)

    def get_channel(self, channel_name: str) -> tuple[str, ChannelType] | None:
        """Find a channel by name across all frames.

        Searches all frames for a channel with the given name. Channel names
        are unique across the protocol.

        Args:
            channel_name: The channel name to search for (e.g., "RPM").

        Returns:
            Tuple of (frame_id, channel_definition) if found, None otherwise.

        Example:
            >>> result = protocol.get_channel("Coolant Temperature")
            >>> if result:
            ...     frame_id, channel = result
        """
        for frame_id, frame in self.frames.items():
            for channel in frame.channels:
                if channel.name == channel_name:
                    return (frame_id, channel)
        return None

    def all_channels(self) -> list[tuple[str, ChannelType]]:
        """Get all channels across all frames.

        Returns:
            List of (frame_id, channel_definition) tuples for every channel
            in the protocol.

        Example:
            >>> for frame_id, channel in protocol.all_channels():
            ...     print(f"{channel.name} in {frame_id}")
        """
        result: list[tuple[str, ChannelType]] = []
        for frame_id, frame in self.frames.items():
            for channel in frame.channels:
                result.append((frame_id, channel))
        return result
