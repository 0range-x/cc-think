from __future__ import annotations

import argparse
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
import os

from .config import AppConfig, AgentConfig, GLOBAL_CONFIG_PATH, load_config
from .prompts import (
    ANALYSIS_SCHEMA,
    build_analysis_prompt,
    build_execution_prompt,
    build_interactive_guard_prompt,
    render_markdown_report,
)
from .exceptions import (
    CCThinkError,
    ConfigError,
    CommandExecutionError,
    UserCancelledError,
    SecurityError,
)
from .logger import setup_logger
from .security import check_file_permissions, validate_command_path, check_bypass_env
from .backup import backup_file, get_backup_dir, list_backups
from .history import add_history_entry, load_history, get_history_entry, update_history_entry
from .interactive import edit_analysis_interactive

logger = setup_logger()


SHELL_SNIPPET_START = "# >>> cc-think >>>"
SHELL_SNIPPET_END = "# <<< cc-think <<<"
CLAUDE_OPTIONS_WITH_VALUE = {
    "--add-dir",
    "--agent",
    "--agents",
    "--allowedTools",
    "--allowed-tools",
    "--append-system-prompt",
    "--betas",
    "--debug",
    "--debug-file",
    "--disallowedTools",
    "--disallowed-tools",
    "--effort",
    "--fallback-model",
    "--file",
    "--from-pr",
    "--input-format",
    "--json-schema",
    "--max-budget-usd",
    "--mcp-config",
    "--model",
    "--output-format",
    "--permission-mode",
    "--plugin-dir",
    "--resume",
    "--session-id",
    "--setting-sources",
    "--settings",
    "--system-prompt",
    "--tmux",
    "--tools",
    "--worktree",
    "-d",
    "-r",
    "-w",
}
CODEX_OPTIONS_WITH_VALUE = {
    "--config",
    "--image",
    "--model",
    "--local-provider",
    "--profile",
    "--sandbox",
    "--ask-for-approval",
    "--cd",
    "--add-dir",
    "-c",
    "-i",
    "-m",
    "-p",
    "-s",
    "-a",
    "-C",
    "-o",
    "--output-last-message",
}
CODEX_SUBCOMMANDS = {
    "exec",
    "review",
    "login",
    "logout",
    "mcp",
    "mcp-server",
    "app-server",
    "app",
    "completion",
    "sandbox",
    "debug",
    "apply",
    "resume",
    "fork",
    "cloud",
    "features",
    "help",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cc-think",
        description="Think-first wrapper for Claude Code and Codex.",
    )
    parser.add_argument("--config", help="Path to ccthink TOML config.")
    parser.add_argument("--agent", choices=["claude", "codex"], help="Override default agent.")
    parser.add_argument("--cwd", default=".", help="Working directory for the wrapped agent.")
    parser.add_argument("--strict", action="store_true", help="Force strict planning mode.")
    parser.add_argument("--dry-run", action="store_true", help="Print wrapped commands without executing them.")
    parser.add_argument(
        "--analysis-timeout",
        type=int,
        default=300,
        help="Timeout in seconds for the analysis phase.",
    )
    parser.add_argument(
        "--execution-timeout",
        type=int,
        help="Optional timeout in seconds for non-interactive execution.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="Only run the analysis phase.")
    analyze.add_argument("task", help="Task to analyze.")
    analyze.add_argument("--json", action="store_true", help="Print raw JSON analysis.")

    run = subparsers.add_parser("run", help="Analyze first, then optionally execute.")
    run.add_argument("task", help="Task to execute.")
    run.add_argument("-y", "--yes", action="store_true", help="Skip confirmation prompt after analysis.")
    run.add_argument(
        "--non-interactive",
        action="store_true",
        help="Execute wrapped agent in one-shot mode instead of interactive mode.",
    )
    run.add_argument(
        "--interactive",
        action="store_true",
        help="Edit the analysis plan before execution.",
    )

    init_cmd = subparsers.add_parser("init", help="Write an example .ccthink.toml file.")
    init_cmd.add_argument("--force", action="store_true", help="Overwrite an existing config.")

    install = subparsers.add_parser("install", help="Install transparent shims for claude/codex.")
    install.add_argument("--force", action="store_true", help="Overwrite shell snippet and config if needed.")

    subparsers.add_parser("status", help="Show install/config status.")

    subparsers.add_parser("doctor", help="Diagnose installation and security issues.")

    uninstall = subparsers.add_parser("uninstall", help="Uninstall cc-think shims and configuration.")
    uninstall.add_argument("-y", "--yes", action="store_true", help="Skip confirmation prompt.")

    history = subparsers.add_parser("history", help="Show analysis history.")
    history.add_argument("--limit", type=int, default=10, help="Number of entries to show (default: 10)")
    history.add_argument("--failed", action="store_true", help="Show only failed executions")

    show = subparsers.add_parser("show", help="Show details of a specific history entry.")
    show.add_argument("entry_id", help="History entry ID")

    replay = subparsers.add_parser("replay", help="Replay a history entry.")
    replay.add_argument("entry_id", help="History entry ID")
    replay.add_argument("-y", "--yes", action="store_true", help="Skip confirmation")

    stats = subparsers.add_parser("stats", help="Show usage statistics.")
    stats.add_argument("--cost", action="store_true", help="Estimate costs")
    stats.add_argument("--month", help="Filter by month (YYYY-MM)")

    proxy = subparsers.add_parser("proxy", help=argparse.SUPPRESS)
    proxy.add_argument("proxy_agent", choices=["claude", "codex"])
    proxy.add_argument("proxy_args", nargs=argparse.REMAINDER)
    return parser


def resolve_agent(config: AppConfig, name: str) -> AgentConfig:
    if name == "claude":
        return config.claude
    return config.codex


def should_use_strict_mode(task: str, config: AppConfig, forced: bool) -> bool:
    if forced:
        return True
    task_lower = task.lower()
    return any(keyword in task_lower for keyword in config.strict_keywords)


def ensure_plan_dir(cwd: Path, config: AppConfig) -> Path:
    plan_dir = cwd / config.plan_dir
    plan_dir.mkdir(parents=True, exist_ok=True)
    return plan_dir


def write_plan(cwd: Path, config: AppConfig, task: str, analysis: dict, strict: bool) -> Path:
    plan_dir = ensure_plan_dir(cwd, config)
    slug = "-".join(task.lower().split())[:48].strip("-") or "task"
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = plan_dir / f"{timestamp}-{slug}.md"
    path.write_text(render_markdown_report(task, analysis, strict), encoding="utf-8")
    return path


def _subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    env["CC_THINK_BYPASS"] = "1"
    return env


def run_subprocess(
    command: list[str],
    cwd: Path,
    capture_output: bool,
    timeout: int | None = None,
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            cwd=str(cwd),
            text=True,
            capture_output=capture_output,
            check=False,
            timeout=timeout,
            env=_subprocess_env(),
        )
    except subprocess.TimeoutExpired as exc:
        logger.error(f"Command timed out after {timeout}s")
        raise CommandExecutionError(
            f"command timed out after {timeout}s: {' '.join(shlex.quote(part) for part in command)}"
        ) from exc


def _build_analysis_command(agent_name: str, agent: AgentConfig, prompt: str, schema_path: Path | None) -> list[str]:
    if agent_name == "claude":
        command = [
            agent.command,
            "--print",
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(ANALYSIS_SCHEMA, ensure_ascii=True),
        ]
        if agent.model:
            command.extend(["--model", agent.model])
        command.extend(agent.extra_args)
        command.append(prompt)
        return command

    if schema_path is None:
        logger.error("schema_path is required for codex analysis")
        raise ConfigError("schema_path is required for codex analysis")
    command = [agent.command, "exec", "--skip-git-repo-check", "--output-schema", str(schema_path)]
    if agent.model:
        command.extend(["--model", agent.model])
    command.extend(agent.extra_args)
    command.append(prompt)
    return command


def run_analysis(
    agent_name: str,
    agent: AgentConfig,
    cwd: Path,
    task: str,
    strict: bool,
    dry_run: bool,
    timeout: int,
) -> tuple[dict | None, list[str]]:
    prompt = build_analysis_prompt(task, strict)
    schema_path: Path | None = None
    if agent_name == "codex":
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
            handle.write(json.dumps(ANALYSIS_SCHEMA, indent=2))
            schema_path = Path(handle.name)

    command = _build_analysis_command(agent_name, agent, prompt, schema_path)
    if dry_run:
        if schema_path is not None and schema_path.exists():
            schema_path.unlink()
        return None, command

    try:
        completed = run_subprocess(command, cwd, capture_output=True, timeout=timeout)
    finally:
        if schema_path is not None and schema_path.exists():
            schema_path.unlink()

    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or completed.stdout.strip() or "analysis command failed")

    raw = completed.stdout.strip()
    if agent_name == "codex":
        lines = [line for line in raw.splitlines() if line.strip()]
        raw = lines[-1] if lines else raw
    try:
        return json.loads(raw), command
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"failed to parse analysis JSON: {exc}\nRaw output:\n{raw}") from exc


def run_execution(
    agent_name: str,
    agent: AgentConfig,
    cwd: Path,
    task: str,
    analysis: dict,
    strict: bool,
    non_interactive: bool,
    dry_run: bool,
    timeout: int | None,
) -> list[str]:
    prompt = build_execution_prompt(task, analysis, strict)
    if agent_name == "claude":
        command = [agent.command]
        if non_interactive:
            command.append("--print")
        if agent.model:
            command.extend(["--model", agent.model])
        command.extend(agent.extra_args)
        command.append(prompt)
    else:
        if non_interactive:
            command = [agent.command, "exec", "--skip-git-repo-check"]
            if agent.model:
                command.extend(["--model", agent.model])
            command.extend(agent.extra_args)
            command.append(prompt)
        else:
            command = [agent.command]
            if agent.model:
                command.extend(["--model", agent.model])
            command.extend(agent.extra_args)
            command.append(prompt)

    if dry_run:
        return command

    completed = run_subprocess(
        command,
        cwd,
        capture_output=False,
        timeout=timeout if non_interactive else None,
    )
    if completed.returncode != 0:
        logger.error(f"Execution command failed with exit code {completed.returncode}")
        raise CommandExecutionError(f"execution command failed with exit code {completed.returncode}")
    return command


def print_analysis(analysis: dict) -> None:
    print(f"Restated task: {analysis['restated_task']}")
    print(f"Recommended mode: {analysis['recommended_mode']} | Confidence: {analysis['confidence']}/100")
    print(f"Needs confirmation: {'yes' if analysis['needs_confirmation'] else 'no'}")
    print("")
    for key, title in (
        ("goals", "Goals"),
        ("constraints", "Constraints"),
        ("assumptions", "Assumptions"),
        ("unknowns", "Unknowns"),
        ("risks", "Risks"),
        ("execution_plan", "Execution plan"),
    ):
        print(f"{title}:")
        values = analysis.get(key, [])
        if values:
            for value in values:
                print(f"  - {value}")
        else:
            print("  - None")
        print("")


def prompt_confirm() -> bool:
    try:
        answer = input("Proceed to execution? [y/N]: ").strip().lower()
    except EOFError:
        return False
    return answer in {"y", "yes"}


EXAMPLE_CONFIG = """default_agent = "claude"
plan_dir = ".cc-think/plans"
strict_keywords = ["auth", "payment", "migration", "security", "database", "production", "refactor"]
"""


def handle_init(cwd: Path, force: bool) -> int:
    logger.info(f"Initializing config in {cwd}")
    path = cwd / ".ccthink.toml"
    if path.exists() and not force:
        logger.warning(f"Config already exists at {path}")
        raise ConfigError(f"Config already exists at {path}. Use --force to overwrite.")
    path.write_text(EXAMPLE_CONFIG, encoding="utf-8")
    logger.info(f"Created config at {path}")
    print(f"Wrote example config to {path}")
    return 0


def _resolve_real_binary(binary_name: str, shims_dir: Path) -> str:
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        try:
            if Path(entry).expanduser().resolve() == shims_dir.resolve():
                continue
        except FileNotFoundError:
            continue
        candidate = Path(entry) / binary_name
        if candidate.exists() and os.access(candidate, os.X_OK):
            return str(candidate)
    discovered = shutil.which(binary_name)
    if discovered:
        return discovered
    logger.error(f"Could not find '{binary_name}' binary on PATH")
    raise ConfigError(f"Could not find a real '{binary_name}' binary on PATH.")


def _render_global_config(claude_bin: str, codex_bin: str) -> str:
    return f"""default_agent = "claude"
plan_dir = ".cc-think/plans"
shims_dir = "~/.local/share/cc-think/shims"
interactive_guard = true
install_shells = ["~/.zshrc"]
passthrough_commands = ["auth", "login", "logout", "help", "--help", "-h", "--version", "-v", "update", "upgrade", "doctor", "plugin", "plugins", "mcp", "completion", "sandbox", "debug", "cloud", "features", "app", "app-server"]
strict_keywords = ["auth", "payment", "migration", "security", "database", "production", "refactor", "delete", "billing", "permission"]

[claude]
command = "{claude_bin}"
extra_args = []

[codex]
command = "{codex_bin}"
extra_args = []
"""


def _shim_script(agent_name: str) -> str:
    return f"""#!/bin/sh
exec cc-think proxy {agent_name} -- "$@"
"""


def _shell_snippet(shims_dir: Path) -> str:
    return (
        f"{SHELL_SNIPPET_START}\n"
        f'export PATH="{shims_dir}:$PATH"\n'
        f"{SHELL_SNIPPET_END}\n"
    )


def _ensure_shell_snippet(rc_path: Path, shims_dir: Path, force: bool) -> None:
    rc_path.parent.mkdir(parents=True, exist_ok=True)
    existing = rc_path.read_text(encoding="utf-8") if rc_path.exists() else ""
    snippet = _shell_snippet(shims_dir)
    if SHELL_SNIPPET_START in existing and not force:
        return

    # Backup before modification
    if rc_path.exists():
        backup_file(rc_path)

    if SHELL_SNIPPET_START in existing and force:
        start = existing.index(SHELL_SNIPPET_START)
        end = existing.index(SHELL_SNIPPET_END) + len(SHELL_SNIPPET_END)
        updated = existing[:start].rstrip() + "\n" + snippet + existing[end:].lstrip("\n")
    else:
        updated = existing.rstrip() + ("\n\n" if existing.strip() else "") + snippet
    rc_path.write_text(updated, encoding="utf-8")


def handle_install(config: AppConfig, force: bool) -> int:
    logger.info("Starting installation")
    shims_dir = Path(config.shims_dir).expanduser()
    shims_dir.mkdir(parents=True, exist_ok=True)
    claude_bin = _resolve_real_binary("claude", shims_dir)
    codex_bin = _resolve_real_binary("codex", shims_dir)

    GLOBAL_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Backup global config before modification
    if GLOBAL_CONFIG_PATH.exists():
        backup_file(GLOBAL_CONFIG_PATH)

    if GLOBAL_CONFIG_PATH.exists() and not force:
        current = GLOBAL_CONFIG_PATH.read_text(encoding="utf-8")
        if "command =" not in current:
            GLOBAL_CONFIG_PATH.write_text(_render_global_config(claude_bin, codex_bin), encoding="utf-8")
    else:
        GLOBAL_CONFIG_PATH.write_text(_render_global_config(claude_bin, codex_bin), encoding="utf-8")

    for agent_name in ("claude", "codex"):
        shim_path = shims_dir / agent_name
        shim_path.write_text(_shim_script(agent_name), encoding="utf-8")
        shim_path.chmod(0o755)
        logger.info(f"Created shim: {shim_path}")

    for shell_path in config.install_shells:
        rc_path = Path(shell_path).expanduser()
        _ensure_shell_snippet(rc_path, shims_dir, force)
        logger.info(f"Updated shell rc: {rc_path}")

    logger.info(f"Installation complete: {shims_dir}")
    print(f"Installed shims to {shims_dir}")
    print(f"Wrote global config to {GLOBAL_CONFIG_PATH}")
    print("Restart your shell or run:")
    print(f'export PATH="{shims_dir}:$PATH"')
    return 0


def handle_history(limit: int, failed_only: bool) -> int:
    """Show analysis history."""
    logger.info(f"Loading history (limit={limit}, failed_only={failed_only})")
    entries = load_history(limit=limit, failed_only=failed_only)

    if not entries:
        print("No history entries found.")
        return 0

    print(f"{'ID':<18} {'Time':<20} {'Agent':<8} {'Mode':<12} {'Executed':<10} {'Status':<8} {'Task':<40}")
    print("=" * 120)

    for entry in entries:
        timestamp = entry.timestamp[:19].replace("T", " ")
        executed = "Yes" if entry.executed else "No"
        if entry.success is None:
            status = "-"
        elif entry.success:
            status = "✓"
        else:
            status = "✗"

        task_preview = entry.task[:37] + "..." if len(entry.task) > 40 else entry.task
        print(f"{entry.id:<18} {timestamp:<20} {entry.agent:<8} {entry.mode:<12} {executed:<10} {status:<8} {task_preview:<40}")

    print(f"\nShowing {len(entries)} entries. Use 'cc-think show <id>' for details.")
    return 0


def handle_show(entry_id: str) -> int:
    """Show details of a specific history entry."""
    logger.info(f"Loading history entry: {entry_id}")
    entry = get_history_entry(entry_id)

    if not entry:
        print(f"History entry not found: {entry_id}", file=sys.stderr)
        return 1

    print(f"ID: {entry.id}")
    print(f"Time: {entry.timestamp}")
    print(f"Agent: {entry.agent}")
    print(f"Mode: {entry.mode}")
    print(f"Task: {entry.task}")
    print(f"Executed: {'Yes' if entry.executed else 'No'}")
    if entry.success is not None:
        print(f"Success: {'Yes' if entry.success else 'No'}")
    if entry.execution_time:
        print(f"Execution time: {entry.execution_time:.2f}s")
    if entry.plan_path:
        print(f"Plan saved to: {entry.plan_path}")

    print("\nAnalysis:")
    print(f"  Restated task: {entry.analysis.get('restated_task', 'N/A')}")
    print(f"  Recommended mode: {entry.analysis.get('recommended_mode', 'N/A')}")
    print(f"  Confidence: {entry.analysis.get('confidence', 'N/A')}/100")
    print(f"  Needs confirmation: {'Yes' if entry.analysis.get('needs_confirmation') else 'No'}")

    for key, title in [
        ("goals", "Goals"),
        ("risks", "Risks"),
        ("execution_plan", "Execution plan"),
    ]:
        values = entry.analysis.get(key, [])
        if values:
            print(f"\n{title}:")
            for value in values:
                print(f"  - {value}")

    return 0


def handle_replay(cwd: Path, config: AppConfig, entry_id: str, skip_confirm: bool) -> int:
    """Replay a history entry."""
    logger.info(f"Replaying history entry: {entry_id}")
    entry = get_history_entry(entry_id)

    if not entry:
        print(f"History entry not found: {entry_id}", file=sys.stderr)
        return 1

    print(f"Replaying task: {entry.task}")
    print(f"Original agent: {entry.agent}")
    print(f"Original mode: {entry.mode}")
    print()

    if not skip_confirm:
        try:
            answer = input("Proceed with replay? [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled")
            raise UserCancelledError("Replay cancelled by user")
        if answer not in {"y", "yes"}:
            print("Cancelled")
            raise UserCancelledError("Replay cancelled by user")

    # Execute the task
    agent = resolve_agent(config, entry.agent)
    strict = entry.mode == "strict"

    # Build execution command
    command = build_execution_command(
        entry.agent,
        agent,
        cwd,
        entry.task,
        False,  # non_interactive
        False,  # dry_run
        None,   # timeout
    )

    print(f"\nExecuting: {' '.join(shlex.quote(part) for part in command)}")

    start_time = datetime.now()
    try:
        if isinstance(command, list):
            completed = run_subprocess(command, cwd, capture_output=False)
            success = completed.returncode == 0
        else:
            success = False
    except Exception as e:
        logger.error(f"Replay execution failed: {e}")
        success = False

    execution_time = (datetime.now() - start_time).total_seconds()

    # Add new history entry for the replay
    add_history_entry(
        task=f"[REPLAY {entry_id}] {entry.task}",
        agent=entry.agent,
        mode=entry.mode,
        analysis=entry.analysis,
        executed=True,
        success=success,
        execution_time=execution_time,
    )

    if success:
        print("\n✅ Replay completed successfully")
        return 0
    else:
        print("\n❌ Replay failed")
        return 1


def handle_stats(show_cost: bool, month_filter: str | None) -> int:
    """Show usage statistics."""
    logger.info(f"Loading statistics (cost={show_cost}, month={month_filter})")
    entries = load_history()

    if not entries:
        print("No history entries found.")
        return 0

    # Filter by month if specified
    if month_filter:
        entries = [e for e in entries if e.timestamp.startswith(month_filter)]
        if not entries:
            print(f"No entries found for {month_filter}")
            return 0

    # Calculate statistics
    total = len(entries)
    executed = sum(1 for e in entries if e.executed)
    successful = sum(1 for e in entries if e.success)
    failed = sum(1 for e in entries if e.executed and not e.success)

    claude_count = sum(1 for e in entries if e.agent == "claude")
    codex_count = sum(1 for e in entries if e.agent == "codex")

    strict_count = sum(1 for e in entries if e.mode == "strict")
    transparent_count = sum(1 for e in entries if e.mode == "transparent")

    total_time = sum(e.execution_time or 0 for e in entries if e.execution_time)

    print("Usage Statistics")
    print("=" * 60)
    if month_filter:
        print(f"Period: {month_filter}")
    else:
        print(f"Period: All time")
    print()
    print(f"Total analyses: {total}")
    print(f"Executed: {executed} ({executed/total*100:.1f}%)")
    print(f"Successful: {successful} ({successful/executed*100:.1f}% of executed)" if executed > 0 else "Successful: 0")
    print(f"Failed: {failed}")
    print()
    print(f"By agent:")
    print(f"  Claude: {claude_count} ({claude_count/total*100:.1f}%)")
    print(f"  Codex: {codex_count} ({codex_count/total*100:.1f}%)")
    print()
    print(f"By mode:")
    print(f"  Strict: {strict_count} ({strict_count/total*100:.1f}%)")
    print(f"  Transparent: {transparent_count} ({transparent_count/total*100:.1f}%)")
    print()
    print(f"Total execution time: {total_time:.2f}s ({total_time/60:.2f}m)")

    if show_cost:
        print()
        print("Cost Estimation")
        print("=" * 60)
        # Rough estimates based on typical token usage
        # Analysis: ~1000 tokens input + 500 tokens output
        # Execution: varies widely, estimate 2000 tokens average

        analysis_tokens = total * 1500  # input + output
        execution_tokens = executed * 2000

        # Claude Opus pricing (as of 2024): $15/1M input, $75/1M output
        # Simplified: use average of $45/1M tokens
        estimated_cost = (analysis_tokens + execution_tokens) / 1_000_000 * 45

        print(f"Estimated tokens:")
        print(f"  Analysis phase: ~{analysis_tokens:,} tokens")
        print(f"  Execution phase: ~{execution_tokens:,} tokens")
        print(f"  Total: ~{analysis_tokens + execution_tokens:,} tokens")
        print()
        print(f"Estimated cost: ${estimated_cost:.2f}")
        print()
        print("Note: This is a rough estimate. Actual costs depend on:")
        print("  - Model used (Opus/Sonnet/Haiku)")
        print("  - Actual token usage per task")
        print("  - Input vs output token ratio")

    return 0


def handle_uninstall(config: AppConfig, skip_confirm: bool) -> int:
    """Uninstall cc-think shims and configuration."""
    logger.info("Starting uninstall")

    shims_dir = Path(config.shims_dir).expanduser()

    if not skip_confirm:
        print("This will remove:")
        print(f"  - Shims from {shims_dir}")
        print(f"  - Global config from {GLOBAL_CONFIG_PATH}")
        print(f"  - Shell rc modifications")
        print("")
        try:
            answer = input("Continue? [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled")
            raise UserCancelledError("Uninstall cancelled by user")
        if answer not in {"y", "yes"}:
            print("Cancelled")
            raise UserCancelledError("Uninstall cancelled by user")

    # Remove shims directory
    if shims_dir.exists():
        shutil.rmtree(shims_dir)
        logger.info(f"Removed shims directory: {shims_dir}")
        print(f"✓ Removed shims from {shims_dir}")

    # Remove global config
    if GLOBAL_CONFIG_PATH.exists():
        backup_file(GLOBAL_CONFIG_PATH)
        GLOBAL_CONFIG_PATH.unlink()
        logger.info(f"Removed global config: {GLOBAL_CONFIG_PATH}")
        print(f"✓ Removed global config from {GLOBAL_CONFIG_PATH}")

    # Remove shell rc snippets
    for shell_path in config.install_shells:
        rc_path = Path(shell_path).expanduser()
        if not rc_path.exists():
            continue

        content = rc_path.read_text(encoding="utf-8")
        if SHELL_SNIPPET_START not in content:
            continue

        backup_file(rc_path)
        start = content.index(SHELL_SNIPPET_START)
        end = content.index(SHELL_SNIPPET_END) + len(SHELL_SNIPPET_END)
        updated = content[:start].rstrip() + content[end:].lstrip("\n")
        rc_path.write_text(updated, encoding="utf-8")
        logger.info(f"Removed shell snippet from: {rc_path}")
        print(f"✓ Removed shell snippet from {rc_path}")

    print("\n✅ Uninstall complete")
    backup_dir = get_backup_dir()
    if backup_dir.exists():
        print(f"Backups are kept in: {backup_dir}")
    return 0


def handle_doctor(cwd: Path, config: AppConfig) -> int:
    """Diagnose installation and configuration issues."""
    logger.info("Running doctor checks")
    issues = []
    warnings = []

    print("Running cc-think diagnostics...\n")

    # Check 1: Configuration file permissions
    print("Checking configuration file permissions...")
    for path in [GLOBAL_CONFIG_PATH, cwd / ".ccthink.toml"]:
        if not path.exists():
            continue
        perms = check_file_permissions(path)
        if perms:
            issues.extend(perms)

    # Check 2: Agent command paths
    print("Checking agent command paths...")
    for agent_name in ["claude", "codex"]:
        agent = getattr(config, agent_name)
        is_valid, reason = validate_command_path(agent.command)
        if not is_valid:
            issues.append(f"{agent_name}: {reason}")
        elif reason != "OK":
            warnings.append(f"{agent_name}: {reason}")

    # Check 3: CC_THINK_BYPASS environment variable
    print("Checking security settings...")
    if check_bypass_env():
        issues.append("CC_THINK_BYPASS is set - all protections are disabled")

    # Check 4: Shims installation
    print("Checking shims installation...")
    shims_dir = Path(config.shims_dir).expanduser()
    if not shims_dir.exists():
        issues.append(f"Shims directory does not exist: {shims_dir}")
    else:
        for agent_name in ["claude", "codex"]:
            shim_path = shims_dir / agent_name
            if not shim_path.exists():
                issues.append(f"Shim missing: {shim_path}")
            elif not os.access(shim_path, os.X_OK):
                issues.append(f"Shim not executable: {shim_path}")

    # Check 5: Shell rc files
    print("Checking shell configuration...")
    for shell_path in config.install_shells:
        rc_path = Path(shell_path).expanduser()
        if not rc_path.exists():
            warnings.append(f"Shell rc file does not exist: {rc_path}")
        elif SHELL_SNIPPET_START not in rc_path.read_text(encoding="utf-8"):
            warnings.append(f"Shell rc missing cc-think snippet: {rc_path}")

    # Check 6: PATH configuration
    print("Checking PATH configuration...")
    path_entries = os.environ.get("PATH", "").split(os.pathsep)
    shims_in_path = any(
        Path(entry).expanduser().resolve() == shims_dir.resolve()
        for entry in path_entries
        if entry
    )
    if not shims_in_path:
        warnings.append(f"Shims directory not in PATH: {shims_dir}")

    # Output results
    print("\n" + "=" * 60)
    if not issues and not warnings:
        print("✅ All checks passed")
        logger.info("Doctor: all checks passed")
        return 0

    if warnings:
        print("\n⚠️  Warnings:")
        for warning in warnings:
            print(f"  - {warning}")

    if issues:
        print("\n❌ Issues found:")
        for issue in issues:
            print(f"  - {issue}")
        logger.warning(f"Doctor: {len(issues)} issues found")
        return 1

    logger.info(f"Doctor: {len(warnings)} warnings")
    return 0


def handle_status(cwd: Path, config: AppConfig) -> int:
    logger.debug("Checking status")
    shims_dir = Path(config.shims_dir).expanduser()
    print(f"Global config: {GLOBAL_CONFIG_PATH} {'(found)' if GLOBAL_CONFIG_PATH.exists() else '(missing)'}")
    print(f"Shims dir: {shims_dir} {'(found)' if shims_dir.exists() else '(missing)'}")
    print(f"Default agent: {config.default_agent}")
    print(f"Claude binary: {config.claude.command}")
    print(f"Codex binary: {config.codex.command}")

    # Check for CC_THINK_BYPASS
    if os.environ.get("CC_THINK_BYPASS") == "1":
        print("⚠️  CC_THINK_BYPASS is set - all protections are disabled")

    for shell_path in config.install_shells:
        path = Path(shell_path).expanduser()
        status = "missing"
        if path.exists() and SHELL_SNIPPET_START in path.read_text(encoding="utf-8"):
            status = "installed"
        elif path.exists():
            status = "present_without_snippet"
        print(f"Shell rc: {path} ({status})")
    print(f"Project cwd: {cwd}")
    return 0


def _consume_positionals(argv: list[str], value_options: set[str]) -> list[str]:
    positionals: list[str] = []
    index = 0
    while index < len(argv):
        token = argv[index]
        if token == "--":
            positionals.extend(argv[index + 1 :])
            break
        if token in value_options:
            index += 2
            continue
        if token.startswith("-"):
            index += 1
            continue
        positionals.append(token)
        index += 1
    return positionals


def _extract_proxy_task(agent_name: str, argv: list[str], passthrough: set[str]) -> str | None:
    if not argv:
        return None
    if argv[0] in passthrough:
        return None

    if agent_name == "claude":
        positionals = _consume_positionals(argv, CLAUDE_OPTIONS_WITH_VALUE)
        if not positionals:
            return None
        if positionals[0] in passthrough:
            return None
        return positionals[-1]

    positionals = _consume_positionals(argv, CODEX_OPTIONS_WITH_VALUE)
    if not positionals:
        return None
    if positionals[0] in passthrough or positionals[0] in CODEX_SUBCOMMANDS - {"exec"}:
        return None
    if positionals[0] == "exec":
        return positionals[-1] if len(positionals) > 1 else None
    return positionals[-1]


def _passthrough_command(agent_name: str, agent: AgentConfig, argv: list[str], config: AppConfig) -> list[str]:
    command = [agent.command]
    first = argv[0] if argv else None
    if (
        agent_name == "claude"
        and config.interactive_guard
        and os.environ.get("CC_THINK_BYPASS") != "1"
        and first not in set(config.passthrough_commands)
    ):
        if "--append-system-prompt" not in argv and "--system-prompt" not in argv:
            command.extend(["--append-system-prompt", build_interactive_guard_prompt(config.strict_keywords)])
    command.extend(argv)
    return command


def handle_proxy(
    cwd: Path,
    config: AppConfig,
    agent_name: str,
    argv: list[str],
    analysis_timeout: int,
    execution_timeout: int | None,
    dry_run: bool,
) -> int:
    if argv and argv[0] == "--":
        argv = argv[1:]

    agent = resolve_agent(config, agent_name)
    if os.environ.get("CC_THINK_BYPASS") == "1":
        logger.warning("CC_THINK_BYPASS is set - bypassing all protections")
        print("⚠️  CC_THINK_BYPASS is set - bypassing all protections", file=sys.stderr)
        real_command = agent.command
        if not Path(real_command).is_absolute():
            real_command = _resolve_real_binary(agent_name, Path(config.shims_dir).expanduser())
        completed = subprocess.run([real_command, *argv], cwd=str(cwd), check=False)
        return completed.returncode

    passthrough = set(config.passthrough_commands)
    task = _extract_proxy_task(agent_name, argv, passthrough)

    if task is None:
        logger.debug("No task detected, passing through")
        command = _passthrough_command(agent_name, agent, argv, config)
        if dry_run:
            print("Proxy passthrough command:")
            print(" ".join(shlex.quote(part) for part in command))
            return 0
        completed = run_subprocess(command, cwd, capture_output=False)
        return completed.returncode

    strict = should_use_strict_mode(task, config, forced=False)
    if not strict:
        logger.debug(f"Task not strict, passing through: {task[:50]}")
        command = _passthrough_command(agent_name, agent, argv, config)
        if dry_run:
            print("Proxy guarded passthrough command:")
            print(" ".join(shlex.quote(part) for part in command))
            return 0
        completed = run_subprocess(command, cwd, capture_output=False)
        return completed.returncode

    print("cc-think intercepted a risky task and is running the planning gate first.")
    try:
        analysis, analysis_command = run_analysis(agent_name, agent, cwd, task, strict, dry_run, analysis_timeout)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if dry_run:
        print("Analysis command:")
        print(" ".join(shlex.quote(part) for part in analysis_command))
        return 0

    if analysis is None:
        print("Analysis did not return any result.", file=sys.stderr)
        return 1

    plan_path = write_plan(cwd, config, task, analysis, strict)
    print_analysis(analysis)
    print(f"Saved analysis to {plan_path}")
    if not prompt_confirm():
        print("Execution cancelled.")
        return 0

    try:
        run_execution(
            agent_name,
            agent,
            cwd,
            task,
            analysis,
            strict,
            non_interactive=True,
            dry_run=False,
            timeout=execution_timeout,
        )
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


def execute_explicit_command(args: argparse.Namespace, cwd: Path, config: AppConfig) -> int:
    agent_name = args.agent or config.default_agent
    agent = resolve_agent(config, agent_name)
    strict = should_use_strict_mode(args.task, config, args.strict)

    try:
        analysis, analysis_command = run_analysis(
            agent_name,
            agent,
            cwd,
            args.task,
            strict,
            args.dry_run,
            args.analysis_timeout,
        )
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if args.dry_run:
        print("Analysis command:")
        print(" ".join(shlex.quote(part) for part in analysis_command))
        if args.command == "run":
            placeholder = {
                "restated_task": "dry-run placeholder",
                "goals": [],
                "constraints": [],
                "assumptions": [],
                "unknowns": [],
                "risks": [],
                "execution_plan": ["Run the wrapped agent after review."],
                "needs_confirmation": True,
                "recommended_mode": "strict" if strict else "fast",
                "confidence": 0,
            }
            execution_command = run_execution(
                agent_name,
                agent,
                cwd,
                args.task,
                placeholder,
                strict,
                getattr(args, "non_interactive", False),
                dry_run=True,
                timeout=args.execution_timeout,
            )
            print("")
            print("Execution command:")
            print(" ".join(shlex.quote(part) for part in execution_command))
        return 0

    if analysis is None:
        print("Analysis did not return any result.", file=sys.stderr)
        return 1

    plan_path = write_plan(cwd, config, args.task, analysis, strict)

    if getattr(args, "json", False):
        print(json.dumps(analysis, ensure_ascii=False, indent=2))
    else:
        print_analysis(analysis)
        print(f"Saved analysis to {plan_path}")

    # Add to history
    entry_id = add_history_entry(
        task=args.task,
        agent=agent_name,
        mode="strict" if strict else "transparent",
        analysis=analysis,
        executed=False,
        plan_path=str(plan_path),
    )
    logger.info(f"Added history entry: {entry_id}")

    if args.command == "analyze":
        return 0

    # Interactive editing if requested
    if getattr(args, "interactive", False):
        print("\nOpening editor to modify analysis...")
        modified_analysis = edit_analysis_interactive(analysis)
        if modified_analysis is None:
            print("Edit cancelled.")
            return 0
        analysis = modified_analysis
        print("\n✓ Analysis updated")
        print_analysis(analysis)

    if not args.yes and not prompt_confirm():
        print("Execution cancelled.")
        return 0

    print("")
    print("Starting execution...")
    start_time = datetime.now()
    success = False
    try:
        command = run_execution(
            agent_name,
            agent,
            cwd,
            args.task,
            analysis,
            strict,
            args.non_interactive,
            args.dry_run,
            args.execution_timeout,
        )
        success = True
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        success = False

    execution_time = (datetime.now() - start_time).total_seconds()

    # Update history with execution result
    update_history_entry(entry_id, executed=True, success=success, execution_time=execution_time)

    if success:
        print(f"Execution command: {' '.join(shlex.quote(part) for part in command)}")
        return 0
    else:
        return 1


def main() -> int:
    try:
        parser = build_parser()
        args = parser.parse_args()
        cwd = Path(args.cwd).expanduser().resolve()
        config, _ = load_config(cwd, args.config)

        if args.command == "init":
            return handle_init(cwd, args.force)
        if args.command == "install":
            return handle_install(config, args.force)
        if args.command == "status":
            return handle_status(cwd, config)
        if args.command == "doctor":
            return handle_doctor(cwd, config)
        if args.command == "uninstall":
            return handle_uninstall(config, args.yes)
        if args.command == "history":
            return handle_history(args.limit, args.failed)
        if args.command == "show":
            return handle_show(args.entry_id)
        if args.command == "replay":
            return handle_replay(cwd, config, args.entry_id, args.yes)
        if args.command == "stats":
            return handle_stats(args.cost, args.month)
        if args.command == "proxy":
            return handle_proxy(
                cwd,
                config,
                args.proxy_agent,
                args.proxy_args,
                args.analysis_timeout,
                args.execution_timeout,
                args.dry_run,
            )
        return execute_explicit_command(args, cwd, config)
    except CCThinkError as exc:
        logger.error(f"{exc.__class__.__name__}: {exc}")
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        print("\nInterrupted", file=sys.stderr)
        return 130
    except Exception as exc:
        logger.exception("Unexpected error")
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
