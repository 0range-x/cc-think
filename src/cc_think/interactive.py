"""Interactive editing for cc-think."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .logger import setup_logger

logger = setup_logger()


def edit_analysis_interactive(analysis: dict[str, Any]) -> dict[str, Any] | None:
    """
    Open analysis in editor for interactive editing.

    Args:
        analysis: Analysis dictionary

    Returns:
        Modified analysis or None if cancelled
    """
    # Create a human-readable format for editing
    editable_content = _analysis_to_editable(analysis)

    # Get editor from environment or use default
    import os
    editor = os.environ.get("EDITOR", os.environ.get("VISUAL", "vim"))

    # Create temporary file
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(editable_content)
        temp_path = Path(f.name)

    try:
        # Open editor
        logger.info(f"Opening editor: {editor} {temp_path}")
        result = subprocess.run([editor, str(temp_path)], check=False)

        if result.returncode != 0:
            logger.warning(f"Editor exited with code {result.returncode}")
            return None

        # Read modified content
        modified_content = temp_path.read_text(encoding="utf-8")

        # Parse back to analysis dict
        modified_analysis = _editable_to_analysis(modified_content, analysis)

        return modified_analysis

    finally:
        # Clean up temp file
        temp_path.unlink(missing_ok=True)


def _analysis_to_editable(analysis: dict[str, Any]) -> str:
    """Convert analysis dict to editable text format."""
    lines = [
        "# Edit the analysis below. Lines starting with # are comments.",
        "# Save and exit to continue, or exit without saving to cancel.",
        "",
        "RESTATED_TASK:",
        analysis.get("restated_task", ""),
        "",
        "RECOMMENDED_MODE:",
        analysis.get("recommended_mode", "strict"),
        "",
        "CONFIDENCE:",
        str(analysis.get("confidence", 50)),
        "",
        "NEEDS_CONFIRMATION:",
        "yes" if analysis.get("needs_confirmation", True) else "no",
        "",
        "GOALS:",
    ]

    for goal in analysis.get("goals", []):
        lines.append(f"- {goal}")

    lines.extend(["", "CONSTRAINTS:"])
    for constraint in analysis.get("constraints", []):
        lines.append(f"- {constraint}")

    lines.extend(["", "ASSUMPTIONS:"])
    for assumption in analysis.get("assumptions", []):
        lines.append(f"- {assumption}")

    lines.extend(["", "UNKNOWNS:"])
    for unknown in analysis.get("unknowns", []):
        lines.append(f"- {unknown}")

    lines.extend(["", "RISKS:"])
    for risk in analysis.get("risks", []):
        lines.append(f"- {risk}")

    lines.extend(["", "EXECUTION_PLAN:"])
    for step in analysis.get("execution_plan", []):
        lines.append(f"- {step}")

    return "\n".join(lines)


def _editable_to_analysis(content: str, original: dict[str, Any]) -> dict[str, Any]:
    """Parse edited text back to analysis dict."""
    lines = content.split("\n")
    analysis = original.copy()

    current_section = None
    current_items = []

    for line in lines:
        line = line.strip()

        # Skip comments and empty lines
        if not line or line.startswith("#"):
            continue

        # Check for section headers
        if line.endswith(":") and not line.startswith("-"):
            # Save previous section
            if current_section:
                _save_section(analysis, current_section, current_items)

            # Start new section
            current_section = line[:-1].lower()
            current_items = []
            continue

        # Collect items for current section
        if current_section:
            if line.startswith("- "):
                current_items.append(line[2:])
            else:
                current_items.append(line)

    # Save last section
    if current_section:
        _save_section(analysis, current_section, current_items)

    return analysis


def _save_section(analysis: dict[str, Any], section: str, items: list[str]) -> None:
    """Save a section to the analysis dict."""
    if section == "restated_task":
        analysis["restated_task"] = " ".join(items)
    elif section == "recommended_mode":
        analysis["recommended_mode"] = items[0] if items else "strict"
    elif section == "confidence":
        try:
            analysis["confidence"] = int(items[0]) if items else 50
        except ValueError:
            analysis["confidence"] = 50
    elif section == "needs_confirmation":
        analysis["needs_confirmation"] = items[0].lower() in ("yes", "true", "1") if items else True
    elif section in ("goals", "constraints", "assumptions", "unknowns", "risks", "execution_plan"):
        analysis[section] = [item for item in items if item]
