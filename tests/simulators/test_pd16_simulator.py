"""Tests for PD16 simulator.

These tests focus on defensive testing - catching bugs before users do.
Emphasis on error handling, boundary conditions, and lifecycle management.
"""

from __future__ import annotations

import asyncio

import pytest

from haltech_mock.interfaces.stdout import CaptureInterface, NullInterface
from haltech_mock.models.pd16.enums import MuxType, PinState
from haltech_mock.protocols.pd16 import DeviceID
from haltech_mock.simulators.pd16 import PD16Simulator


class TestPD16SimulatorLifecycle:
    """Tests for simulator lifecycle management."""

    def test_stop_before_start_does_not_crash(self) -> None:
        """Calling stop() before start() should not raise exceptions."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        # Should not raise
        sim.stop()

        # Should still be able to use the simulator
        assert not sim.is_running

    def test_stop_twice_does_not_crash(self) -> None:
        """Calling stop() twice should not raise exceptions."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        sim.stop()
        sim.stop()  # Should not raise

        assert not sim.is_running

    @pytest.mark.asyncio
    async def test_start_async_sets_running_flag(self) -> None:
        """start_async() should set is_running to True."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        await sim.start_async()
        assert sim.is_running

        sim.stop()
        # Give time for tasks to cancel
        await asyncio.sleep(0.01)

    @pytest.mark.asyncio
    async def test_stop_clears_running_flag(self) -> None:
        """stop() should set is_running to False."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        await sim.start_async()
        sim.stop()

        assert not sim.is_running
        await asyncio.sleep(0.01)

    @pytest.mark.asyncio
    async def test_context_manager_stops_on_exit(self) -> None:
        """Context manager should stop simulator on exit."""
        interface = NullInterface()

        with PD16Simulator(interface=interface) as sim:
            await sim.start_async()
            assert sim.is_running

        # After exit, should be stopped
        assert not sim.is_running

    @pytest.mark.asyncio
    async def test_context_manager_stops_on_exception(self) -> None:
        """Context manager should stop simulator even on exception."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)
        exception_raised = False

        try:
            with sim:
                await sim.start_async()
                raise ValueError("test exception")
        except ValueError:
            exception_raised = True

        # After exception, should still be stopped
        assert exception_raised
        assert not sim.is_running

    @pytest.mark.asyncio
    async def test_context_manager_closes_interface(self) -> None:
        """Context manager should close the interface on exit."""
        interface = NullInterface()

        with PD16Simulator(interface=interface):
            assert interface.is_open

        assert not interface.is_open


class TestPD16SimulatorIndexBoundaries:
    """Tests for index boundary validation."""

    def test_set_output_25a_valid_indices(self) -> None:
        """Valid indices 0-3 should work for 25A outputs."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        for i in range(4):
            sim.set_output_25a(i, duty_cycle=50.0)
            assert sim.state.outputs_25a[i].duty_cycle == 50.0

    def test_set_output_25a_index_negative_raises(self) -> None:
        """Negative index for 25A output should raise IndexError."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(IndexError, match="25A output index must be 0-3"):
            sim.set_output_25a(-1, duty_cycle=50.0)

    def test_set_output_25a_index_too_high_raises(self) -> None:
        """Index >= 4 for 25A output should raise IndexError."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(IndexError, match="25A output index must be 0-3"):
            sim.set_output_25a(4, duty_cycle=50.0)

    def test_set_output_8a_valid_indices(self) -> None:
        """Valid indices 0-9 should work for 8A outputs."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        for i in range(10):
            sim.set_output_8a(i, duty_cycle=75.0)
            assert sim.state.outputs_8a[i].duty_cycle == 75.0

    def test_set_output_8a_index_negative_raises(self) -> None:
        """Negative index for 8A output should raise IndexError."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(IndexError, match="8A output index must be 0-9"):
            sim.set_output_8a(-1, duty_cycle=50.0)

    def test_set_output_8a_index_too_high_raises(self) -> None:
        """Index >= 10 for 8A output should raise IndexError."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(IndexError, match="8A output index must be 0-9"):
            sim.set_output_8a(10, duty_cycle=50.0)

    def test_set_output_hbo_valid_indices(self) -> None:
        """Valid indices 0-1 should work for HBO outputs."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        for i in range(2):
            sim.set_output_hbo(i, duty_cycle=25.0)
            assert sim.state.outputs_hbo[i].duty_cycle == 25.0

    def test_set_output_hbo_index_negative_raises(self) -> None:
        """Negative index for HBO output should raise IndexError."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(IndexError, match="HBO index must be 0-1"):
            sim.set_output_hbo(-1, duty_cycle=50.0)

    def test_set_output_hbo_index_too_high_raises(self) -> None:
        """Index >= 2 for HBO output should raise IndexError."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(IndexError, match="HBO index must be 0-1"):
            sim.set_output_hbo(2, duty_cycle=50.0)

    def test_set_input_spi_valid_indices(self) -> None:
        """Valid indices 0-3 should work for SPI inputs."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        for i in range(4):
            sim.set_input_spi(i, voltage=5.0)
            assert sim.state.inputs_spi[i].voltage == 5.0

    def test_set_input_spi_index_out_of_range_raises(self) -> None:
        """Invalid index for SPI input should raise IndexError."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(IndexError, match="SPI input index must be 0-3"):
            sim.set_input_spi(4, voltage=5.0)

    def test_set_input_avi_valid_indices(self) -> None:
        """Valid indices 0-3 should work for AVI inputs."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        for i in range(4):
            sim.set_input_avi(i, voltage=3.3)
            assert sim.state.inputs_avi[i].voltage == 3.3

    def test_set_input_avi_index_out_of_range_raises(self) -> None:
        """Invalid index for AVI input should raise IndexError."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(IndexError, match="AVI input index must be 0-3"):
            sim.set_input_avi(4, voltage=3.3)


class TestPD16SimulatorFaultInjection:
    """Tests for fault injection validation."""

    def test_inject_fault_on_25a_output(self) -> None:
        """inject_fault should work on 25A outputs."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        sim.inject_fault(MuxType.OUTPUT_25A, 0, PinState.SHORT_CIRCUIT)
        assert sim.state.outputs_25a[0].pin_state == PinState.SHORT_CIRCUIT

    def test_inject_fault_on_8a_output(self) -> None:
        """inject_fault should work on 8A outputs."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        sim.inject_fault(MuxType.OUTPUT_8A, 5, PinState.OVER_CURRENT)
        assert sim.state.outputs_8a[5].pin_state == PinState.OVER_CURRENT

    def test_inject_fault_on_hbo_output(self) -> None:
        """inject_fault should work on HBO outputs."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        sim.inject_fault(MuxType.HALF_BRIDGE, 1, PinState.OPEN_CIRCUIT)
        assert sim.state.outputs_hbo[1].pin_state == PinState.OPEN_CIRCUIT

    def test_inject_fault_on_input_type_raises(self) -> None:
        """inject_fault should raise ValueError for input types."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(ValueError, match="Cannot inject fault on type"):
            sim.inject_fault(MuxType.INPUT_SPI, 0, PinState.SHORT_CIRCUIT)

        with pytest.raises(ValueError, match="Cannot inject fault on type"):
            sim.inject_fault(MuxType.INPUT_AVI, 0, PinState.SHORT_CIRCUIT)

    def test_inject_fault_propagates_index_error(self) -> None:
        """inject_fault should propagate IndexError for invalid indices."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(IndexError, match="25A output index must be 0-3"):
            sim.inject_fault(MuxType.OUTPUT_25A, 10, PinState.SHORT_CIRCUIT)


class TestPD16SimulatorBaseLoad:
    """Tests for base load configuration."""

    def test_set_base_load_25a_valid(self) -> None:
        """set_base_load should work for 25A outputs."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        sim.set_base_load(MuxType.OUTPUT_25A, 0, 10.0)
        # Base loads are internal, verify indirectly through current calculation
        assert sim._base_loads_25a[0] == 10.0

    def test_set_base_load_8a_valid(self) -> None:
        """set_base_load should work for 8A outputs."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        sim.set_base_load(MuxType.OUTPUT_8A, 5, 4.0)
        assert sim._base_loads_8a[5] == 4.0

    def test_set_base_load_hbo_valid(self) -> None:
        """set_base_load should work for HBO outputs."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        sim.set_base_load(MuxType.HALF_BRIDGE, 1, 5.0)
        assert sim._base_loads_hbo[1] == 5.0

    def test_set_base_load_input_type_raises(self) -> None:
        """set_base_load should raise ValueError for input types."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(ValueError, match="Cannot set base load on type"):
            sim.set_base_load(MuxType.INPUT_SPI, 0, 1.0)

    def test_set_base_load_invalid_index_raises(self) -> None:
        """set_base_load should raise IndexError for invalid indices."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        with pytest.raises(IndexError, match="25A output index must be 0-3"):
            sim.set_base_load(MuxType.OUTPUT_25A, 10, 5.0)


class TestPD16SimulatorStateUpdates:
    """Tests for state update behavior."""

    def test_set_output_updates_state(self) -> None:
        """Setting output should update state correctly."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        sim.set_output_25a(0, duty_cycle=50.0, frequency=500, voltage=12.5)

        output = sim.state.outputs_25a[0]
        assert output.duty_cycle == 50.0
        assert output.frequency == 500
        assert output.voltage == 12.5

    def test_set_output_partial_update(self) -> None:
        """Setting only some parameters should preserve others."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        # Set initial values
        sim.set_output_25a(0, duty_cycle=50.0, frequency=500, voltage=12.5)

        # Update only duty cycle
        sim.set_output_25a(0, duty_cycle=75.0)

        output = sim.state.outputs_25a[0]
        assert output.duty_cycle == 75.0
        assert output.frequency == 500  # Preserved
        assert output.voltage == 12.5  # Preserved

    def test_set_output_no_parameters_no_change(self) -> None:
        """Calling set_output without parameters should not change state."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        original_state = sim.state.outputs_25a[0]
        sim.set_output_25a(0)  # No parameters

        assert sim.state.outputs_25a[0] == original_state


class TestPD16SimulatorDeviceID:
    """Tests for device ID handling."""

    def test_device_id_a_has_correct_base_id(self) -> None:
        """Device A should use base CAN ID 0x6D0."""
        interface = CaptureInterface()
        sim = PD16Simulator(interface=interface, device_id=DeviceID.A)

        # Trigger a frame send
        sim._send_device_status()

        assert interface.frame_count == 1
        can_id = interface.frames[0][0]
        # Device status is at offset +5 from base
        assert can_id == 0x6D0 + 5

    def test_device_id_b_has_correct_base_id(self) -> None:
        """Device B should use base CAN ID 0x6D8."""
        interface = CaptureInterface()
        sim = PD16Simulator(interface=interface, device_id=DeviceID.B)

        sim._send_device_status()

        can_id = interface.frames[0][0]
        assert can_id == 0x6D8 + 5

    def test_device_id_c_has_correct_base_id(self) -> None:
        """Device C should use base CAN ID 0x6E0."""
        interface = CaptureInterface()
        sim = PD16Simulator(interface=interface, device_id=DeviceID.C)

        sim._send_device_status()

        can_id = interface.frames[0][0]
        assert can_id == 0x6E0 + 5

    def test_device_id_d_has_correct_base_id(self) -> None:
        """Device D should use base CAN ID 0x6E8."""
        interface = CaptureInterface()
        sim = PD16Simulator(interface=interface, device_id=DeviceID.D)

        sim._send_device_status()

        can_id = interface.frames[0][0]
        assert can_id == 0x6E8 + 5


class TestPD16SimulatorTransmission:
    """Tests for frame transmission behavior."""

    @pytest.mark.asyncio
    async def test_frames_sent_after_start(self) -> None:
        """Starting simulator should begin sending frames."""
        interface = CaptureInterface()
        sim = PD16Simulator(interface=interface)

        await sim.start_async()
        await asyncio.sleep(0.15)  # Wait for some frames
        sim.stop()
        await asyncio.sleep(0.01)

        # Should have sent at least a few frames
        assert interface.frame_count > 0

    def test_send_input_status_increments_index(self) -> None:
        """_send_input_status should cycle through all 8 inputs."""
        interface = CaptureInterface()
        sim = PD16Simulator(interface=interface)

        # Send 8 times to cycle through all inputs
        for _ in range(8):
            sim._send_input_status()

        # Should have reset to 0
        assert sim._input_status_index == 0

    def test_send_output_status_increments_index(self) -> None:
        """_send_output_status should cycle through all 16 outputs."""
        interface = CaptureInterface()
        sim = PD16Simulator(interface=interface)

        # Send 16 times to cycle through all outputs
        for _ in range(16):
            sim._send_output_status()

        # Should have reset to 0
        assert sim._output_status_index == 0

    def test_send_diagnostics_cycles_through_variants(self) -> None:
        """_send_diagnostics should cycle through 6 variants."""
        interface = CaptureInterface()
        sim = PD16Simulator(interface=interface)

        # Send 6 times to cycle through all variants
        for _ in range(6):
            sim._send_diagnostics()

        # Should have reset to 0
        assert sim._diagnostics_mux_index == 0


class TestPD16SimulatorCurrentCalculation:
    """Tests for current simulation."""

    def test_calculate_current_zero_duty_returns_zero(self) -> None:
        """Zero duty cycle should return zero current."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        current = sim._calculate_current(0.0, 10.0)
        assert current == 0.0

    def test_calculate_current_negative_duty_returns_zero(self) -> None:
        """Negative duty cycle should return zero current."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        current = sim._calculate_current(-10.0, 10.0)
        assert current == 0.0

    def test_calculate_current_100_percent_duty(self) -> None:
        """100% duty cycle should return approximately base load."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        # Run multiple times to average out noise
        currents = [sim._calculate_current(100.0, 10.0) for _ in range(100)]
        avg = sum(currents) / len(currents)

        # Should be close to base load (10.0) within noise tolerance
        assert 9.0 < avg < 11.0

    def test_calculate_current_50_percent_duty(self) -> None:
        """50% duty cycle should return approximately half base load."""
        interface = NullInterface()
        sim = PD16Simulator(interface=interface)

        currents = [sim._calculate_current(50.0, 10.0) for _ in range(100)]
        avg = sum(currents) / len(currents)

        # Should be close to half base load (5.0)
        assert 4.5 < avg < 5.5
