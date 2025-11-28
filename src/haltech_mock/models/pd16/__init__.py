"""PD16 Power Distribution Module models.

This package contains Pydantic models for the Haltech PD16
Power Distribution Module, including enums, state, and configuration.

Example:
    Basic usage::

        from haltech_mock.models.pd16 import PD16State, MuxType, PinState

        state = PD16State()
        print(state.outputs_25a[0].duty_cycle)
"""

from __future__ import annotations

from haltech_mock.models.pd16.config import (
    AVIInputConfig,
    HalfBridgeConfig,
    Output8AConfig,
    Output25AConfig,
    OutputControl,
    SPIInputConfig,
    SystemConfig,
)
from haltech_mock.models.pd16.enums import (
    ActiveState,
    AVIPullup,
    DeviceStatus,
    DriveType8A,
    DriveType25A,
    DriveTypeHBO,
    MuxType,
    PinState,
    RetryCount,
    SafeState,
    SPIEdge,
    TemperatureStatus,
)
from haltech_mock.models.pd16.state import (
    AVIInputState,
    HalfBridgeState,
    Output8AState,
    Output25AState,
    PD16DeviceInfo,
    PD16Diagnostics,
    PD16State,
    SPIInputState,
)

__all__ = [
    "AVIInputConfig",
    "AVIInputState",
    "AVIPullup",
    "ActiveState",
    "DeviceStatus",
    "DriveType8A",
    "DriveType25A",
    "DriveTypeHBO",
    "HalfBridgeConfig",
    "HalfBridgeState",
    "MuxType",
    "Output8AConfig",
    "Output8AState",
    "Output25AConfig",
    "Output25AState",
    "OutputControl",
    "PD16DeviceInfo",
    "PD16Diagnostics",
    "PD16State",
    "PinState",
    "RetryCount",
    "SPIEdge",
    "SPIInputConfig",
    "SPIInputState",
    "SafeState",
    "SystemConfig",
    "TemperatureStatus",
]
