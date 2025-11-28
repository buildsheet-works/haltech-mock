"""Protocol encoders and decoders for Haltech CAN devices.

This package contains protocol implementations for various Haltech devices:
- ECU: Standard Haltech ECU broadcast protocol (via parent module)
- PD16: Power Distribution Module with multiplexed bidirectional communication

Example:
    Using the PD16 protocol encoder::

        from haltech_mock.protocols.pd16 import PD16Protocol, DeviceID

        protocol = PD16Protocol(device_id=DeviceID.A)
        can_id, data = protocol.encode_output_status_25a(
            index=0,
            state=output_state,
        )
"""

from __future__ import annotations

from haltech_mock.protocols.pd16 import (
    DecodedAVIConfig,
    DecodedOutputConfig8A,
    DecodedOutputConfig25A,
    DecodedOutputConfigHBO,
    DecodedOutputControl,
    DecodedSPIConfig,
    DecodedSystemConfig,
    DeviceID,
    FrameType,
    PD16Protocol,
)

__all__ = [
    "DecodedAVIConfig",
    "DecodedOutputConfig8A",
    "DecodedOutputConfig25A",
    "DecodedOutputConfigHBO",
    "DecodedOutputControl",
    "DecodedSPIConfig",
    "DecodedSystemConfig",
    "DeviceID",
    "FrameType",
    "PD16Protocol",
]
