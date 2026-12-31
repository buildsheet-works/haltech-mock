# Contributing to haltech-mock

Thank you for your interest in contributing to haltech-mock! This document provides guidelines and information for contributors.

## Development Setup

### Prerequisites

- Python 3.11 or higher
- Git

### Local Development

```bash
# Clone the repository
git clone https://github.com/buildsheet-works/haltech-mock.git
cd haltech-mock

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install in development mode with all dependencies
pip install -e ".[dev]"
```

## Code Quality Requirements

All contributions must meet these quality standards:

### 1. Type Checking (mypy strict)

All code must pass `mypy --strict`:

```bash
mypy --strict src/
```

Requirements:
- Complete type annotations on all functions
- No implicit `Any` types
- Use `from __future__ import annotations` for forward references
- Prefer `X | None` over `Optional[X]`

### 2. Linting (Ruff)

All code must pass Ruff checks:

```bash
# Check for issues
ruff check src/ tests/

# Check formatting
ruff format --check src/ tests/

# Auto-fix issues
ruff check --fix src/ tests/
ruff format src/ tests/
```

### 3. Testing (pytest)

All new functionality requires tests:

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=src/haltech_mock
```

Requirements:
- Tests should be defensive and uncover potential issues
- Use `hypothesis` for property-based testing when appropriate
- Focus on edge cases and error handling

### 4. Documentation (Google-style Docstrings)

All public APIs must have docstrings following the Google Python Style Guide:

```python
def encode_channel_value(
    self,
    channel: ChannelDefinition,
    value: float,
) -> bytes:
    """Encode a single channel value to CAN frame bytes.

    Args:
        channel: Channel definition containing byte positions and conversion.
        value: Engineering value to encode.

    Returns:
        Encoded bytes with length matching the channel's byte count.

    Raises:
        ValueError: If the value is outside the encodable range.
    """
```

## Making Changes

### 1. Create a Branch

```bash
git checkout -b feature/your-feature-name
```

### 2. Make Your Changes

Follow the code quality requirements above.

### 3. Run All Checks

Before submitting, run the full check suite:

```bash
# Format code
ruff format src/ tests/

# Fix lint issues
ruff check --fix src/ tests/

# Type check
mypy --strict src/

# Run tests
pytest tests/ -v
```

All checks must pass.

### 4. Commit Your Changes

Write clear, concise commit messages:

```bash
git commit -m "Add support for custom scenario loading from JSON"
```

### 5. Submit a Pull Request

Push your branch and open a pull request on GitHub.

## Project Structure

```
haltech-mock/
├── src/haltech_mock/
│   ├── __init__.py           # Package exports
│   ├── cli.py                # CLI commands (Typer)
│   ├── protocol.py           # Encoding/decoding logic
│   ├── simulator.py          # Main simulator class
│   ├── scenario.py           # Scenario runner
│   ├── physics.py            # Physics-based simulation
│   ├── interfaces/           # CAN interface implementations
│   │   ├── base.py           # CANInterface protocol
│   │   ├── stdout.py         # stdout/null/capture interfaces
│   │   └── socketcan.py      # SocketCAN interface
│   ├── models/               # Pydantic data models
│   ├── simulators/           # Device-specific simulators
│   │   └── pd16.py           # PD16 Power Distribution Module
│   ├── protocols/            # Device-specific protocols
│   │   └── pd16.py           # PD16 protocol definitions
│   ├── scenarios/            # Built-in scenario definitions
│   └── data/                 # Protocol JSON files
├── tests/                    # Test files
│   ├── conftest.py           # Shared fixtures
│   ├── interfaces/           # Interface tests
│   ├── simulators/           # Simulator tests
│   └── ...
└── docs/                     # Additional documentation
```

## SOLID Principles

All code should follow SOLID principles:

1. **Single Responsibility**: Each class/module has one reason to change
2. **Open/Closed**: Open for extension, closed for modification
3. **Liskov Substitution**: Subtypes must be substitutable for base types
4. **Interface Segregation**: Prefer small, focused interfaces
5. **Dependency Inversion**: Depend on abstractions, not concretions

## Common Patterns

### Creating Pydantic Models

```python
from pydantic import BaseModel, Field

class Example(BaseModel):
    value: float = Field(..., ge=0, description="Must be non-negative")
    model_config = {"frozen": True}  # Prefer immutable models
```

### Protocol/Interface Pattern

```python
from typing import Protocol

class CANInterface(Protocol):
    def send(self, frame_id: int, data: bytes) -> None: ...
    def close(self) -> None: ...
```

### Dependency Injection

```python
class Simulator:
    def __init__(
        self,
        interface: CANInterface,
        protocol: ProtocolDefinition,
    ) -> None:
        self._interface = interface
        self._protocol = protocol
```

## Adding New Features

### New Scenarios

1. Create scenario in `src/haltech_mock/scenarios/`
2. Add factory function (e.g., `create_my_scenario()`)
3. Export from `__init__.py`
4. Add CLI support if needed
5. Add tests

### New Interfaces

1. Implement the `CANInterface` protocol
2. Add to `src/haltech_mock/interfaces/`
3. Export from `interfaces/__init__.py`
4. Add tests

### New Protocol Channels

1. Update the protocol JSON in `src/haltech_mock/data/`
2. Add channel mapping in `simulator.py`
3. Update documentation

## Reporting Issues

When reporting issues, please include:

1. Python version
2. Operating system
3. Steps to reproduce
4. Expected behavior
5. Actual behavior
6. Any error messages

## Questions?

Open an issue on GitHub or reach out to the maintainers.

Thank you for contributing!
