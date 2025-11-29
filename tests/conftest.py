"""Pytest configuration and shared fixtures."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

if TYPE_CHECKING:
    from haltech_mock.interfaces.stdout import CaptureInterface as CaptureInterfaceType
    from haltech_mock.models.protocol import ProtocolDefinition


@pytest.fixture
def protocol_json_path() -> Path:
    """Path to the protocol JSON file."""
    return Path(__file__).parent.parent / "src/haltech_mock/data/haltech-can-protocol-v2.35.json"


@pytest.fixture
def protocol_json(protocol_json_path: Path) -> dict[str, object]:
    """Load the protocol JSON as a dict."""
    import json

    with protocol_json_path.open() as f:
        data: dict[str, object] = json.load(f)
    return data


@pytest.fixture
def protocol(protocol_json_path: Path) -> ProtocolDefinition:
    """Load the protocol definition."""
    from haltech_mock.protocol import load_protocol

    return load_protocol(protocol_json_path)


@pytest.fixture
def cli_runner() -> CliRunner:
    """Typer CLI test runner for testing commands."""
    return CliRunner()


@pytest.fixture
def capture_interface() -> CaptureInterfaceType:
    """CAN interface that records all frames for verification."""
    from haltech_mock.interfaces.stdout import CaptureInterface

    return CaptureInterface()
