"""Tests for configuration module."""

from pathlib import Path

from src.cc_think.config import (
    AppConfig,
    AgentConfig,
    load_config,
    _normalize_agent,
    _merge_lists,
)


def test_default_config():
    """Test default configuration values."""
    config = AppConfig()
    assert config.default_agent == "claude"
    assert config.plan_dir == ".cc-think/plans"
    assert config.interactive_guard is True
    assert "auth" in config.strict_keywords


def test_merge_lists_none():
    """Test merging lists with None override."""
    base = ["a", "b", "c"]
    result = _merge_lists(base, None)
    assert result == base


def test_merge_lists_override():
    """Test merging lists with override."""
    base = ["a", "b", "c"]
    override = ["x", "y"]
    result = _merge_lists(base, override)
    assert result == ["x", "y"]


def test_merge_lists_empty_override():
    """Test merging lists with empty override."""
    base = ["a", "b", "c"]
    override = []
    result = _merge_lists(base, override)
    assert result == base


def test_normalize_agent_default():
    """Test normalizing agent with default command."""
    agent = _normalize_agent({}, "/usr/bin/claude")
    assert agent.command == "/usr/bin/claude"
    assert agent.model is None
    assert agent.extra_args == []


def test_normalize_agent_with_data():
    """Test normalizing agent with custom data."""
    data = {
        "command": "/custom/path/claude",
        "model": "opus",
        "extra_args": ["--verbose"],
    }
    agent = _normalize_agent(data, "/usr/bin/claude")
    assert agent.command == "/custom/path/claude"
    assert agent.model == "opus"
    assert agent.extra_args == ["--verbose"]


def test_load_config_no_files(temp_dir):
    """Test loading config when no files exist."""
    config, path = load_config(temp_dir)
    assert isinstance(config, AppConfig)
    assert path is None


def test_load_config_local_file(temp_dir):
    """Test loading config from local file."""
    config_file = temp_dir / ".ccthink.toml"
    config_file.write_text("""
default_agent = "codex"
plan_dir = "custom-plans"
strict_keywords = ["test"]
""")

    config, path = load_config(temp_dir)
    assert config.default_agent == "codex"
    assert config.plan_dir == "custom-plans"
    assert config.strict_keywords == ["test"]
    assert path == config_file


def test_load_config_pyproject(temp_dir):
    """Test loading config from pyproject.toml."""
    pyproject = temp_dir / "pyproject.toml"
    pyproject.write_text("""
[tool.ccthink]
default_agent = "codex"
plan_dir = "custom-plans"
""")

    config, path = load_config(temp_dir)
    assert config.default_agent == "codex"
    assert config.plan_dir == "custom-plans"
    assert path == pyproject
