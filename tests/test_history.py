"""Tests for history module."""

import json
from pathlib import Path

from src.cc_think.history import (
    add_history_entry,
    load_history,
    get_history_entry,
    update_history_entry,
    get_history_file,
)


def test_add_history_entry(temp_dir, monkeypatch):
    """Test adding a history entry."""
    monkeypatch.setenv("XDG_STATE_HOME", str(temp_dir))

    analysis = {
        "restated_task": "Test task",
        "goals": ["Goal 1"],
        "risks": ["Risk 1"],
    }

    entry_id = add_history_entry(
        task="Test task",
        agent="claude",
        mode="strict",
        analysis=analysis,
        executed=False,
    )

    assert entry_id is not None
    assert len(entry_id) > 0

    # Check file was created
    history_file = get_history_file()
    assert history_file.exists()


def test_load_history(temp_dir, monkeypatch):
    """Test loading history entries."""
    monkeypatch.setenv("XDG_STATE_HOME", str(temp_dir))

    # Add multiple entries
    for i in range(5):
        add_history_entry(
            task=f"Task {i}",
            agent="claude",
            mode="strict",
            analysis={"restated_task": f"Task {i}"},
            executed=i % 2 == 0,
            success=i % 2 == 0,
        )

    # Load all
    entries = load_history()
    assert len(entries) == 5

    # Load with limit
    entries = load_history(limit=3)
    assert len(entries) == 3

    # Load failed only
    entries = load_history(failed_only=True)
    assert len(entries) == 0  # No failures in this test


def test_get_history_entry(temp_dir, monkeypatch):
    """Test getting a specific history entry."""
    monkeypatch.setenv("XDG_STATE_HOME", str(temp_dir))

    analysis = {"restated_task": "Test task"}
    entry_id = add_history_entry(
        task="Test task",
        agent="claude",
        mode="strict",
        analysis=analysis,
    )

    entry = get_history_entry(entry_id)
    assert entry is not None
    assert entry.id == entry_id
    assert entry.task == "Test task"
    assert entry.agent == "claude"


def test_update_history_entry(temp_dir, monkeypatch):
    """Test updating a history entry."""
    monkeypatch.setenv("XDG_STATE_HOME", str(temp_dir))

    entry_id = add_history_entry(
        task="Test task",
        agent="claude",
        mode="strict",
        analysis={"restated_task": "Test"},
        executed=False,
    )

    # Update with execution results
    success = update_history_entry(entry_id, executed=True, success=True, execution_time=10.5)
    assert success

    # Verify update
    entry = get_history_entry(entry_id)
    assert entry.executed is True
    assert entry.success is True
    assert entry.execution_time == 10.5


def test_load_history_empty(temp_dir, monkeypatch):
    """Test loading history when no entries exist."""
    monkeypatch.setenv("XDG_STATE_HOME", str(temp_dir))

    entries = load_history()
    assert entries == []
