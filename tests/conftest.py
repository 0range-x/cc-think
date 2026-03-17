"""Pytest configuration and fixtures."""

import pytest
import tempfile
import shutil
from pathlib import Path

from src.cc_think.config import AppConfig, AgentConfig


@pytest.fixture
def temp_dir():
    """Create a temporary directory for testing."""
    tmpdir = Path(tempfile.mkdtemp())
    yield tmpdir
    shutil.rmtree(tmpdir, ignore_errors=True)


@pytest.fixture
def mock_config(temp_dir):
    """Create a mock configuration for testing."""
    return AppConfig(
        shims_dir=str(temp_dir / "shims"),
        plan_dir=str(temp_dir / "plans"),
        claude=AgentConfig(command="/usr/bin/claude"),
        codex=AgentConfig(command="/usr/bin/codex"),
    )


@pytest.fixture
def mock_home(temp_dir, monkeypatch):
    """Mock home directory."""
    home = temp_dir / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return home
