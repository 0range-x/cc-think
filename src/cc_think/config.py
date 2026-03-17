from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import shutil
import tomllib

from .exceptions import SecurityError, ConfigError
from .security import check_file_permissions, validate_command_path
from .logger import setup_logger

logger = setup_logger()


GLOBAL_CONFIG_PATH = Path("~/.config/cc-think/config.toml").expanduser()
DEFAULT_CONFIG_FILES = (
    ".ccthink.toml",
    "ccthink.toml",
    "pyproject.toml",
)


@dataclass(slots=True)
class AgentConfig:
    command: str
    model: str | None = None
    extra_args: list[str] = field(default_factory=list)


@dataclass(slots=True)
class AppConfig:
    default_agent: str = "claude"
    plan_dir: str = ".cc-think/plans"
    shims_dir: str = "~/.local/share/cc-think/shims"
    interactive_guard: bool = True
    install_shells: list[str] = field(default_factory=lambda: ["~/.zshrc"])
    passthrough_commands: list[str] = field(
        default_factory=lambda: [
            "auth",
            "login",
            "logout",
            "help",
            "--help",
            "-h",
            "--version",
            "-v",
            "update",
            "upgrade",
            "doctor",
            "plugin",
            "plugins",
            "mcp",
            "completion",
            "sandbox",
            "debug",
            "cloud",
            "features",
            "app",
            "app-server",
        ]
    )
    strict_keywords: list[str] = field(
        default_factory=lambda: [
            "auth",
            "payment",
            "migration",
            "delete",
            "refactor",
            "security",
            "production",
            "schema",
            "database",
            "billing",
            "permission",
        ]
    )
    claude: AgentConfig = field(default_factory=lambda: AgentConfig(command="claude"))
    codex: AgentConfig = field(default_factory=lambda: AgentConfig(command="codex"))


def _read_toml(path: Path) -> dict:
    with path.open("rb") as handle:
        return tomllib.load(handle)


def _normalize_agent(data: dict, default_command: str) -> AgentConfig:
    command = str(data.get("command", shutil.which(default_command) or default_command))

    # Validate command path
    is_valid, reason = validate_command_path(command)
    if not is_valid:
        logger.error(f"Invalid command path: {reason}")
        raise ConfigError(f"Invalid command path: {reason}")

    if reason != "OK":
        logger.warning(f"Command path warning: {reason}")

    return AgentConfig(
        command=command,
        model=data.get("model"),
        extra_args=[str(item) for item in data.get("extra_args", [])],
    )


def _extract_root(path: Path, data: dict) -> dict:
    return data.get("tool", {}).get("ccthink", data if path.name != "pyproject.toml" else {})


def _merge_lists(base: list[str], override: list[str] | None) -> list[str]:
    if override is None:
        return base
    values = [str(item) for item in override]
    return values or base


def _apply_root(config: AppConfig, root: dict) -> AppConfig:
    return AppConfig(
        default_agent=str(root.get("default_agent", config.default_agent)),
        plan_dir=str(root.get("plan_dir", config.plan_dir)),
        shims_dir=str(root.get("shims_dir", config.shims_dir)),
        interactive_guard=bool(root.get("interactive_guard", config.interactive_guard)),
        install_shells=_merge_lists(config.install_shells, root.get("install_shells")),
        passthrough_commands=_merge_lists(config.passthrough_commands, root.get("passthrough_commands")),
        strict_keywords=[str(item).lower() for item in root.get("strict_keywords", config.strict_keywords)],
        claude=_normalize_agent(root.get("claude", {}), config.claude.command),
        codex=_normalize_agent(root.get("codex", {}), config.codex.command),
    )


def load_config(cwd: Path, explicit_path: str | None = None) -> tuple[AppConfig, Path | None]:
    candidate_paths: list[Path]
    if explicit_path:
        candidate_paths = [Path(explicit_path).expanduser()]
    else:
        candidate_paths = [GLOBAL_CONFIG_PATH, *[cwd / name for name in DEFAULT_CONFIG_FILES]]

    config = AppConfig()
    loaded_paths: list[Path] = []
    for path in candidate_paths:
        if not path.exists():
            continue

        # Check file permissions
        warnings = check_file_permissions(path)
        if warnings:
            for warning in warnings:
                logger.warning(f"Security warning: {warning}")
                # Don't raise error, just warn - user might be in a shared environment

        data = _read_toml(path)
        root = _extract_root(path, data)
        if not root and path.name == "pyproject.toml":
            continue
        config = _apply_root(config, root)
        loaded_paths.append(path)

    return config, loaded_paths[-1] if loaded_paths else None
