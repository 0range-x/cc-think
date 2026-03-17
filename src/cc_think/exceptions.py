"""Custom exception classes for cc-think."""

from __future__ import annotations


class CCThinkError(Exception):
    """Base exception class for all cc-think errors."""

    exit_code = 1


class ConfigError(CCThinkError):
    """Configuration related errors."""

    exit_code = 2


class CommandExecutionError(CCThinkError):
    """Command execution failed."""

    exit_code = 3


class UserCancelledError(CCThinkError):
    """User cancelled the operation."""

    exit_code = 4


class PermissionError(CCThinkError):
    """Permission error."""

    exit_code = 5


class SecurityError(CCThinkError):
    """Security check failed."""

    exit_code = 10
