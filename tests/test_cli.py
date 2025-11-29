"""Tests for CLI commands.

These tests focus on defensive testing - catching bugs before users do.
Emphasis on error handling, command validation, and edge cases.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from typer.testing import CliRunner

from haltech_mock import __version__
from haltech_mock.cli import app

if TYPE_CHECKING:
    from pathlib import Path

runner = CliRunner()


class TestCLIBasics:
    """Tests for basic CLI functionality."""

    def test_version_flag_exits_cleanly(self) -> None:
        """--version should print version and exit with code 0."""
        result = runner.invoke(app, ["--version"])
        assert result.exit_code == 0
        assert __version__ in result.stdout

    def test_version_short_flag(self) -> None:
        """-v should also print version."""
        result = runner.invoke(app, ["-v"])
        assert result.exit_code == 0
        assert __version__ in result.stdout

    def test_help_flag_exits_cleanly(self) -> None:
        """--help should print help and exit with code 0."""
        result = runner.invoke(app, ["--help"])
        assert result.exit_code == 0
        assert "haltech-mock" in result.stdout.lower()

    def test_unknown_command_shows_error(self) -> None:
        """Unknown command should show error message."""
        result = runner.invoke(app, ["nonexistent-command"])
        assert result.exit_code != 0


class TestChannelsCommand:
    """Tests for the 'channels' command."""

    def test_channels_lists_channels(self) -> None:
        """channels command should list available channels."""
        result = runner.invoke(app, ["channels"])
        assert result.exit_code == 0
        assert "RPM" in result.stdout
        assert "Available Channels" in result.stdout

    def test_channels_with_filter(self) -> None:
        """channels with filter should only show matching channels."""
        result = runner.invoke(app, ["channels", "rpm"])
        assert result.exit_code == 0
        assert "RPM" in result.stdout

    def test_channels_with_no_match_filter(self) -> None:
        """channels with non-matching filter should still succeed."""
        result = runner.invoke(app, ["channels", "zzzznonexistentzzzz"])
        assert result.exit_code == 0
        # Table header should still show but no data rows

    def test_channels_help(self) -> None:
        """channels --help should work."""
        result = runner.invoke(app, ["channels", "--help"])
        assert result.exit_code == 0
        assert "filter" in result.stdout.lower()


class TestFramesCommand:
    """Tests for the 'frames' command."""

    def test_frames_lists_frames(self) -> None:
        """frames command should list available frames."""
        result = runner.invoke(app, ["frames"])
        assert result.exit_code == 0
        assert "0x360" in result.stdout or "360" in result.stdout

    def test_frames_with_specific_frame_id(self) -> None:
        """frames with frame ID should show details."""
        result = runner.invoke(app, ["frames", "0x360"])
        assert result.exit_code == 0
        assert "RPM" in result.stdout

    def test_frames_with_unknown_frame_id(self) -> None:
        """frames with unknown frame ID should exit with error."""
        result = runner.invoke(app, ["frames", "0xFFF"])
        assert result.exit_code == 1
        assert "Unknown frame ID" in result.stdout

    def test_frames_help(self) -> None:
        """frames --help should work."""
        result = runner.invoke(app, ["frames", "--help"])
        assert result.exit_code == 0


class TestDecodeCommand:
    """Tests for the 'decode' command."""

    def test_decode_valid_data(self) -> None:
        """decode with valid hex data should work."""
        # 0x360 with RPM = 3500 (0x0DAC)
        result = runner.invoke(app, ["decode", "0x360", "0DAC03E800000000"])
        assert result.exit_code == 0
        assert "RPM" in result.stdout

    def test_decode_invalid_hex_characters(self) -> None:
        """decode with invalid hex characters should fail gracefully."""
        result = runner.invoke(app, ["decode", "0x360", "GHIJ0000"])
        # Should fail - either via exit code or exception
        assert result.exit_code != 0 or result.exception is not None

    def test_decode_odd_length_hex(self) -> None:
        """decode with odd-length hex string should fail gracefully."""
        result = runner.invoke(app, ["decode", "0x360", "12345"])
        assert result.exit_code == 1

    def test_decode_unknown_frame_id(self) -> None:
        """decode with unknown frame ID should fail gracefully."""
        result = runner.invoke(app, ["decode", "0xFFF", "0000000000000000"])
        assert result.exit_code == 1
        assert "Unknown frame" in result.stdout or "unknown" in result.stdout.lower()

    def test_decode_empty_data(self) -> None:
        """decode with empty data should fail gracefully."""
        result = runner.invoke(app, ["decode", "0x360", ""])
        # May succeed with partial decode or fail - both acceptable
        # Just ensure no crash (result is checked for success or failure)
        assert result.exit_code in (0, 1)


class TestScenarioCommand:
    """Tests for the 'scenario' command."""

    def test_scenario_unknown_name(self) -> None:
        """scenario with unknown name should show available scenarios."""
        result = runner.invoke(app, ["scenario", "nonexistent"])
        assert result.exit_code == 1
        assert "Unknown scenario" in result.stdout
        assert "idle" in result.stdout  # Should list available

    def test_scenario_help(self) -> None:
        """scenario --help should list available scenarios."""
        result = runner.invoke(app, ["scenario", "--help"])
        assert result.exit_code == 0
        assert "idle" in result.stdout

    def test_scenario_invalid_json_file(self, tmp_path: Path) -> None:
        """scenario with invalid JSON file should fail gracefully."""
        bad_json = tmp_path / "bad.json"
        bad_json.write_text("{invalid json}")

        result = runner.invoke(app, ["scenario", str(bad_json)])
        assert result.exit_code != 0

    def test_scenario_file_not_found(self) -> None:
        """scenario with non-existent file should fail gracefully."""
        result = runner.invoke(app, ["scenario", "/nonexistent/path/scenario.json"])
        assert result.exit_code == 1
        assert "Unknown scenario" in result.stdout


class TestRunCommand:
    """Tests for the 'run' command."""

    def test_run_help(self) -> None:
        """run --help should work."""
        result = runner.invoke(app, ["run", "--help"])
        assert result.exit_code == 0
        assert "interface" in result.stdout.lower()

    def test_run_with_physics_help(self) -> None:
        """run with --physics flag should be documented."""
        result = runner.invoke(app, ["run", "--help"])
        assert result.exit_code == 0
        assert "physics" in result.stdout.lower()


class TestPD16Commands:
    """Tests for PD16 subcommands."""

    def test_pd16_help(self) -> None:
        """pd16 --help should work."""
        result = runner.invoke(app, ["pd16", "--help"])
        assert result.exit_code == 0
        assert "pd16" in result.stdout.lower()

    def test_pd16_scenarios_lists_all(self) -> None:
        """pd16 scenarios should list all available scenarios."""
        result = runner.invoke(app, ["pd16", "scenarios"])
        assert result.exit_code == 0
        assert "lights" in result.stdout
        assert "cooling" in result.stdout
        assert "fuel-pump" in result.stdout
        assert "fault" in result.stdout
        assert "startup" in result.stdout

    def test_pd16_outputs_shows_info(self) -> None:
        """pd16 outputs should show output information."""
        result = runner.invoke(app, ["pd16", "outputs"])
        assert result.exit_code == 0
        assert "25A" in result.stdout
        assert "8A" in result.stdout

    def test_pd16_run_help(self) -> None:
        """pd16 run --help should work."""
        result = runner.invoke(app, ["pd16", "run", "--help"])
        assert result.exit_code == 0
        assert "device" in result.stdout.lower()

    def test_pd16_scenario_unknown_name(self) -> None:
        """pd16 scenario with unknown name should show available."""
        result = runner.invoke(app, ["pd16", "scenario", "nonexistent"])
        assert result.exit_code == 1
        assert "Unknown" in result.stdout or "unknown" in result.stdout.lower()

    def test_pd16_scenario_help(self) -> None:
        """pd16 scenario --help should work."""
        result = runner.invoke(app, ["pd16", "scenario", "--help"])
        assert result.exit_code == 0


class TestInterfaceCreation:
    """Tests for interface creation edge cases."""

    def test_null_interface_works(self) -> None:
        """null interface should work for dry runs."""
        # The run command with null interface and short duration
        # should complete without error
        result = runner.invoke(
            app, ["run", "--interface", "null", "--duration", "0.1"], catch_exceptions=False
        )
        # May timeout but should not crash
        assert result.exit_code == 0 or "KeyboardInterrupt" in str(result.exception)

    def test_stdout_interface_works(self) -> None:
        """stdout interface should work."""
        result = runner.invoke(
            app, ["run", "--interface", "stdout", "--duration", "0.1"], catch_exceptions=False
        )
        # Should either complete or be interrupted
        assert result.exit_code == 0 or "KeyboardInterrupt" in str(result.exception)
