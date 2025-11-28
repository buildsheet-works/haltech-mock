"""Protocol loading, encoding, and decoding for Haltech CAN bus data.

This module provides functionality to load protocol definitions from JSON
and encode/decode values between engineering units and raw CAN frame bytes.

Example:
    Basic usage for encoding a value::

        from haltech_mock.protocol import load_protocol, Encoder

        protocol = load_protocol()
        encoder = Encoder(protocol)
        frame_data = encoder.encode_frame("0x360", {"RPM": 3500})
"""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path
from typing import TYPE_CHECKING, Any

from haltech_mock.models.channel import (
    BitFieldDefinition,
    BitPosition,
    BitRange,
    ChannelDefinition,
)
from haltech_mock.models.protocol import ProtocolDefinition

if TYPE_CHECKING:
    from haltech_mock.models.channel import ChannelType

# Default protocol file path
_DEFAULT_PROTOCOL_PATH = Path(__file__).parent / "data" / "haltech-can-protocol-v2.35.json"

# Cached protocol instance
_cached_protocol: ProtocolDefinition | None = None


def load_protocol(path: Path | str | None = None) -> ProtocolDefinition:
    """Load the protocol definition from JSON.

    Args:
        path: Path to protocol JSON file. Uses default if not specified.

    Returns:
        Validated ProtocolDefinition instance.
    """
    global _cached_protocol

    if path is None:
        if _cached_protocol is not None:
            return _cached_protocol
        path = _DEFAULT_PROTOCOL_PATH

    file_path = Path(path)
    with file_path.open() as f:
        data: dict[str, Any] = json.load(f)

    protocol = ProtocolDefinition.model_validate(data)

    if path == _DEFAULT_PROTOCOL_PATH or path is None:
        _cached_protocol = protocol

    return protocol


def clear_protocol_cache() -> None:
    """Clear the cached protocol instance."""
    global _cached_protocol
    _cached_protocol = None


class ConversionParser:
    """Parser for channel conversion expressions.

    Converts expressions like "x / 10" or "(x / 10) - 101.3" into
    bidirectional conversion functions. The 'x' in the expression represents
    the raw CAN value.

    Supported expression patterns:
        - "x" (identity)
        - "x / N" or "x * N" (scale)
        - "(x / N) + M" or "(x / N) - M" (scale + offset)
        - "(x * A / B) - M" (complex scale + offset)

    Attributes:
        expression: The original conversion expression string.
        scale: The computed scale factor.
        offset: The computed offset.

    Example:
        >>> parser = ConversionParser("x / 10")
        >>> parser.forward(1000)  # raw -> engineering
        100.0
        >>> parser.reverse(100)  # engineering -> raw
        1000.0
    """

    # Regex to match simple arithmetic operations
    _PATTERN = re.compile(
        r"^\s*"
        r"(?:\(\s*)?"  # Optional opening paren
        r"x\s*"  # x variable
        r"(?:"  # Group for optional operation
        r"([*/])\s*"  # Multiply or divide
        r"([\d.]+)"  # First number
        r")?"
        r"(?:\s*\))?"  # Optional closing paren
        r"(?:\s*"  # Optional second operation
        r"([+-])\s*"  # Add or subtract
        r"([\d.]+)"  # Second number
        r")?"
        r"\s*$"
    )

    def __init__(self, expression: str) -> None:
        """Parse a conversion expression.

        Args:
            expression: Conversion formula like "x / 10" or "(x / 10) - 101.3"
        """
        self.expression = expression
        self._parse()

    def _parse(self) -> None:
        """Parse the expression into components."""
        # Handle simple "x" case
        if self.expression.strip() == "x":
            self._scale = 1.0
            self._offset = 0.0
            return

        # Handle multiplication before division pattern: (x * a / b)
        mult_div_pattern = re.compile(
            r"^\s*\(?\s*x\s*\*\s*([\d.]+)\s*/\s*([\d.]+)\s*\)?\s*"
            r"(?:([+-])\s*([\d.]+))?\s*$"
        )
        match = mult_div_pattern.match(self.expression)
        if match:
            mult = float(match.group(1))
            div = float(match.group(2))
            self._scale = mult / div
            if match.group(3) and match.group(4):
                offset = float(match.group(4))
                self._offset = offset if match.group(3) == "+" else -offset
            else:
                self._offset = 0.0
            return

        # Handle simple patterns
        match = self._PATTERN.match(self.expression)
        if match:
            op1, num1, op2, num2 = match.groups()

            # Calculate scale factor
            if op1 is None:
                self._scale = 1.0
            elif op1 == "*":
                self._scale = float(num1)
            else:  # op1 == "/"
                self._scale = 1.0 / float(num1)

            # Calculate offset
            if op2 is None:
                self._offset = 0.0
            elif op2 == "+":
                self._offset = float(num2)
            else:  # op2 == "-"
                self._offset = -float(num2)
        else:
            # Fallback: assume identity
            self._scale = 1.0
            self._offset = 0.0

    def forward(self, raw: float) -> float:
        """Convert raw CAN value to engineering units.

        Args:
            raw: Raw integer value from CAN frame bytes.

        Returns:
            Engineering value in the channel's native units.
        """
        return raw * self._scale + self._offset

    def reverse(self, engineering: float) -> float:
        """Convert engineering value to raw CAN value.

        Args:
            engineering: Value in engineering units.

        Returns:
            Raw integer value for CAN frame bytes.
        """
        return (engineering - self._offset) / self._scale

    @property
    def scale(self) -> float:
        """The scale factor applied during conversion."""
        return self._scale

    @property
    def offset(self) -> float:
        """The offset added during forward conversion."""
        return self._offset


class Encoder:
    """Encode engineering values to CAN frame bytes.

    Handles conversion from human-readable values (e.g., RPM, temperature)
    to the raw byte representation used in CAN frames.

    Attributes:
        protocol: The protocol definition being used for encoding.

    Example:
        >>> encoder = Encoder(protocol)
        >>> data = encoder.encode_frame("0x360", {"RPM": 3500, "Throttle Position": 15.5})
    """

    def __init__(self, protocol: ProtocolDefinition) -> None:
        """Initialize encoder with protocol definition.

        Args:
            protocol: The protocol definition to use for encoding.
        """
        self._protocol = protocol
        self._converters: dict[str, ConversionParser] = {}

    def _get_converter(self, channel: ChannelDefinition) -> ConversionParser:
        """Get or create a converter for a channel."""
        if channel.name not in self._converters:
            self._converters[channel.name] = ConversionParser(channel.conversion)
        return self._converters[channel.name]

    def encode_channel_value(
        self,
        channel: ChannelDefinition,
        value: float,
    ) -> bytes:
        """Encode a single channel value to CAN frame bytes.

        Converts an engineering value to the raw byte representation
        that would appear in a CAN frame.

        Args:
            channel: Channel definition with byte positions and conversion formula.
            value: Engineering value to encode (in the channel's native units).

        Returns:
            Encoded bytes with length matching the channel's byte count.

        Raises:
            ValueError: If the byte count is unsupported (not 1, 2, or 4).
        """
        converter = self._get_converter(channel)
        raw = converter.reverse(value)

        # Round to integer
        raw_int = round(raw)

        # Determine byte count and format
        byte_count = len(channel.bytes)
        is_big_endian = self._protocol.protocol.endianness == "big"

        if channel.signed:
            if byte_count == 1:
                fmt = ">b" if is_big_endian else "<b"
            elif byte_count == 2:
                fmt = ">h" if is_big_endian else "<h"
            elif byte_count == 4:
                fmt = ">i" if is_big_endian else "<i"
            else:
                msg = f"Unsupported byte count: {byte_count}"
                raise ValueError(msg)
        else:
            if byte_count == 1:
                fmt = ">B" if is_big_endian else "<B"
            elif byte_count == 2:
                fmt = ">H" if is_big_endian else "<H"
            elif byte_count == 4:
                fmt = ">I" if is_big_endian else "<I"
            else:
                msg = f"Unsupported byte count: {byte_count}"
                raise ValueError(msg)

        # Clamp value to valid range
        if channel.signed:
            min_val = -(1 << (byte_count * 8 - 1))
            max_val = (1 << (byte_count * 8 - 1)) - 1
        else:
            min_val = 0
            max_val = (1 << (byte_count * 8)) - 1

        raw_int = max(min_val, min(max_val, raw_int))

        return struct.pack(fmt, raw_int)

    def encode_bit_field(
        self,
        bit_field: BitFieldDefinition,
        value: bool,
        current_frame: bytearray,
    ) -> None:
        """Encode a bit field value into the frame.

        Args:
            bit_field: Bit field definition
            value: Boolean value to set
            current_frame: Frame bytes to modify in place
        """
        if isinstance(bit_field.bits, BitPosition):
            byte_idx = bit_field.bits.byte
            bit_idx = bit_field.bits.bit
            if value:
                current_frame[byte_idx] |= 1 << bit_idx
            else:
                current_frame[byte_idx] &= ~(1 << bit_idx)
        elif isinstance(bit_field.bits, BitRange):
            # For bit ranges, we set all bits in the range based on value
            byte_idx = bit_field.bits.byte
            high = bit_field.bits.high_bit
            low = bit_field.bits.low_bit
            mask = ((1 << (high - low + 1)) - 1) << low
            if value:
                current_frame[byte_idx] |= mask
            else:
                current_frame[byte_idx] &= ~mask

    def encode_frame(
        self,
        frame_id: str | int,
        values: dict[str, float | bool],
    ) -> bytes:
        """Encode a complete CAN frame with multiple channel values.

        Creates an 8-byte CAN frame payload with the specified channel
        values encoded at their correct byte positions.

        Args:
            frame_id: CAN frame ID as hex string (e.g., "0x360") or integer.
            values: Dictionary mapping channel names to values. Missing
                channels will be zero-filled.

        Returns:
            8-byte CAN frame payload.

        Raises:
            ValueError: If the frame ID is unknown.
            TypeError: If a channel value has an incorrect type.
        """
        frame = self._protocol.get_frame(frame_id)
        if frame is None:
            msg = f"Unknown frame ID: {frame_id}"
            raise ValueError(msg)

        # Start with all zeros
        data = bytearray(8)

        for channel in frame.channels:
            if channel.name in values:
                value = values[channel.name]
                if isinstance(channel, BitFieldDefinition):
                    if not isinstance(value, bool):
                        value = bool(value)
                    self.encode_bit_field(channel, value, data)
                elif isinstance(channel, ChannelDefinition):
                    if not isinstance(value, (int, float)):
                        msg = f"Expected numeric value for {channel.name}, got {type(value)}"
                        raise TypeError(msg)
                    encoded = self.encode_channel_value(channel, float(value))
                    # Place bytes in correct positions
                    for i, byte_idx in enumerate(channel.bytes):
                        data[byte_idx] = encoded[i]

        return bytes(data)


class Decoder:
    """Decode CAN frame bytes to engineering values.

    Handles conversion from raw CAN frame bytes to human-readable
    engineering values (e.g., RPM, temperature in Kelvin).

    Attributes:
        protocol: The protocol definition being used for decoding.

    Example:
        >>> decoder = Decoder(protocol)
        >>> values = decoder.decode_frame("0x360", frame_bytes)
        >>> print(f"RPM: {values['RPM']}")
    """

    def __init__(self, protocol: ProtocolDefinition) -> None:
        """Initialize decoder with protocol definition.

        Args:
            protocol: The protocol definition to use for decoding.
        """
        self._protocol = protocol
        self._converters: dict[str, ConversionParser] = {}

    def _get_converter(self, channel: ChannelDefinition) -> ConversionParser:
        """Get or create a converter for a channel."""
        if channel.name not in self._converters:
            self._converters[channel.name] = ConversionParser(channel.conversion)
        return self._converters[channel.name]

    def decode_channel_value(
        self,
        channel: ChannelDefinition,
        data: bytes,
    ) -> float:
        """Decode a single channel value from frame bytes.

        Args:
            channel: Channel definition
            data: Full 8-byte frame data

        Returns:
            Decoded engineering value
        """
        # Extract relevant bytes
        byte_count = len(channel.bytes)
        raw_bytes = bytes(data[i] for i in channel.bytes)

        # Determine format
        is_big_endian = self._protocol.protocol.endianness == "big"

        if channel.signed:
            if byte_count == 1:
                fmt = ">b" if is_big_endian else "<b"
            elif byte_count == 2:
                fmt = ">h" if is_big_endian else "<h"
            elif byte_count == 4:
                fmt = ">i" if is_big_endian else "<i"
            else:
                msg = f"Unsupported byte count: {byte_count}"
                raise ValueError(msg)
        else:
            if byte_count == 1:
                fmt = ">B" if is_big_endian else "<B"
            elif byte_count == 2:
                fmt = ">H" if is_big_endian else "<H"
            elif byte_count == 4:
                fmt = ">I" if is_big_endian else "<I"
            else:
                msg = f"Unsupported byte count: {byte_count}"
                raise ValueError(msg)

        (raw_int,) = struct.unpack(fmt, raw_bytes)

        # Apply conversion
        converter = self._get_converter(channel)
        return converter.forward(float(raw_int))

    def decode_bit_field(
        self,
        bit_field: BitFieldDefinition,
        data: bytes,
    ) -> bool:
        """Decode a bit field value from frame bytes.

        Args:
            bit_field: Bit field definition
            data: Full 8-byte frame data

        Returns:
            Boolean value
        """
        if isinstance(bit_field.bits, BitPosition):
            byte_idx = bit_field.bits.byte
            bit_idx = bit_field.bits.bit
            return bool(data[byte_idx] & (1 << bit_idx))
        elif isinstance(bit_field.bits, BitRange):
            byte_idx = bit_field.bits.byte
            high = bit_field.bits.high_bit
            low = bit_field.bits.low_bit
            mask = ((1 << (high - low + 1)) - 1) << low
            return bool(data[byte_idx] & mask)
        return False

    def decode_frame(
        self,
        frame_id: str | int,
        data: bytes,
    ) -> dict[str, float | bool]:
        """Decode a complete CAN frame into channel values.

        Extracts all channel values from an 8-byte CAN frame payload,
        applying the appropriate conversions to get engineering units.

        Args:
            frame_id: CAN frame ID as hex string (e.g., "0x360") or integer.
            data: 8-byte CAN frame payload.

        Returns:
            Dictionary mapping channel names to decoded values. Numeric
            channels return floats, bit fields return booleans.

        Raises:
            ValueError: If the frame ID is unknown or data is not 8 bytes.
        """
        frame = self._protocol.get_frame(frame_id)
        if frame is None:
            msg = f"Unknown frame ID: {frame_id}"
            raise ValueError(msg)

        if len(data) != 8:
            msg = f"Expected 8 bytes, got {len(data)}"
            raise ValueError(msg)

        result: dict[str, float | bool] = {}

        for channel in frame.channels:
            if isinstance(channel, BitFieldDefinition):
                result[channel.name] = self.decode_bit_field(channel, data)
            elif isinstance(channel, ChannelDefinition):
                result[channel.name] = self.decode_channel_value(channel, data)

        return result


def get_channel_by_name(
    protocol: ProtocolDefinition,
    name: str,
) -> tuple[str, ChannelType] | None:
    """Find a channel by name in the protocol.

    Args:
        protocol: Protocol definition
        name: Channel name to find

    Returns:
        Tuple of (frame_id, channel) or None if not found
    """
    return protocol.get_channel(name)


def list_all_channels(protocol: ProtocolDefinition) -> list[tuple[str, ChannelType]]:
    """List all channels in the protocol.

    Args:
        protocol: Protocol definition

    Returns:
        List of (frame_id, channel) tuples
    """
    return protocol.all_channels()
