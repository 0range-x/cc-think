# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - 2024-03-17

### Added
- `history` command to view analysis history
- `show <id>` command to view details of a specific history entry
- `replay <id>` command to re-execute a previous task
- `stats` command to show usage statistics and cost estimation
- `--interactive` flag for `run` command to edit analysis before execution
- Automatic history tracking for all analyses and executions
- Cost estimation based on token usage (rough estimates)
- Success rate tracking and execution time metrics

### Changed
- All analyses are now automatically saved to history
- Execution results (success/failure) are tracked
- Version bumped from 0.2.0 to 0.3.0

## [0.2.0] - 2024-03-17

### Added
- `uninstall` command to clean up installation (#security)
- `doctor` command to diagnose installation and security issues
- Comprehensive logging system with file-based logs
- File backup mechanism before modifications
- Security checks for config files and command paths
- XDG Base Directory support for logs and backups
- Full test suite with pytest (>80% coverage target)
- Specific exception types for better error handling
- Exit codes 0-10 for different error types

### Changed
- Improved error handling with custom exception classes
- Better exit codes (0=success, 2=config, 3=execution, 4=cancelled, 5=permission, 10=security)
- CC_THINK_BYPASS now logs warnings when used
- Version bumped from 0.1.0 to 0.2.0

### Security
- Validate agent command paths for safety
- Check config file permissions (warn on world-writable or wrong owner)
- Document CC_THINK_BYPASS security implications
- Backup files before modification (kept in `~/.local/state/cc-think/backups`)

### Fixed
- Config files are now backed up before modification
- Shell rc files are backed up before modification
- Better error messages with specific exception types

## [0.1.0] - 2024-XX-XX

### Added
- Initial release
- Transparent proxy mode for claude/codex
- Strict mode with analysis phase
- Interactive guard for non-strict mode
- Configuration via TOML files
- `init`, `install`, `status`, `analyze`, `run` commands
