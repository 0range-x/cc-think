from __future__ import annotations

ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "restated_task": {"type": "string"},
        "goals": {"type": "array", "items": {"type": "string"}},
        "constraints": {"type": "array", "items": {"type": "string"}},
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "unknowns": {"type": "array", "items": {"type": "string"}},
        "risks": {"type": "array", "items": {"type": "string"}},
        "execution_plan": {"type": "array", "items": {"type": "string"}},
        "needs_confirmation": {"type": "boolean"},
        "recommended_mode": {
            "type": "string",
            "enum": ["fast", "strict", "research"],
        },
        "confidence": {"type": "integer", "minimum": 0, "maximum": 100},
    },
    "required": [
        "restated_task",
        "goals",
        "constraints",
        "assumptions",
        "unknowns",
        "risks",
        "execution_plan",
        "needs_confirmation",
        "recommended_mode",
        "confidence",
    ],
    "additionalProperties": False,
}


def build_analysis_prompt(task: str, strict: bool) -> str:
    mode = "strict" if strict else "fast"
    return f"""You are a planning layer in front of a coding agent.

Your job is to think before any implementation happens.
Do not write code. Do not start execution. Produce a structured analysis only.

Task:
{task}

Requirements:
- Restate the user's request in precise engineering terms.
- Identify goals, constraints, assumptions, missing information, and risks.
- Produce a short, ordered execution plan.
- If the task is underspecified or risky, set needs_confirmation=true.
- Choose recommended_mode as one of: fast, strict, research.
- Current wrapper preference: {mode}.
- Be concise and concrete.
"""


def build_execution_prompt(task: str, analysis: dict, strict: bool) -> str:
    strict_instructions = (
        "Use a careful execution style. Validate assumptions against the codebase before editing."
        if strict
        else "Work efficiently, but still verify assumptions before editing."
    )
    rendered_plan = "\n".join(f"{index}. {item}" for index, item in enumerate(analysis["execution_plan"], start=1))
    rendered_unknowns = "\n".join(f"- {item}" for item in analysis["unknowns"]) or "- None called out."
    rendered_risks = "\n".join(f"- {item}" for item in analysis["risks"]) or "- None called out."
    return f"""You are now in execution mode for this task:

{task}

Pre-execution analysis:
- Restated task: {analysis["restated_task"]}
- Goals: {", ".join(analysis["goals"]) or "None"}
- Constraints: {", ".join(analysis["constraints"]) or "None"}
- Assumptions: {", ".join(analysis["assumptions"]) or "None"}
- Unknowns:
{rendered_unknowns}
- Risks:
{rendered_risks}

Execution plan:
{rendered_plan}

Execution rules:
- {strict_instructions}
- Follow the plan unless new codebase evidence forces a change.
- If a major assumption proves false, pause and explain the mismatch before making broad changes.
- Keep the user informed of meaningful progress.
"""


def render_markdown_report(task: str, analysis: dict, strict: bool) -> str:
    lines = [
        f"# cc-think analysis",
        "",
        f"## Task",
        task,
        "",
        "## Restated task",
        analysis["restated_task"],
        "",
        f"## Mode",
        f"- Wrapper strict mode: {'on' if strict else 'off'}",
        f"- Recommended mode: {analysis['recommended_mode']}",
        f"- Confidence: {analysis['confidence']}/100",
        f"- Needs confirmation: {'yes' if analysis['needs_confirmation'] else 'no'}",
        "",
    ]
    for key, title in (
        ("goals", "Goals"),
        ("constraints", "Constraints"),
        ("assumptions", "Assumptions"),
        ("unknowns", "Unknowns"),
        ("risks", "Risks"),
        ("execution_plan", "Execution plan"),
    ):
        lines.append(f"## {title}")
        values = analysis.get(key, [])
        if values:
            lines.extend(f"- {value}" for value in values)
        else:
            lines.append("- None")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_interactive_guard_prompt(strict_keywords: list[str]) -> str:
    keywords = ", ".join(strict_keywords)
    return f"""You are running behind cc-think, a think-first wrapper.

Before you make edits, run write commands, or take irreversible actions, first do a short planning pass in the conversation:
- Restate the task precisely.
- Call out constraints and assumptions.
- List key risks.
- Propose a short execution plan.

If the task is underspecified, risky, or touches areas like {keywords}, pause for confirmation before broad changes.
Do not skip the planning pass just because the task sounds straightforward.
Keep the planning concise and concrete.
"""
