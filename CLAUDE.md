# haltech-mock Development Guidelines

## Project Overview

A Python library and CLI tool for simulating Haltech ECU CAN bus data. Used for testing dashboards, data loggers, and other devices without a running engine.

## Code Quality Requirements

### SOLID Principles

All code must follow SOLID principles:

1. **Single Responsibility Principle (SRP)**: Each class/module should have one reason to change
   - Models define data structures only
   - Protocol module handles encoding/decoding only
   - Simulator orchestrates but delegates to specialized components
   - Scenario runner manages scenario execution only

2. **Open/Closed Principle (OCP)**: Open for extension, closed for modification
   - Use abstract base classes for interfaces (e.g., `CANInterface`, `DataGenerator`)
   - New scenarios should be addable without modifying core code
   - New output formats via interface implementations, not conditionals

3. **Liskov Substitution Principle (LSP)**: Subtypes must be substitutable for base types
   - All CAN interfaces must fully implement the `CANInterface` protocol
   - Custom scenarios must behave like built-in scenarios

4. **Interface Segregation Principle (ISP)**: Prefer small, focused interfaces
   - Separate read vs write CAN interfaces if needed
   - Don't force implementers to depend on methods they don't use

5. **Dependency Inversion Principle (DIP)**: Depend on abstractions, not concretions
   - Inject dependencies (interfaces, protocol loaders) via constructors
   - Use Protocol classes (typing.Protocol) for duck typing

### Type Checking (mypy strict)

All code must pass `mypy --strict`. This means:

- All functions must have complete type annotations
- No implicit `Any` types allowed
- No untyped function definitions
- Use `from __future__ import annotations` for forward references
- Prefer `X | None` over `Optional[X]`

Before committing, run:

```bash
mypy --strict src/
```

### Linting (Ruff)

All code must pass Ruff with the project configuration. Run:

```bash
ruff check src/ tests/
ruff format --check src/ tests/
```

To auto-fix:

```bash
ruff check --fix src/ tests/
ruff format src/ tests/
```

### Testing (pytest + hypothesis)

- All new functionality requires tests
- Aim for >90% coverage on core modules
- Use **hypothesis** for property-based testing, especially for:
  - Protocol encoding/decoding roundtrips (encode -> decode = original)
  - Conversion formula inverses
  - Edge cases in value ranges
- Run tests with: `pytest tests/ -v`

### Documentation (Google-style Docstrings)

All public modules, classes, functions, and methods must have docstrings following [Google Python Style Guide](https://google.github.io/styleguide/pyguide.html#38-comments-and-docstrings).

#### Module Docstrings

```python
"""Brief one-line description of the module.

Extended description if needed. Explain the purpose and main contents
of this module.

Example:
    Basic usage example if helpful::

        from haltech_mock import HaltechSimulator
        sim = HaltechSimulator(interface="vcan0")
"""
```

#### Function/Method Docstrings

```python
def encode_channel_value(
    self,
    channel: ChannelDefinition,
    value: float,
) -> bytes:
    """Encode a single channel value to CAN frame bytes.

    Converts an engineering value (e.g., RPM, temperature) to the raw
    bytes that would appear in a CAN frame according to the protocol.

    Args:
        channel: Channel definition containing byte positions and conversion.
        value: Engineering value to encode (in the channel's native units).

    Returns:
        Encoded bytes with length matching the channel's byte count.

    Raises:
        ValueError: If the value is outside the encodable range.

    Example:
        >>> encoder.encode_channel_value(rpm_channel, 3500)
        b'\\x0d\\xac'
    """
```

#### Class Docstrings

```python
class HaltechSimulator:
    """Main simulator for generating Haltech CAN bus data.

    Orchestrates the generation and transmission of CAN frames that
    simulate a Haltech ECU. Supports both manual channel control and
    automated scenario playback.

    Attributes:
        interface: The CAN interface being used for transmission.
        protocol: The protocol definition being simulated.
        is_running: Whether the simulator is currently active.

    Example:
        >>> sim = HaltechSimulator(interface="vcan0")
        >>> sim.set_channel("RPM", 3500)
        >>> sim.start()
    """
```

#### Docstring Requirements

- **All public APIs must have docstrings** - classes, functions, methods, modules
- **Private methods** (prefixed with `_`) - docstrings recommended but optional
- **Args section**: Document all parameters with type and description
- **Returns section**: Document return value with type and description
- **Raises section**: Document all exceptions that may be raised
- **Example section**: Include for complex or non-obvious usage

## File Structure Conventions

- Models in `src/haltech_mock/models/` - Pydantic models only
- Business logic in `src/haltech_mock/` - separate from models
- Tests mirror source structure in `tests/`
- Scenarios as JSON in `src/haltech_mock/scenarios/`

## Commit Requirements

Before committing:

1. `ruff check --fix src/ tests/`
2. `ruff format src/ tests/`
3. `mypy --strict src/`
4. `pytest tests/`

All checks must pass before code is considered complete.

## Dependencies

- Python 3.11+
- pydantic v2 for data validation
- python-can for CAN bus interface
- typer for CLI
- rich for terminal output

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

## Build & Run Commands

```bash
# Install in development mode
pip install -e ".[dev]"

# Run all checks
ruff check --fix src/ tests/ && ruff format src/ tests/ && mypy --strict src/ && pytest tests/ -v

# Run the CLI
haltech-mock --help

# Run specific scenario
haltech-mock --interface vcan0 --scenario idle
```
