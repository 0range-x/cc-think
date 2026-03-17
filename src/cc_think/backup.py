"""Backup management for cc-think."""

from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path

from .logger import setup_logger

logger = setup_logger()


def get_backup_dir() -> Path:
    """Get backup directory, supporting XDG Base Directory specification."""
    if xdg_state := os.environ.get("XDG_STATE_HOME"):
        return Path(xdg_state) / "cc-think/backups"
    return Path.home() / ".local/state/cc-think/backups"


def backup_file(file_path: Path) -> Path | None:
    """
    Backup a file before modification.

    Args:
        file_path: Path to file to backup

    Returns:
        Path to backup file, or None if file doesn't exist
    """
    if not file_path.exists():
        return None

    backup_dir = get_backup_dir()
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"{file_path.name}.{timestamp}.backup"
    backup_path = backup_dir / backup_name

    shutil.copy2(file_path, backup_path)
    logger.info(f"Backed up {file_path} to {backup_path}")

    # Cleanup old backups (keep most recent 5)
    cleanup_old_backups(file_path.name)

    return backup_path


def cleanup_old_backups(filename: str, keep: int = 5) -> None:
    """
    Clean up old backup files, keeping only the most recent N.

    Args:
        filename: Original filename to find backups for
        keep: Number of backups to keep
    """
    backup_dir = get_backup_dir()
    if not backup_dir.exists():
        return

    # Find all backups for this file
    backups = sorted(
        backup_dir.glob(f"{filename}.*.backup"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    # Remove old backups
    for old_backup in backups[keep:]:
        old_backup.unlink()
        logger.info(f"Removed old backup: {old_backup}")


def list_backups() -> list[Path]:
    """
    List all backup files.

    Returns:
        List of backup file paths, sorted by modification time (newest first)
    """
    backup_dir = get_backup_dir()
    if not backup_dir.exists():
        return []

    backups = sorted(
        backup_dir.glob("*.backup"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return backups
