"""Channel and bit field definition models for Haltech CAN protocol.

This module defines Pydantic models for representing data channels within
CAN frames. Channels describe how to interpret raw bytes as engineering
values (e.g., RPM, temperature, pressure).

Example:
    Loading a channel definition from the protocol::

        channel = ChannelDefinition(
            name="RPM",
            bytes=[0, 1],
            signed=False,
            units="RPM",
            conversion="x",
        )
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class BitPosition(BaseModel):
    """Position of a single bit within a CAN frame byte.

    Used to locate boolean flags within the 8-byte CAN frame payload.

    Attributes:
        byte: Byte index within the frame (0-7).
        bit: Bit index within the byte (0=LSB, 7=MSB).

    Example:
        >>> pos = BitPosition(byte=1, bit=7)  # Bit 7 of byte 1
    """

    byte: int = Field(..., ge=0, le=7, description="Byte index (0-7)")
    bit: int = Field(..., ge=0, le=7, description="Bit index (0=LSB, 7=MSB)")

    model_config = {"frozen": True}


class BitRange(BaseModel):
    """Range of bits within a single byte for multi-bit values.

    Used for enum values that span multiple bits within a byte,
    such as a 4-bit status code in the upper nibble.

    Attributes:
        byte: Byte index within the frame (0-7).
        bits: Bit range specification as "high:low" (e.g., "7:4").

    Example:
        >>> range_ = BitRange(byte=6, bits="7:4")  # Upper nibble of byte 6
        >>> range_.high_bit
        7
        >>> range_.low_bit
        4
    """

    byte: int = Field(..., ge=0, le=7, description="Byte index (0-7)")
    bits: str = Field(..., pattern=r"^\d:\d$", description="Bit range like '7:4'")

    model_config = {"frozen": True}

    @property
    def high_bit(self) -> int:
        """Get the high (most significant) bit of the range.

        Returns:
            The high bit index.
        """
        return int(self.bits.split(":")[0])

    @property
    def low_bit(self) -> int:
        """Get the low (least significant) bit of the range.

        Returns:
            The low bit index.
        """
        return int(self.bits.split(":")[1])


class ChannelDefinition(BaseModel):
    """Definition of a multi-byte data channel within a CAN frame.

    Channels represent values that span one or more bytes and require
    conversion from raw integer values to engineering units. The conversion
    formula transforms the raw value (denoted as 'x') to the final value.

    Attributes:
        name: Human-readable channel name (e.g., "RPM", "Coolant Temperature").
        bytes: List of byte indices containing this channel's data.
        signed: Whether the raw value should be interpreted as signed.
        units: Engineering units for the converted value.
        conversion: Mathematical expression to convert raw to engineering value.
        description: Optional detailed description of the channel.
        enum_values: Optional mapping of raw values to string labels.

    Example:
        >>> channel = ChannelDefinition(
        ...     name="Throttle Position",
        ...     bytes=[4, 5],
        ...     signed=False,
        ...     units="%",
        ...     conversion="x / 10",
        ... )
    """

    name: str = Field(..., min_length=1, description="Channel name")
    bytes: list[int] = Field(
        ...,
        min_length=1,
        max_length=4,
        description="Byte indices containing this channel's data",
    )
    signed: bool = Field(default=False, description="Whether the value is signed")
    units: str = Field(..., description="Engineering units (e.g., 'RPM', 'kPa', 'K')")
    conversion: str = Field(
        ...,
        description="Conversion expression from raw to engineering units (x = raw value)",
    )
    description: str = Field(default="", description="Human-readable description")
    enum_values: dict[str, str] | None = Field(
        default=None,
        description="For enum types, mapping of raw values to names",
    )

    model_config = {"frozen": True}


class BitFieldDefinition(BaseModel):
    """Definition of a bit field within a CAN frame.

    Bit fields represent boolean flags packed into individual bits,
    or multi-bit enum values extracted from a byte range.

    Attributes:
        name: Human-readable field name (e.g., "Check Engine Light").
        bits: Location of the bit(s) as BitPosition or BitRange.
        units: Type indicator - "bool" for flags, "enum" for multi-bit values.
        signed: Whether the value should be interpreted as signed.
        description: Optional detailed description.
        enum_values: For enum types, mapping of raw values to string labels.

    Example:
        >>> flag = BitFieldDefinition(
        ...     name="Oil Pressure Light",
        ...     bits=BitPosition(byte=1, bit=0),
        ...     units="bool",
        ... )
    """

    name: str = Field(..., min_length=1, description="Bit field name")
    bits: BitPosition | BitRange = Field(..., description="Bit location")
    units: Literal["bool", "enum"] = Field(
        default="bool",
        description="Unit type: 'bool' for single-bit flags, 'enum' for multi-bit values",
    )
    signed: bool = Field(default=False, description="Whether the value is signed")
    description: str = Field(default="", description="Human-readable description")
    enum_values: dict[str, str] | None = Field(
        default=None,
        description="For enum types, mapping of raw values to names",
    )

    model_config = {"frozen": True}


# Type alias for channels that can be either regular channels or bit fields
ChannelType = ChannelDefinition | BitFieldDefinition
