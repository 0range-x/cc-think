"""Logging system for cc-think."""

from __future__ import annotations

import logging
import os
from pathlib import Path


def get_log_dir() -> Path:
    """Get log directory, supporting XDG Base Directory specification."""
    if xdg_state := os.environ.get("XDG_STATE_HOME"):
        return Path(xdg_state) / "cc-think"
    return Path.home() / ".local/state/cc-think"


def setup_logger(name: str = "cc_think", level: str = "INFO") -> logging.Logger:
    """
    Set up logger with file handler.

    Args:
        name: Logger name
        level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))

    # Avoid duplicate handlers
    if logger.handlers:
        return logger

    # File handler
    log_dir = get_log_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "cc-think.log"

    fh = logging.FileHandler(log_file)
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(
        logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    )
    logger.addHandler(fh)

    return logger
