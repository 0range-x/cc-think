"""Tests for CLI commands."""

import os
from pathlib import Path

from src.cc_think.cli import (
    handle_init,
    handle_status,
    should_use_strict_mode,
    _consume_positionals,
    _extract_proxy_task,
    CLAUDE_OPTIONS_WITH_VALUE,
)
from src.cc_think.config import AppConfig
from src.cc_think.exceptions import ConfigError

import pytest


def test_handle_init_creates_config(temp_dir):
    """Test that init creates a config file."""
    result = handle_init(temp_dir, force=False)
    assert result == 0
    assert (temp_dir / ".ccthink.toml").exists()


def test_handle_init_refuses_overwrite(temp_dir):
    """Test that init refuses to overwrite without force."""
    config_path = temp_dir / ".ccthink.toml"
    config_path.write_text("existing")

    with pytest.raises(ConfigError):
        handle_init(temp_dir, force=False)


def test_handle_init_force_overwrite(temp_dir):
    """Test that init overwrites with force flag."""
    config_path = temp_dir / ".ccthink.toml"
    config_path.write_text("existing")

    result = handle_init(temp_dir, force=True)
    assert result == 0
    assert "existing" not in config_path.read_text()


def test_should_use_strict_mode_forced():
    """Test strict mode when forced."""
    config = AppConfig()
    assert should_use_strict_mode("any task", config, forced=True)


def test_should_use_strict_mode_keyword_match():
    """Test strict mode with keyword match."""
    config = AppConfig(strict_keywords=["database", "auth"])
    assert should_use_strict_mode("migrate database schema", config, forced=False)
    assert should_use_strict_mode("update auth system", config, forced=False)


def test_should_use_strict_mode_no_match():
    """Test strict mode without keyword match."""
    config = AppConfig(strict_keywords=["database", "auth"])
    assert not should_use_strict_mode("fix typo in readme", config, forced=False)


def test_consume_positionals_simple():
    """Test consuming positional arguments."""
    argv = ["arg1", "arg2", "arg3"]
    result = _consume_positionals(argv, set())
    assert result == ["arg1", "arg2", "arg3"]


def test_consume_positionals_with_options():
    """Test consuming positionals with options."""
    argv = ["--model", "opus", "task", "--verbose"]
    result = _consume_positionals(argv, {"--model"})
    assert result == ["task"]


def test_consume_positionals_double_dash():
    """Test consuming positionals with double dash."""
    argv = ["--model", "opus", "--", "task", "--flag"]
    result = _consume_positionals(argv, {"--model"})
    assert result == ["task", "--flag"]


def test_extract_proxy_task_claude_simple():
    """Test extracting task from Claude arguments."""
    argv = ["fix the bug"]
    task = _extract_proxy_task("claude", argv, set())
    assert task == "fix the bug"


def test_extract_proxy_task_claude_with_options():
    """Test extracting task from Claude with options."""
    argv = ["--model", "opus", "fix the bug"]
    task = _extract_proxy_task("claude", argv, CLAUDE_OPTIONS_WITH_VALUE)
    assert task == "fix the bug"


def test_extract_proxy_task_passthrough():
    """Test extracting task with passthrough command."""
    argv = ["help"]
    task = _extract_proxy_task("claude", argv, {"help"})
    assert task is None


def test_extract_proxy_task_codex_exec():
    """Test extracting task from Codex exec."""
    argv = ["exec", "fix the bug"]
    task = _extract_proxy_task("codex", argv, set())
    assert task == "fix the bug"


def test_extract_proxy_task_codex_other_subcommand():
    """Test extracting task from Codex non-exec subcommand."""
    argv = ["review", "file.py"]
    task = _extract_proxy_task("codex", argv, set())
    assert task is None
