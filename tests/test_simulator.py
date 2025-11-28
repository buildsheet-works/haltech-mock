"""Tests for the Haltech simulator."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from haltech_mock.interfaces.stdout import NullInterface
from haltech_mock.simulator import FrameScheduler, HaltechSimulator

if TYPE_CHECKING:
    from haltech_mock.models.protocol import ProtocolDefinition


class TestFrameScheduler:
    """Tests for FrameScheduler class."""

    def test_groups_frames_by_rate(self, protocol: ProtocolDefinition) -> None:
        """Verify frames are grouped by their transmission rate."""
        scheduler = FrameScheduler(protocol)
        frames_by_rate = scheduler.frames_by_rate

        # Should have frames at different rates
        assert len(frames_by_rate) > 0

        # Each rate should have at least one frame
        for _rate, frames in frames_by_rate.items():
            assert len(frames) > 0
            # Verify frames exist in protocol
            for frame_id in frames:
                assert protocol.get_frame(frame_id) is not None

    def test_get_rates_returns_sorted_descending(self, protocol: ProtocolDefinition) -> None:
        """Verify rates are returned in descending order."""
        scheduler = FrameScheduler(protocol)
        rates = scheduler.get_rates()

        assert len(rates) > 0
        # Should be sorted descending
        assert rates == sorted(rates, reverse=True)

    def test_should_send_respects_interval(self, protocol: ProtocolDefinition) -> None:
        """Verify should_send respects the rate interval."""
        scheduler = FrameScheduler(protocol)

        # Get any rate from the protocol
        rates = scheduler.get_rates()
        assert len(rates) > 0
        rate = rates[0]
        interval = 1.0 / rate

        # First call at time 0 should return True (no previous send)
        assert scheduler.should_send(rate, 0.0)

        # Mark as sent
        scheduler.mark_sent(rate, 0.0)

        # Immediately after should return False
        assert not scheduler.should_send(rate, 0.0)
        assert not scheduler.should_send(rate, interval * 0.5)

        # After interval should return True
        assert scheduler.should_send(rate, interval)
        assert scheduler.should_send(rate, interval * 2)

    def test_reset_clears_timing(self, protocol: ProtocolDefinition) -> None:
        """Verify reset clears all timing state."""
        scheduler = FrameScheduler(protocol)

        # Mark some sends
        for rate in scheduler.get_rates():
            scheduler.mark_sent(rate, 100.0)

        # Reset
        scheduler.reset()

        # All rates should be ready to send at time 0
        for rate in scheduler.get_rates():
            assert scheduler.should_send(rate, 0.0)


class TestHaltechSimulator:
    """Tests for HaltechSimulator class."""

    def test_set_and_get_channel(self, protocol: ProtocolDefinition) -> None:
        """Verify setting and getting channel values."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        # Set RPM
        sim.set_channel("RPM", 3500)
        assert sim.get_channel("RPM") == 3500.0

        # Set throttle position
        sim.set_channel("Throttle Position", 50.5)
        assert sim.get_channel("Throttle Position") == 50.5

    def test_set_channel_with_celsius_conversion(self, protocol: ProtocolDefinition) -> None:
        """Verify Celsius to Kelvin conversion."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        # Set temperature in Celsius
        sim.set_channel("Coolant Temperature", 85, units="C")

        # Should be stored as Kelvin (85 + 273.15 = 358.15)
        value = sim.get_channel("Coolant Temperature")
        assert abs(value - 358.15) < 0.01

    def test_set_channel_with_fahrenheit_conversion(self, protocol: ProtocolDefinition) -> None:
        """Verify Fahrenheit to Kelvin conversion."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        # Set temperature in Fahrenheit (212°F = 100°C = 373.15K)
        sim.set_channel("Coolant Temperature", 212, units="F")

        value = sim.get_channel("Coolant Temperature")
        assert abs(value - 373.15) < 0.01

    def test_set_channel_with_psi_conversion(self, protocol: ProtocolDefinition) -> None:
        """Verify PSI to kPa conversion."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        # Set pressure in PSI (14.5 PSI ≈ 100 kPa)
        sim.set_channel("Oil Pressure", 14.5038, units="psi")

        value = sim.get_channel("Oil Pressure")
        assert abs(value - 100.0) < 0.1

    def test_set_channel_with_bar_conversion(self, protocol: ProtocolDefinition) -> None:
        """Verify bar to kPa conversion."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        # Set pressure in bar (1 bar = 100 kPa)
        sim.set_channel("Oil Pressure", 1.0, units="bar")

        value = sim.get_channel("Oil Pressure")
        assert abs(value - 100.0) < 0.01

    def test_set_channel_unknown_raises(self, protocol: ProtocolDefinition) -> None:
        """Verify unknown channel raises ValueError."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        with pytest.raises(ValueError, match="Unknown channel"):
            sim.set_channel("NonexistentChannel", 100)

    def test_get_channel_unknown_raises(self, protocol: ProtocolDefinition) -> None:
        """Verify getting unknown channel raises ValueError."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        with pytest.raises(ValueError, match="Unknown channel"):
            sim.get_channel("NonexistentChannel")

    def test_send_all_frames(self, protocol: ProtocolDefinition) -> None:
        """Verify send_all_frames sends to all protocol frames."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        # Set some values
        sim.set_channel("RPM", 3000)
        sim.set_channel("Throttle Position", 25)

        # Send all frames
        sim.send_all_frames()

        # Should have sent frames
        assert interface.frame_count > 0

    def test_state_property(self, protocol: ProtocolDefinition) -> None:
        """Verify state property returns engine state."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        state = sim.state
        assert state is not None
        # Default RPM should be 850
        assert state.rpm == 850

    def test_is_running_property(self, protocol: ProtocolDefinition) -> None:
        """Verify is_running property."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        assert not sim.is_running

    def test_protocol_property(self, protocol: ProtocolDefinition) -> None:
        """Verify protocol property returns protocol definition."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        assert sim.protocol is protocol

    def test_context_manager(self, protocol: ProtocolDefinition) -> None:
        """Verify context manager properly cleans up."""
        interface = NullInterface()

        with HaltechSimulator(interface=interface, protocol=protocol) as sim:
            sim.set_channel("RPM", 5000)
            assert interface.is_open

        # Interface should be closed after context exit
        assert not interface.is_open

    def test_boolean_channel(self, protocol: ProtocolDefinition) -> None:
        """Verify boolean channel (bit field) get/set."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        # Set boolean channel
        sim.set_channel("Ignition Switch", True)
        assert sim.get_channel("Ignition Switch") is True

        sim.set_channel("Ignition Switch", False)
        assert sim.get_channel("Ignition Switch") is False


class TestSimulatorAsync:
    """Tests for async simulator operations."""

    @pytest.mark.asyncio
    async def test_start_and_stop_async(self, protocol: ProtocolDefinition) -> None:
        """Verify async start and stop."""
        interface = NullInterface()
        sim = HaltechSimulator(interface=interface, protocol=protocol)

        # Set some values
        sim.set_channel("RPM", 4000)

        # Start async
        await sim.start_async()
        assert sim.is_running

        # Let it run briefly
        await asyncio.sleep(0.05)

        # Should have sent some frames
        assert interface.frame_count > 0

        # Stop
        sim.stop()
        assert not sim.is_running
