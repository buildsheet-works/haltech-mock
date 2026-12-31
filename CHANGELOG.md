# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- **Repository moved** to the [buildsheet-works](https://github.com/buildsheet-works) organization

### Fixed

- `run` no longer needs an existing asyncio event loop, which Python 3.14 stops creating by itself

## [0.2.0] - 2025-12-14

### Changed

- **Package renamed** from `haltech-mock` to `devdash-haltech-mock`
- **Repository migrated** to [devdash-project](https://github.com/devdash-project) organization
- Both `haltech-mock` and `devdash-haltech-mock` CLI commands are available for backwards compatibility

### Migration

If upgrading from v0.1.x:
```bash
pip uninstall haltech-mock
pip install devdash-haltech-mock
```

The `haltech-mock` command continues to work unchanged.

## [0.1.1] - 2025-11-28

### Fixed

- Minor bug fixes and improvements

## [0.1.0] - 2025-11-28

### Added

- **ECU Simulator**: Full Haltech CAN Broadcast Protocol V2.35 support
  - 38 CAN frames with 167 channels
  - RPM, temperatures, pressures, lambda, and status flags
  - Generic sensor support (10 configurable channels)

- **PD16 Power Distribution Module Simulator**
  - Bidirectional CAN communication (ECU commands, PD16 status)
  - 4 device support (A, B, C, D) with unique CAN IDs
  - 16 outputs: 4×25A high-current, 10×8A high-side, 2×half-bridge
  - 8 inputs: 4×SPI (speed/pulse), 4×AVI (analog voltage)
  - Current draw simulation with realistic noise
  - Fault injection support (overcurrent, short circuit, open circuit)

- **Physics-Based Simulation**
  - Realistic engine behavior with RPM response curves
  - Temperature modeling (coolant, oil warm-up)
  - Vehicle dynamics (speed based on gear/RPM)
  - Three presets: street, sport, race

- **ECU Scenarios** (9 built-in)
  - `idle` - Engine idling with realistic variations
  - `accel` - Smooth acceleration from low to high RPM
  - `warmup` - Cold start with temperature rise
  - `track` - Single track lap simulation
  - `track-session` - Multi-lap track session
  - `overheat` - Engine overheating scenario
  - `low-oil` - Oil pressure warning scenario
  - `redline` - Rev limiter scenario
  - `battery` - Alternator failure scenario

- **PD16 Scenarios** (5 built-in)
  - `lights` - Parking, low beam, high beam, turn signals
  - `cooling` - Temperature-based fan control
  - `fuel-pump` - Priming sequence and steady operation
  - `fault` - Cycle through fault conditions
  - `startup` - Boot sequence with output self-test

- **Custom JSON Scenarios**
  - Multi-stage scenario definitions
  - Channel value transitions with curves
  - Variation types: sine, noise, random walk
  - Loop support for continuous playback

- **Output Interfaces**
  - stdout in candump format
  - SocketCAN (vcan, can interfaces)
  - Null interface for testing

- **CLI Commands**
  - `haltech-mock run` - Manual/physics simulation
  - `haltech-mock scenario` - ECU scenario playback
  - `haltech-mock channels` - List protocol channels
  - `haltech-mock frames` - List CAN frames
  - `haltech-mock decode` - Decode CAN frame data
  - `haltech-mock pd16 run` - PD16 simulator
  - `haltech-mock pd16 scenario` - PD16 scenario playback
  - `haltech-mock pd16 scenarios` - List PD16 scenarios
  - `haltech-mock pd16 outputs` - Show PD16 I/O info

- **Python API**
  - `HaltechSimulator` - Main ECU simulator class
  - `PD16Simulator` - PD16 simulator class
  - `PhysicsEngine` - Physics-based simulation
  - `ScenarioRunner` - ECU scenario execution
  - `PD16ScenarioRunner` - PD16 scenario execution
  - Factory functions for all built-in scenarios

- **Developer Experience**
  - Type-safe codebase (mypy --strict)
  - Comprehensive test suite (116 tests)
  - Google-style docstrings throughout
  - Rich terminal output

[Unreleased]: https://github.com/buildsheet-works/haltech-mock/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/buildsheet-works/haltech-mock/releases/tag/v0.2.0
[0.1.1]: https://github.com/buildsheet-works/haltech-mock/releases/tag/v0.1.1
[0.1.0]: https://github.com/buildsheet-works/haltech-mock/releases/tag/v0.1.0
