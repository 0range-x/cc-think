"""History management for cc-think."""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from .logger import setup_logger

logger = setup_logger()


@dataclass
class HistoryEntry:
    """A single history entry."""

    id: str  # timestamp-based ID
    timestamp: str  # ISO format
    task: str
    agent: str
    mode: str  # "strict" or "transparent"
    analysis: dict[str, Any]
    executed: bool
    success: bool | None  # None if not executed, True/False if executed
    plan_path: str | None
    execution_time: float | None  # seconds


def get_history_file() -> Path:
    """Get the history JSON file path."""
    from .logger import get_log_dir

    history_dir = get_log_dir()
    history_dir.mkdir(parents=True, exist_ok=True)
    return history_dir / "history.jsonl"


def add_history_entry(
    task: str,
    agent: str,
    mode: str,
    analysis: dict[str, Any],
    executed: bool = False,
    success: bool | None = None,
    plan_path: str | None = None,
    execution_time: float | None = None,
) -> str:
    """
    Add a new history entry.

    Args:
        task: The task description
        agent: Agent name (claude/codex)
        mode: Mode (strict/transparent)
        analysis: Analysis result
        executed: Whether the task was executed
        success: Execution result (None if not executed)
        plan_path: Path to saved plan
        execution_time: Execution time in seconds

    Returns:
        Entry ID
    """
    now = datetime.now()
    entry_id = now.strftime("%Y%m%d-%H%M%S")
    timestamp = now.isoformat()

    entry = HistoryEntry(
        id=entry_id,
        timestamp=timestamp,
        task=task,
        agent=agent,
        mode=mode,
        analysis=analysis,
        executed=executed,
        success=success,
        plan_path=plan_path,
        execution_time=execution_time,
    )

    history_file = get_history_file()
    with history_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")

    logger.info(f"Added history entry: {entry_id}")
    return entry_id


def load_history(limit: int | None = None, failed_only: bool = False) -> list[HistoryEntry]:
    """
    Load history entries.

    Args:
        limit: Maximum number of entries to return (most recent first)
        failed_only: Only return failed executions

    Returns:
        List of history entries
    """
    history_file = get_history_file()
    if not history_file.exists():
        return []

    entries = []
    with history_file.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                data = json.loads(line)
                entry = HistoryEntry(**data)
                if failed_only and (not entry.executed or entry.success):
                    continue
                entries.append(entry)
            except (json.JSONDecodeError, TypeError) as e:
                logger.warning(f"Failed to parse history entry: {e}")
                continue

    # Most recent first
    entries.reverse()

    if limit:
        entries = entries[:limit]

    return entries


def get_history_entry(entry_id: str) -> HistoryEntry | None:
    """
    Get a specific history entry by ID.

    Args:
        entry_id: Entry ID

    Returns:
        History entry or None if not found
    """
    history_file = get_history_file()
    if not history_file.exists():
        return None

    with history_file.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                data = json.loads(line)
                if data.get("id") == entry_id:
                    return HistoryEntry(**data)
            except (json.JSONDecodeError, TypeError):
                continue

    return None


def update_history_entry(entry_id: str, executed: bool, success: bool, execution_time: float) -> bool:
    """
    Update a history entry with execution results.

    Args:
        entry_id: Entry ID
        executed: Whether executed
        success: Execution result
        execution_time: Execution time in seconds

    Returns:
        True if updated successfully
    """
    history_file = get_history_file()
    if not history_file.exists():
        return False

    lines = []
    updated = False

    with history_file.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                data = json.loads(line)
                if data.get("id") == entry_id:
                    data["executed"] = executed
                    data["success"] = success
                    data["execution_time"] = execution_time
                    updated = True
                lines.append(json.dumps(data, ensure_ascii=False) + "\n")
            except (json.JSONDecodeError, TypeError):
                lines.append(line)

    if updated:
        with history_file.open("w", encoding="utf-8") as f:
            f.writelines(lines)
        logger.info(f"Updated history entry: {entry_id}")

    return updated
