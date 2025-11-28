# PD16 Support Implementation Plan for haltech-mock

## Overview

This document outlines the plan to add Haltech PD16 Power Distribution Module simulation support to the `haltech-mock` library. The PD16 protocol is significantly more complex than the ECU broadcast protocol due to its multiplexed message structure.

## Reference Documents

- Protocol specification: `haltech-pd16-can-protocol.json`
- Original PDF: `haltech-can-pd-16-protocol.pdf`
- Existing ECU protocol: `haltech-can-protocol-v2.35.json`

## Key Differences from ECU Protocol

| Aspect | ECU Protocol | PD16 Protocol |
|--------|--------------|---------------|
| Message structure | Fixed channels per CAN ID | Multiplexed - byte 0 identifies payload type |
| Direction | ECU broadcasts (TX only) | Bidirectional (ECU→PD16 commands, PD16→ECU status) |
| Device count | Single ECU | Up to 4 PD16s (A, B, C, D) |
| CAN ID range | 0x360-0x472 | 0x6D0-0x6FE (per device) |
| Complexity | Simple decode | Mux ID parsing + variant handling |

## Architecture Decisions

### 1. Separate Protocol Adapter

Create a new `PD16ProtocolAdapter` rather than extending the existing `HaltechProtocolAdapter`:

```
src/haltech_mock/
├── protocols/
│   ├── ecu.py          # Existing ECU protocol
│   └── pd16.py         # New PD16 protocol
├── models/
│   ├── ecu.py          # Existing ECU models
│   └── pd16.py         # New PD16 models
└── simulators/
    ├── ecu.py          # Existing ECU simulator
    └── pd16.py         # New PD16 simulator
```

**Rationale:** The protocols are fundamentally different (fixed vs multiplexed), and users may want to simulate just ECU, just PD16, or both.

### 2. Multiplexing Support

Add a new abstraction for multiplexed messages:

```python
class MuxMessage(BaseModel):
    """A multiplexed CAN message where byte 0 identifies the payload variant."""
    
    mux_type: int = Field(..., ge=0, le=7, description="Bits 7-5 of byte 0")
    mux_index: int = Field(..., ge=0, le=15, description="Bits 3-0 of byte 0")
    
    @property
    def mux_id(self) -> int:
        """Combined mux ID as it appears in byte 0."""
        return (self.mux_type << 5) | self.mux_index
```

### 3. Device Addressing

Support multiple PD16 devices with configurable base addresses:

```python
class PD16Device(BaseModel):
    """Configuration for a single PD16 device."""
    
    device_id: Literal["A", "B", "C", "D"]
    base_can_id: int  # 0x6D0, 0x6D8, 0x6E0, or 0x6E8
    serial_number: str = Field(default="000000000000")
    firmware_version: tuple[int, int, int, int] = (1, 0, 0, 0)
```

## Implementation Phases

### Phase 1: Models (Pydantic)

Create strongly-typed models for all PD16 data structures:

```python
# src/haltech_mock/models/pd16.py

class OutputState(BaseModel):
    """State of a single PD16 output."""
    
    duty_cycle: float = Field(default=0.0, ge=0, le=100, description="Output duty cycle %")
    frequency: int = Field(default=0, ge=0, le=1000, description="Output frequency Hz")
    voltage: float = Field(default=0.0, ge=0, description="Measured voltage V")
    current: float = Field(default=0.0, ge=0, description="Measured current A")
    load: float = Field(default=0.0, ge=0, le=100, description="Load percentage")
    pin_state: PinState = Field(default=PinState.OPERATIONAL)
    retry_count: int = Field(default=0, ge=0, le=31)

class PD16State(BaseModel):
    """Complete state of a PD16 device."""
    
    # Outputs
    outputs_25a: list[OutputState] = Field(default_factory=lambda: [OutputState() for _ in range(4)])
    outputs_8a: list[OutputState] = Field(default_factory=lambda: [OutputState() for _ in range(10)])
    outputs_hbo: list[OutputState] = Field(default_factory=lambda: [OutputState() for _ in range(2)])
    
    # Inputs
    inputs_spi: list[SPIInputState] = Field(default_factory=lambda: [SPIInputState() for _ in range(4)])
    inputs_avi: list[AVIInputState] = Field(default_factory=lambda: [AVIInputState() for _ in range(4)])
    
    # Diagnostics
    battery_voltage: float = Field(default=13.8)
    main_rail_voltage: float = Field(default=13.8)
    total_current_draw: float = Field(default=0.0)
    cpu_temperature: int = Field(default=45)
    on_time_seconds: int = Field(default=0)
    ignition_switch: bool = Field(default=True)
    
    # Device info
    device_status: DeviceStatus = Field(default=DeviceStatus.IN_FIRMWARE)
    firmware_version: FirmwareVersion = Field(default_factory=FirmwareVersion)
    serial_number: str = Field(default="000000000000")
```

**Tasks:**
- [ ] Define all enums (PinState, DeviceStatus, DriveType, SafeState, etc.)
- [ ] Create OutputState model for 25A/8A/HBO outputs
- [ ] Create InputState models for SPI/AVI inputs
- [ ] Create DiagnosticsState model
- [ ] Create top-level PD16State model
- [ ] Add Pydantic validators for all constraints
- [ ] Add unit conversion properties (raw ↔ engineering units)

### Phase 2: Protocol Encoding/Decoding

Implement the multiplexed message encoding and decoding:

```python
# src/haltech_mock/protocols/pd16.py

class PD16Protocol:
    """Encoder/decoder for PD16 CAN messages."""
    
    def __init__(self, device_id: str = "A"):
        self.device_id = device_id
        self.base_id = {"A": 0x6D0, "B": 0x6D8, "C": 0x6E0, "D": 0x6E8}[device_id]
    
    def encode_output_status(self, output_type: str, index: int, state: OutputState) -> CANFrame:
        """Encode output status for TX to ECU (base+4)."""
        mux_type = {"25A": 0, "8A": 1, "HBO": 2}[output_type]
        mux_id = (mux_type << 5) | index
        # ... encode remaining bytes
        return CANFrame(id=self.base_id + 4, data=payload)
    
    def decode_output_control(self, frame: CANFrame) -> tuple[str, int, float, int]:
        """Decode output control command from ECU (base+0)."""
        mux_id = frame.data[0]
        mux_type = (mux_id >> 5) & 0x07
        mux_index = mux_id & 0x0F
        # ... decode duty cycle and frequency
        return output_type, mux_index, duty_cycle, frequency
```

**Tasks:**
- [ ] Implement mux ID encoding/decoding helper
- [ ] Implement output control frame decoder (ECU→PD16)
- [ ] Implement output config frame decoder (ECU→PD16)
- [ ] Implement input status frame encoder (PD16→ECU)
- [ ] Implement output status frame encoder (PD16→ECU)
- [ ] Implement device status frame encoder (PD16→ECU)
- [ ] Implement diagnostics frame encoder (all 6 mux variants)
- [ ] Implement ID swap command handling
- [ ] Implement reset command handling
- [ ] Add comprehensive unit tests with hypothesis

### Phase 3: Simulator

Create the PD16 simulator that maintains state and generates realistic traffic:

```python
# src/haltech_mock/simulators/pd16.py

class PD16Simulator:
    """Simulates a Haltech PD16 Power Distribution Module."""
    
    def __init__(
        self,
        interface: CANInterface,
        device_id: str = "A",
        initial_state: PD16State | None = None,
    ):
        self.protocol = PD16Protocol(device_id)
        self.state = initial_state or PD16State()
        self._running = False
        self._tasks: list[asyncio.Task] = []
    
    async def start(self) -> None:
        """Start the simulator - begins transmitting status frames."""
        self._running = True
        self._tasks = [
            asyncio.create_task(self._tx_input_status_loop()),    # 20Hz
            asyncio.create_task(self._tx_output_status_loop()),   # 5Hz
            asyncio.create_task(self._tx_device_status_loop()),   # 2Hz
            asyncio.create_task(self._tx_diagnostics_loop()),     # 2Hz
            asyncio.create_task(self._rx_command_loop()),         # Handle incoming
        ]
    
    async def _rx_command_loop(self) -> None:
        """Receive and process commands from ECU."""
        while self._running:
            frame = await self._interface.recv()
            if self._is_output_control(frame):
                self._handle_output_control(frame)
            elif self._is_output_config(frame):
                self._handle_output_config(frame)
            # ... etc
```

**Tasks:**
- [ ] Implement async TX loops for each message type at correct rates
- [ ] Implement RX command handler for output control
- [ ] Implement RX command handler for output/input config
- [ ] Implement RX command handler for system config
- [ ] Implement state mutation based on received commands
- [ ] Add realistic physics for current draw based on duty cycle
- [ ] Add fault injection capability (overcurrent, short circuit, etc.)
- [ ] Add temperature simulation based on current draw
- [ ] Implement on-time counter

### Phase 4: Scenarios

Create PD16-specific scenarios:

```python
# Scenario: Vehicle lights cycling
class LightsCycleScenario(PD16Scenario):
    """Simulates typical vehicle light usage patterns."""
    
    stages = [
        Stage(name="parking_lights", duration=5.0, outputs={
            "8A-HCO1": {"duty_cycle": 100},  # Front parking
            "8A-HCO2": {"duty_cycle": 100},  # Rear parking
        }),
        Stage(name="headlights_low", duration=10.0, outputs={
            "25A-HCO1": {"duty_cycle": 100},  # Low beams
        }),
        Stage(name="headlights_high", duration=3.0, outputs={
            "25A-HCO2": {"duty_cycle": 100},  # High beams
        }),
        Stage(name="turn_signal", duration=5.0, outputs={
            "8A-HCO3": {"duty_cycle": 50, "frequency": 2},  # Left turn
        }),
    ]

# Scenario: Cooling system
class CoolingScenario(PD16Scenario):
    """Simulates radiator fan PWM control."""
    
    stages = [
        Stage(name="idle_cooling", duration=30.0, outputs={
            "25A-HCO3": {"duty_cycle": 30, "frequency": 100},  # Fan at 30%
        }),
        Stage(name="hot_cooling", duration=20.0, outputs={
            "25A-HCO3": {"duty_cycle": 80, "frequency": 100},  # Fan at 80%
        }),
    ]

# Scenario: Fault conditions
class FaultScenario(PD16Scenario):
    """Simulates various fault conditions for testing dashboard warnings."""
    
    stages = [
        Stage(name="normal", duration=10.0),
        Stage(name="overcurrent", duration=5.0, faults={
            "8A-HCO5": PinState.OVER_CURRENT,
        }),
        Stage(name="short_circuit", duration=5.0, faults={
            "25A-HCO2": PinState.SHORT_CIRCUIT,
        }),
    ]
```

**Tasks:**
- [ ] Define PD16Scenario base class
- [ ] Implement lights cycle scenario
- [ ] Implement cooling system scenario  
- [ ] Implement fuel pump scenario
- [ ] Implement fault injection scenario
- [ ] Implement startup sequence scenario
- [ ] Add scenario loading from JSON files

### Phase 5: CLI Integration

Extend the CLI to support PD16 simulation:

```bash
# Simulate ECU only (existing behavior)
haltech-mock --interface vcan0 --scenario idle

# Simulate PD16 only
haltech-mock pd16 --interface vcan0 --device A --scenario lights

# Simulate both ECU and PD16
haltech-mock full-system --interface vcan0 \
    --ecu-scenario idle \
    --pd16-scenario lights \
    --pd16-device A

# Simulate multiple PD16s
haltech-mock pd16 --interface vcan0 \
    --device A --scenario lights \
    --device B --scenario cooling
```

**Tasks:**
- [ ] Add `pd16` subcommand to CLI
- [ ] Add `--device` option (A, B, C, D)
- [ ] Add PD16-specific scenario options
- [ ] Add `full-system` subcommand for ECU+PD16
- [ ] Add `--list-pd16-scenarios` option
- [ ] Update `--help` with PD16 examples

### Phase 6: Documentation & Examples

- [ ] Update README with PD16 usage examples
- [ ] Add PD16 protocol documentation to docs/
- [ ] Create example scripts for common use cases
- [ ] Add wiring diagram showing ECU ↔ PD16 CAN setup
- [ ] Document scenario file format for PD16

## Testing Strategy

### Unit Tests

```python
# tests/protocols/test_pd16.py

class TestPD16Protocol:
    def test_mux_id_encoding(self):
        """Mux ID should encode type in bits 7-5, index in bits 3-0."""
        assert encode_mux_id(type=1, index=5) == 0b00100101  # 0x25
    
    @given(duty_cycle=st.floats(0, 100), frequency=st.integers(0, 1000))
    def test_output_control_roundtrip(self, duty_cycle, frequency):
        """Encode then decode should return original values."""
        frame = protocol.encode_output_control("8A", 3, duty_cycle, frequency)
        decoded = protocol.decode_output_control(frame)
        assert decoded == ("8A", 3, duty_cycle, frequency)
    
    def test_all_output_types_addressable(self):
        """Should be able to address all 16 outputs."""
        for i in range(4):
            assert protocol.encode_output_status("25A", i) is not None
        for i in range(10):
            assert protocol.encode_output_status("8A", i) is not None
        for i in range(2):
            assert protocol.encode_output_status("HBO", i) is not None
```

### Integration Tests

```python
# tests/integration/test_pd16_simulator.py

async def test_simulator_responds_to_output_control():
    """PD16 should update output state when receiving control command."""
    sim = PD16Simulator(interface=MockCANInterface(), device_id="A")
    await sim.start()
    
    # Send output control command
    await interface.send(CANFrame(
        id=0x6D0,  # Base ID for device A
        data=bytes([0x21, 0x03, 0xE8, 0x00, 0x64, 0x00, 0x00, 0x00])  # 8A-HCO1, 100%, 100Hz
    ))
    
    await asyncio.sleep(0.1)
    
    assert sim.state.outputs_8a[0].duty_cycle == 100.0
    assert sim.state.outputs_8a[0].frequency == 100
```

## Estimated Effort

| Phase | Effort | Dependencies |
|-------|--------|--------------|
| Phase 1: Models | 4-6 hours | None |
| Phase 2: Protocol | 6-8 hours | Phase 1 |
| Phase 3: Simulator | 8-10 hours | Phase 1, 2 |
| Phase 4: Scenarios | 4-6 hours | Phase 3 |
| Phase 5: CLI | 2-3 hours | Phase 3, 4 |
| Phase 6: Docs | 2-3 hours | All |

**Total: ~26-36 hours**

## Open Questions

1. **Should PD16 simulator respond to commands, or just broadcast?**
   - Recommendation: Full bidirectional for realistic testing
   
2. **Should we support multiple PD16s in a single simulator instance?**
   - Recommendation: Yes, via `--device A --device B` style flags
   
3. **How should fault injection work?**
   - Recommendation: Via scenario stages that set pin states

4. **Should we support the ID swap and reset commands?**
   - Recommendation: Yes, for completeness - useful for testing device discovery

## Success Criteria

- [ ] All PD16 CAN messages encode/decode correctly
- [ ] Simulator maintains accurate state based on received commands
- [ ] Current draw simulation is realistic based on duty cycle
- [ ] Fault conditions can be injected via scenarios
- [ ] CLI is intuitive and well-documented
- [ ] 90%+ test coverage on protocol and models
- [ ] Integration tests pass with real `vcan` interface
- [ ] Documentation includes working examples
