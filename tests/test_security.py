"""Tests for security module."""

import os
import stat
from pathlib import Path

from src.cc_think.security import (
    check_file_permissions,
    validate_command_path,
    check_bypass_env,
)


def test_check_file_permissions_nonexistent(temp_dir):
    """Test checking permissions on non-existent file."""
    path = temp_dir / "nonexistent.txt"
    warnings = check_file_permissions(path)
    assert warnings == []


def test_check_file_permissions_world_writable(temp_dir):
    """Test detection of world-writable files."""
    path = temp_dir / "test.txt"
    path.write_text("test")
    path.chmod(0o666)  # world-writable

    warnings = check_file_permissions(path)
    assert len(warnings) == 1
    assert "world-writable" in warnings[0]


def test_check_file_permissions_safe(temp_dir):
    """Test safe file permissions."""
    path = temp_dir / "test.txt"
    path.write_text("test")
    path.chmod(0o644)  # safe permissions

    warnings = check_file_permissions(path)
    assert warnings == []


def test_validate_command_path_nonexistent():
    """Test validation of non-existent command."""
    is_valid, reason = validate_command_path("/nonexistent/command")
    assert not is_valid
    assert "does not exist" in reason


def test_validate_command_path_system(temp_dir):
    """Test validation of system path command."""
    # Create a mock executable in /usr/bin (simulated)
    is_valid, reason = validate_command_path("/usr/bin/ls")
    assert is_valid


def test_validate_command_path_outside_system(temp_dir):
    """Test validation of command outside system paths."""
    cmd = temp_dir / "mycommand"
    cmd.write_text("#!/bin/sh\necho test")
    cmd.chmod(0o755)

    is_valid, reason = validate_command_path(str(cmd))
    assert is_valid
    assert "outside system paths" in reason


def test_check_bypass_env_not_set():
    """Test bypass check when not set."""
    if "CC_THINK_BYPASS" in os.environ:
        del os.environ["CC_THINK_BYPASS"]
    assert not check_bypass_env()


def test_check_bypass_env_set(monkeypatch):
    """Test bypass check when set."""
    monkeypatch.setenv("CC_THINK_BYPASS", "1")
    assert check_bypass_env()


def test_check_bypass_env_wrong_value(monkeypatch):
    """Test bypass check with wrong value."""
    monkeypatch.setenv("CC_THINK_BYPASS", "0")
    assert not check_bypass_env()
