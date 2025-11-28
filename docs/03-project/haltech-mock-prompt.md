# haltech-mock

A Python library and CLI tool for simulating Haltech ECU CAN bus data. Useful for developing and testing dashboards, data loggers, and other devices that interface with Haltech engine management systems without requiring a running engine.

## Features

- **Full V2.35 Protocol Support**: All 40+ frames, 100+ channels
- **Realistic Data Generation**: Physics-based simulation with smooth transitions
- **Multiple Scenarios**: Pre-built test scenarios (idle, acceleration, warning conditions)
- **Configurable**: Custom scenarios via JSON
- **Flexible Output**: Virtual CAN (vcan), real CAN interfaces, or raw frame output
- **Python API**: Use as a library in your own projects
- **CLI Tool**: Quick testing from the command line

## Installation

```bash
pip install haltech-mock
```

Or from source:

```bash
git clone <repo-url> haltech-mock
cd haltech-mock
pip install -e ".[dev]"
```

### Dependencies

- **pydantic** (v2): Data validation and models
- **python-can**: CAN bus interface
- **typer**: CLI interface
- **rich**: Pretty terminal output

### System Dependencies

For virtual CAN support on Linux:

```bash
# Load vcan kernel module
sudo modprobe vcan

# Create virtual interface
sudo ip link add dev vcan0 type vcan
sudo ip link set up vcan0
```

## Quick Start

### CLI Usage

```bash
# Start idle simulation on vcan0
haltech-mock --interface vcan0 --scenario idle

# Simulate acceleration run
haltech-mock --interface vcan0 --scenario acceleration

# Trigger warning conditions
haltech-mock --interface vcan0 --scenario overheat

# Custom scenario file
haltech-mock --interface vcan0 --scenario-file my_scenario.json

# List available scenarios
haltech-mock --list-scenarios

# List all available channels
haltech-mock --list-channels

# Output raw frames to stdout (for piping)
haltech-mock --scenario idle --output stdout
```

### Python API

```python
from haltech_mock import HaltechSimulator, Scenario

# Create simulator
sim = HaltechSimulator(interface="vcan0")

# Use built-in scenario
sim.run_scenario("idle")

# Or control manually
sim.start()
sim.set_channel("RPM", 3500)
sim.set_channel("Coolant Temperature", 85, units="C")  # Auto-converts to Kelvin
sim.set_channel("Oil Pressure", 45, units="psi")       # Auto-converts to kPa
time.sleep(10)
sim.stop()
```

### Custom Scenarios

```python
from haltech_mock import HaltechSimulator, Scenario, Transition

# Define a custom scenario
scenario = Scenario(
    name="track_day",
    duration=60,  # seconds, or None for infinite
    stages=[
        {
            "name": "grid",
            "duration": 10,
            "channels": {
                "RPM": 850,
                "Coolant Temperature": {"value": 80, "units": "C"},
                "Oil Temperature": {"value": 90, "units": "C"},
                "Vehicle Speed": 0,
                "Gear": 0
            }
        },
        {
            "name": "launch",
            "duration": 5,
            "transitions": {
                "RPM": {"from": 850, "to": 7000, "curve": "exponential"},
                "Vehicle Speed": {"from": 0, "to": 100, "curve": "linear"},
                "Gear": {"sequence": [1, 2, 3], "interval": 1.5}
            }
        },
        {
            "name": "cruise",
            "duration": 45,
            "channels": {
                "RPM": {"range": [3000, 3500], "variation": "sine", "period": 5},
                "Vehicle Speed": {"range": [95, 105], "variation": "noise"}
            }
        }
    ]
)

sim = HaltechSimulator(interface="vcan0")
sim.run_scenario(scenario)
```

## Built-in Scenarios

### `idle`
Warm engine at idle. Stable RPM around 850, normal operating temperatures.

### `cold_start`
Engine starting from cold. Temperatures rise from ambient (~20°C) to operating (~90°C) over 5 minutes. RPM starts high (1200) and settles to idle.

### `acceleration`
Hard acceleration through gears. RPM sweeps 2000→7000, gear changes 1→5, vehicle speed increases.

### `crawling`
Rock crawling simulation. Low RPM (1200-2500), slow wheel speeds, high load indicators.

### `overheat`
Overheating condition. Coolant temp rises past warning (105°C) to critical (115°C). Triggers warning flags.

### `low_oil_pressure`
Low oil pressure warning. Oil pressure drops below safe threshold at elevated RPM.

### `full_cycle`
Cycles through multiple scenarios: cold start → idle → acceleration → cruise → idle.

## Protocol Reference

The library includes a complete JSON definition of the Haltech CAN V2.35 protocol:

```python
from haltech_mock import protocol

# Get all frame definitions
frames = protocol.frames

# Get specific channel info
channel = protocol.get_channel("RPM")
print(channel.frame_id)      # 0x360
print(channel.bytes)         # [0, 1]
print(channel.units)         # "RPM"
print(channel.conversion)    # "x"

# Encode a value to CAN bytes
raw_bytes = protocol.encode_channel("RPM", 3500)

# Decode CAN frame
values = protocol.decode_frame(0x360, bytes([0x0D, 0xAC, 0x03, 0xE8, ...]))
print(values["RPM"])  # 3500
```

## Architecture

```
haltech_mock/
├── __init__.py
├── models/
│   ├── __init__.py
│   ├── protocol.py      # Pydantic models for CAN protocol definition
│   ├── channel.py       # Channel, Frame, Conversion models
│   ├── scenario.py      # Scenario, Stage, Transition models
│   └── engine_state.py  # Engine state model
├── protocol.py          # Protocol loading & encoding/decoding
├── simulator.py         # Main simulator class
├── scenario_runner.py   # Scenario execution engine
├── engine_model.py      # Physics-based engine simulation
├── can_interface.py     # CAN bus abstraction (vcan, socketcan, stdout)
├── cli.py               # Command-line interface (using Typer)
│
├── scenarios/           # Built-in scenario JSON files
│   ├── idle.json
│   ├── cold_start.json
│   ├── acceleration.json
│   ├── crawling.json
│   ├── overheat.json
│   └── low_oil_pressure.json
│
└── data/
    └── haltech-can-protocol-v2.35.json   # Protocol definition
```

## Pydantic Models

The library uses Pydantic v2 for all data structures, providing validation, serialization, and excellent IDE support.

### Protocol Models

```python
from pydantic import BaseModel, Field
from typing import Literal
from enum import Enum

class ChannelDefinition(BaseModel):
    """Definition of a single data channel within a CAN frame."""
    name: str
    bytes: list[int] = Field(..., min_length=1, max_length=4)
    signed: bool = False
    units: str
    conversion: str  # Expression like "x / 10" or "(x / 10) - 101.3"
    description: str = ""
    enum_values: dict[str, str] | None = None

class BitFieldDefinition(BaseModel):
    """Definition of a bit-packed field within a CAN frame."""
    name: str
    byte: int
    bit: int
    units: Literal["bool"] = "bool"
    description: str = ""

class FrameDefinition(BaseModel):
    """Definition of a CAN frame containing multiple channels."""
    name: str
    rate_hz: int = Field(..., ge=1, le=100)
    channels: list[ChannelDefinition | BitFieldDefinition] = []

class ProtocolDefinition(BaseModel):
    """Complete protocol definition."""
    name: str
    version: str
    bus_speed_bps: int = 1_000_000
    id_bits: Literal[11, 29] = 11
    endianness: Literal["big", "little"] = "big"
    notes: list[str] = []
    frames: dict[str, FrameDefinition]  # Keyed by hex frame ID "0x360"
    unit_conversions: dict[str, str] = {}
    typical_ranges: dict[str, dict] = {}
```

### Scenario Models

```python
from pydantic import BaseModel, Field, field_validator
from typing import Literal

class ChannelValue(BaseModel):
    """A static or dynamic channel value."""
    value: float | None = None
    units: str | None = None  # For auto-conversion
    range: tuple[float, float] | None = None  # For variation
    variation: Literal["none", "sine", "noise", "random_walk"] = "none"
    period: float = 1.0  # For sine variation

class Transition(BaseModel):
    """Defines how a value changes over time."""
    from_value: float = Field(..., alias="from")
    to_value: float = Field(..., alias="to")
    curve: Literal["linear", "exponential", "ease_in", "ease_out", "ease_in_out"] = "linear"
    
    class Config:
        populate_by_name = True

class GearSequence(BaseModel):
    """Gear change sequence."""
    sequence: list[int]
    interval: float  # Seconds between shifts

class Stage(BaseModel):
    """A single stage within a scenario."""
    name: str
    duration: float  # Seconds
    channels: dict[str, float | ChannelValue] = {}
    transitions: dict[str, Transition | GearSequence] = {}
    
    @field_validator("channels", mode="before")
    @classmethod
    def normalize_channels(cls, v):
        """Allow simple float values or full ChannelValue objects."""
        result = {}
        for key, val in v.items():
            if isinstance(val, (int, float)):
                result[key] = ChannelValue(value=val)
            elif isinstance(val, dict):
                result[key] = ChannelValue(**val)
            else:
                result[key] = val
        return result

class Scenario(BaseModel):
    """Complete scenario definition."""
    name: str
    description: str = ""
    duration: float | None = None  # None = infinite
    loop: bool = False
    stages: list[Stage]
    
    @classmethod
    def from_json_file(cls, path: str) -> "Scenario":
        """Load scenario from JSON file."""
        import json
        with open(path) as f:
            return cls.model_validate(json.load(f))
```

### Engine State Model

```python
from pydantic import BaseModel, Field
from datetime import datetime

class EngineState(BaseModel):
    """Current state of the simulated engine."""
    timestamp: datetime = Field(default_factory=datetime.now)
    
    # Core
    rpm: float = Field(850, ge=0, le=15000)
    throttle_position: float = Field(0, ge=0, le=100)  # %
    
    # Temperatures (Kelvin internally)
    coolant_temp_k: float = Field(293, ge=200, le=500)
    oil_temp_k: float = Field(293, ge=200, le=500)
    air_temp_k: float = Field(293, ge=200, le=400)
    fuel_temp_k: float = Field(293, ge=200, le=400)
    
    # Pressures (kPa internally)
    oil_pressure_kpa: float = Field(350, ge=0, le=1000)
    fuel_pressure_kpa: float = Field(350, ge=0, le=1000)
    manifold_pressure_kpa: float = Field(101.3, ge=0, le=500)
    
    # Drivetrain
    gear: int = Field(0, ge=-1, le=8)  # -1 = reverse, 0 = neutral
    vehicle_speed_kmh: float = Field(0, ge=0, le=400)
    
    # Electrical
    battery_voltage: float = Field(14.2, ge=0, le=20)
    
    # Status flags
    check_engine: bool = False
    oil_pressure_warning: bool = False
    coolant_temp_warning: bool = False
    
    # Convenience properties with unit conversion
    @property
    def coolant_temp_c(self) -> float:
        return self.coolant_temp_k - 273.15
    
    @property
    def oil_temp_c(self) -> float:
        return self.oil_temp_k - 273.15
    
    @property
    def oil_pressure_psi(self) -> float:
        return self.oil_pressure_kpa * 0.145038
    
    class Config:
        # Allow setting via aliases like coolant_temp_c
        populate_by_name = True
```

## API Reference

### HaltechSimulator

```python
class HaltechSimulator:
    def __init__(
        self,
        interface: str = "vcan0",      # CAN interface name
        bitrate: int = 1000000,        # Bus speed (1 Mbit default)
        protocol_version: str = "2.35" # Protocol version
    )
    
    def start(self) -> None:
        """Start the simulator, begin sending frames."""
    
    def stop(self) -> None:
        """Stop the simulator."""
    
    def set_channel(
        self,
        channel: str,                  # Channel name (e.g., "RPM")
        value: float,                  # Value to set
        units: str = None              # Optional units for auto-conversion
    ) -> None:
        """Set a channel value. Updates on next frame transmission."""
    
    def get_channel(self, channel: str) -> float:
        """Get current channel value."""
    
    def run_scenario(
        self,
        scenario: Union[str, Scenario], # Scenario name or object
        loop: bool = False              # Loop scenario indefinitely
    ) -> None:
        """Run a scenario (blocking)."""
    
    def run_scenario_async(
        self,
        scenario: Union[str, Scenario],
        loop: bool = False
    ) -> asyncio.Task:
        """Run a scenario asynchronously."""
```

### Protocol Module

```python
from haltech_mock import protocol
from haltech_mock.models.protocol import ProtocolDefinition, ChannelDefinition

# Load protocol (returns Pydantic model)
proto: ProtocolDefinition = protocol.load()

# Get all frame definitions
for frame_id, frame in proto.frames.items():
    print(f"{frame_id}: {frame.name} @ {frame.rate_hz}Hz")

# Get specific channel info
channel: ChannelDefinition = protocol.get_channel("RPM")
print(channel.model_dump_json(indent=2))

# Encode a value to CAN bytes
raw = protocol.encode_value("RPM", 3500)  # Returns bytes

# Encode complete frame
frame_data = protocol.encode_frame("0x360", {
    "RPM": 3500,
    "Manifold Pressure": 101.3,
    "Throttle Position": 15.5,
    "Coolant Pressure": 150
})

# Decode frame
values = protocol.decode_frame("0x360", frame_bytes)
print(values)  # {"RPM": 3500, "Manifold Pressure": 101.3, ...}

# List all channels with full metadata
for channel in protocol.all_channels():
    print(f"{channel.name}: {channel.units} - {channel.description}")
```

## CAN Frame Timing

The simulator respects proper frame timing from the V2.35 spec:

| Rate | Frames |
|------|--------|
| 50 Hz | 0x360, 0x361, 0x362, 0x3E5, 0x3EA, 0x3EB, 0x3EC, 0x3ED, 0x471 |
| 20 Hz | 0x363, 0x368, 0x369, 0x36A, 0x36B, 0x36C, 0x36D, 0x36E, 0x36F, 0x370, 0x3E6, 0x3E7, 0x3E8, 0x3E9, 0x3EE, 0x3EF, 0x470, 0x472 |
| 10 Hz | 0x371, 0x372, 0x373, 0x374, 0x375, 0x376 |
| 5 Hz | 0x3E0, 0x3E1, 0x3E2, 0x3E3, 0x3E4 |

## Engine Model

For realistic data generation, the library includes a simple physics-based engine model:

```python
from haltech_mock.engine_model import EngineModel

engine = EngineModel(
    idle_rpm=850,
    redline=7000,
    thermal_mass=50,        # Affects warm-up rate
    oil_pressure_curve=[(800, 25), (3000, 55), (7000, 70)]  # RPM -> PSI
)

# Model responds to throttle input
engine.set_throttle(0.5)    # 50% throttle
engine.update(dt=0.02)      # 20ms timestep

print(engine.rpm)
print(engine.coolant_temp)
print(engine.oil_pressure)
```

The engine model handles:
- RPM response to throttle (with inertia)
- Temperature rise/fall based on load
- Oil pressure as function of RPM
- Realistic idle fluctuation
- Gear ratio effects on acceleration

## Testing Your Dashboard

Example workflow for testing a custom dashboard:

```bash
# Terminal 1: Start the mock
haltech-mock --interface vcan0 --scenario full_cycle

# Terminal 2: Monitor raw CAN traffic
candump vcan0

# Terminal 3: Run your dashboard application
./my-dashboard --can-interface vcan0
```

Or in Python tests:

```python
import pytest
from haltech_mock import HaltechSimulator

@pytest.fixture
def simulator():
    sim = HaltechSimulator(interface="vcan0")
    sim.start()
    yield sim
    sim.stop()

def test_rpm_display(simulator, my_dashboard):
    simulator.set_channel("RPM", 3500)
    time.sleep(0.1)  # Allow frame to transmit
    assert my_dashboard.displayed_rpm == 3500

def test_overheat_warning(simulator, my_dashboard):
    simulator.set_channel("Coolant Temperature", 120, units="C")
    time.sleep(0.1)
    assert my_dashboard.warning_active("coolant")
```

## Contributing

Contributions welcome! Areas of interest:
- Additional test scenarios
- Improved engine model fidelity
- Support for other Haltech protocol versions
- GUI for scenario creation

## License

MIT License

## Related Projects

- **/dev/dash**: Modular automotive dashboard framework (uses this library for Haltech testing)
- **python-can**: CAN bus library this project builds on
- **cantools**: DBC file handling (potential future integration)
