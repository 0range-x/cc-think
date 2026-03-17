"""Tests for interactive module."""

from src.cc_think.interactive import _analysis_to_editable, _editable_to_analysis


def test_analysis_to_editable():
    """Test converting analysis to editable format."""
    analysis = {
        "restated_task": "Test task",
        "recommended_mode": "strict",
        "confidence": 80,
        "needs_confirmation": True,
        "goals": ["Goal 1", "Goal 2"],
        "risks": ["Risk 1"],
        "execution_plan": ["Step 1", "Step 2"],
    }

    editable = _analysis_to_editable(analysis)

    assert "RESTATED_TASK:" in editable
    assert "Test task" in editable
    assert "GOALS:" in editable
    assert "- Goal 1" in editable
    assert "- Goal 2" in editable
    assert "RISKS:" in editable
    assert "- Risk 1" in editable


def test_editable_to_analysis():
    """Test parsing edited text back to analysis."""
    original = {
        "restated_task": "Original task",
        "goals": ["Goal 1"],
        "risks": [],
    }

    edited_content = """
# Comment line
RESTATED_TASK:
Modified task

GOALS:
- Modified goal 1
- New goal 2

RISKS:
- New risk 1
"""

    result = _editable_to_analysis(edited_content, original)

    assert result["restated_task"] == "Modified task"
    assert len(result["goals"]) == 2
    assert "Modified goal 1" in result["goals"]
    assert "New goal 2" in result["goals"]
    assert len(result["risks"]) == 1
    assert "New risk 1" in result["risks"]


def test_editable_preserves_other_fields():
    """Test that editing preserves fields not in the editable format."""
    original = {
        "restated_task": "Task",
        "goals": ["Goal"],
        "custom_field": "should be preserved",
    }

    edited_content = """
RESTATED_TASK:
Modified task

GOALS:
- Modified goal
"""

    result = _editable_to_analysis(edited_content, original)

    assert result["restated_task"] == "Modified task"
    assert result["custom_field"] == "should be preserved"
