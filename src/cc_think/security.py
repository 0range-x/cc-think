"""Security checks for cc-think."""

from __future__ import annotations

import os
import stat
from pathlib import Path


def check_file_permissions(path: Path) -> list[str]:
    """
    Check file permissions for security issues.

    Args:
        path: Path to check

    Returns:
        List of warning messages (empty if no issues)
    """
    warnings = []
    if not path.exists():
        return warnings

    st = path.stat()

    # Check if world-writable
    if st.st_mode & stat.S_IWOTH:
        warnings.append(f"{path} is world-writable (permissions: {oct(st.st_mode)[-3:]})")

    # Check if owned by another user
    if st.st_uid != os.getuid():
        warnings.append(f"{path} is owned by another user (uid: {st.st_uid}, current: {os.getuid()})")

    return warnings


def validate_command_path(command: str) -> tuple[bool, str]:
    """
    Validate that a command path is safe to execute.

    Args:
        command: Command path to validate

    Returns:
        Tuple of (is_valid, reason)
    """
    path = Path(command)

    # Check if file exists
    if not path.exists():
        return False, f"Command does not exist: {command}"

    # Check if executable
    if not os.access(path, os.X_OK):
        return False, f"Command is not executable: {command}"

    # Check if in system paths (more secure)
    system_paths = ["/usr/bin", "/usr/local/bin", "/opt/homebrew/bin", "/opt/local/bin"]
    resolved = path.resolve()
    is_system = any(str(resolved).startswith(p) for p in system_paths)

    if not is_system:
        return True, f"Command is outside system paths: {command}"

    return True, "OK"


def check_bypass_env() -> bool:
    """
    Check if CC_THINK_BYPASS environment variable is set.

    Returns:
        True if bypass is enabled
    """
    return os.environ.get("CC_THINK_BYPASS") == "1"
