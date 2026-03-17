# cc-think

[English](#english) | [中文](#中文)

---

## English

`cc-think` is a think-first wrapper for Claude Code and Codex. It can run as an explicit CLI, but the intended product mode is transparent: install it once, keep typing `claude` or `codex`, and let `cc-think` quietly add a planning layer in front.

### Why

Tools like Claude Code are fast, but they can commit to the wrong interpretation too early. `cc-think` adds a light planning gate:

- Analyze the request first
- Save the plan to disk
- Require confirmation before execution
- Auto-switch to strict mode for risky tasks

### Use Cases

**Scenario 1: High-Risk Operations**
```bash
# User types
claude "migrate user table to add email verification"

# cc-think intercepts → analyzes → shows risks:
# - May affect existing user login
# - Requires data migration script
# - Recommend backing up database first
# User confirms before execution
```

**Scenario 2: Unclear Requirements**
```bash
# User types
codex "optimize the payment flow"

# cc-think analysis discovers:
# - Unclear if optimizing performance or UX
# - Unclear which payment step
# - Suggests clarifying requirements first
```

**Scenario 3: Transparent Mode**
```bash
# After installation, normal usage
claude "fix typo in readme"      # Low risk, passes through
claude "refactor auth system"    # High risk, triggers analysis
```

### Features

- Supports `claude` and `codex`
- Two-phase flow: `analyze` then `run`
- JSON-schema-based structured analysis
- Auto strict mode from keyword heuristics (auth, payment, database, migration, etc.)
- Saves plan reports to `.cc-think/plans/`
- Configurable via `.ccthink.toml` or `pyproject.toml`
- Transparent shell shims for default-on use
- Security checks for config files and command paths
- Automatic backup before modifications
- Comprehensive logging system

### Install

```bash
cd /path/to/cc_think
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### Quick Start

Install transparent mode:

```bash
cc-think install
```

After reopening your shell, `claude` and `codex` will be intercepted through `cc-think`.

Create a project config:

```bash
cc-think init
```

Check install status:

```bash
cc-think status
```

Diagnose issues:

```bash
cc-think doctor
```

Preview what would run:

```bash
cc-think --dry-run run "Build a login system with role-based access control"
```

Analyze only:

```bash
cc-think analyze "Refactor the billing service without breaking public APIs"
```

Analyze, confirm, then execute with Claude:

```bash
cc-think run "Add a settings page for workspace admins"
```

Run against Codex instead:

```bash
cc-think --agent codex run "Fix flaky tests in the payment retry flow"
```

### Transparent Mode

After `cc-think install`, the tool adds PATH shims for `claude` and `codex`.

Behavior:

- `claude` interactive sessions: `cc-think` injects a short think-first guard prompt with no extra command for the user to remember.
- `claude "some prompt"`: low-risk prompts pass through with the guard prompt attached.
- Risky prompts containing terms like `auth`, `payment`, `migration`, `database`, or `delete`: `cc-think` interrupts, runs a structured planning pass, saves the plan, and asks for confirmation before one-shot execution.
- `claude --help`, `claude auth ...`, `codex login`, and similar management commands are passed through untouched.

This keeps normal usage low-friction while still putting a hard gate in front of tasks that are more likely to go wrong.

### Commands

#### `cc-think analyze <task>`

Runs only the planning phase and saves the result to `.cc-think/plans/`.

Useful flags:

- `--json`: print the raw analysis object
- `--strict`: force strict planning mode
- `--agent claude|codex`: choose the underlying agent
- `--analysis-timeout`: cap how long the planning step can run
- `--dry-run`: print the wrapped command without executing it

#### `cc-think run <task>`

Runs planning first, shows the result, saves the report, and asks for confirmation before handing off to the underlying agent.

Useful flags:

- `-y`, `--yes`: skip confirmation
- `--non-interactive`: use one-shot execution mode
- `--strict`: force strict mode
- `--analysis-timeout`: cap planning time
- `--execution-timeout`: cap one-shot execution time
- `--dry-run`: print both analysis and execution commands

#### `cc-think init`

Writes an example `.ccthink.toml`.

#### `cc-think install`

Installs global shims into `~/.local/share/cc-think/shims`, writes global config to `~/.config/cc-think/config.toml`, and updates your shell rc file so `claude` and `codex` are transparently routed through `cc-think`.

#### `cc-think status`

Shows whether global config, shims, and shell integration are installed.

#### `cc-think doctor`

Diagnose installation and security issues. Checks:
- Configuration file permissions
- Agent command paths
- CC_THINK_BYPASS environment variable
- Shims installation
- Shell configuration
- PATH configuration

#### `cc-think uninstall`

Uninstall cc-think shims and configuration. Removes:
- Shims from `~/.local/share/cc-think/shims`
- Global config from `~/.config/cc-think/config.toml`
- Shell rc modifications

Backups are kept in `~/.local/state/cc-think/backups`.

Use `-y` or `--yes` to skip confirmation prompt.

### Security

#### CC_THINK_BYPASS Environment Variable

Setting `CC_THINK_BYPASS=1` completely bypasses all cc-think protections and passes commands directly to the underlying agent. This is useful for:
- Debugging issues with cc-think
- Emergency situations where you need direct access
- Automated scripts that don't need the planning layer

**⚠️ Warning**: When bypass is enabled, all security checks, analysis, and confirmation prompts are disabled. Use with caution.

```bash
# Bypass cc-think for a single command
CC_THINK_BYPASS=1 claude "quick task"

# Check if bypass is active
cc-think status  # Shows warning if CC_THINK_BYPASS=1
cc-think doctor  # Reports bypass as a security issue
```

#### Configuration File Security

cc-think checks configuration file permissions and warns if:
- Files are world-writable (permissions like 666 or 777)
- Files are owned by another user

Run `cc-think doctor` to check for security issues.

#### Command Path Validation

Agent command paths are validated to ensure they:
- Exist and are executable
- Are in safe system paths (`/usr/bin`, `/usr/local/bin`, `/opt/homebrew/bin`)

Commands outside system paths generate warnings but are still allowed.

#### Backups

cc-think automatically backs up files before modification:
- Configuration files before updates
- Shell rc files before adding/removing snippets
- Backups are stored in `~/.local/state/cc-think/backups`
- Most recent 5 backups are kept per file

#### Logs

All operations are logged to `~/.local/state/cc-think/cc-think.log` for debugging and audit purposes.

### Troubleshooting

#### Check installation status
```bash
cc-think status
cc-think doctor
```

#### View logs
```bash
tail -f ~/.local/state/cc-think/cc-think.log
```

#### Restore from backup
```bash
ls ~/.local/state/cc-think/backups/
# Copy the backup you want to restore
cp ~/.local/state/cc-think/backups/config.toml.20240317_120000.backup ~/.config/cc-think/config.toml
```

#### Bypass cc-think temporarily
```bash
CC_THINK_BYPASS=1 claude "your command"
```

#### Completely remove cc-think
```bash
cc-think uninstall -y
```

### Config

You can configure the wrapper with `.ccthink.toml`, `ccthink.toml`, or `[tool.ccthink]` in `pyproject.toml`.

Example:

```toml
default_agent = "claude"
plan_dir = ".cc-think/plans"
strict_keywords = ["auth", "payment", "migration", "security", "database", "production", "refactor"]
```

Global install config lives at `~/.config/cc-think/config.toml` and stores the real paths to `claude` and `codex`. Project config should usually only contain policy, not binary paths.

### How it works

1. In explicit mode, `cc-think` sends your task to `claude -p` or `codex exec` with a strict JSON schema.
2. The agent must return:
   - restated task
   - goals
   - constraints
   - assumptions
   - unknowns
   - risks
   - execution plan
   - confirmation recommendation
3. The wrapper saves the report locally.
4. Only after review does it launch the real execution prompt.
5. In transparent mode, most normal commands pass through, but risky prompts get upgraded to the strict planning gate automatically.

### Notes

- `claude` and `codex` need to be installed and authenticated separately.
- `codex exec` runs outside git only because this wrapper passes `--skip-git-repo-check`.
- The tool is intentionally small. If you want stronger policy enforcement, add hooks or shell aliases around it.

---

## 中文

`cc-think` 是 Claude Code 和 Codex 的"先思考"包装器。它可以作为显式 CLI 运行，但推荐的使用模式是透明代理：安装一次，继续输入 `claude` 或 `codex`，让 `cc-think` 在后台悄悄添加规划层。

### 为什么需要

Claude Code 等工具很快，但可能过早地采用错误的理解。`cc-think` 添加了一个轻量级的规划门槛：

- 先分析请求
- 将计划保存到磁盘
- 执行前需要确认
- 对高风险任务自动切换到严格模式

### 使用场景

**场景 1：高风险操作**
```bash
# 用户输入
claude "迁移用户表，添加邮箱验证"

# cc-think 拦截 → 分析 → 显示风险：
# - 可能影响现有用户登录
# - 需要数据迁移脚本
# - 建议先备份数据库
# 用户确认后才执行
```

**场景 2：需求不明确**
```bash
# 用户输入
codex "优化支付流程"

# cc-think 分析发现：
# - 不清楚是优化性能还是用户体验
# - 不清楚是哪个支付环节
# - 建议先明确需求
```

**场景 3：透明模式**
```bash
# 安装后，正常使用
claude "修复 readme 中的拼写错误"  # 低风险，直接通过
claude "重构认证系统"              # 高风险，触发分析
```

### 功能特性

- 支持 `claude` 和 `codex`
- 两阶段流程：先 `analyze` 后 `run`
- 基于 JSON schema 的结构化分析
- 根据关键词启发式自动严格模式（auth、payment、database、migration 等）
- 将计划报告保存到 `.cc-think/plans/`
- 通过 `.ccthink.toml` 或 `pyproject.toml` 配置
- 透明 shell shim，默认启用
- 配置文件和命令路径的安全检查
- 修改前自动备份
- 完整的日志系统

### 安装

```bash
cd /path/to/cc_think
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 快速开始

安装透明模式：

```bash
cc-think install
```

重新打开 shell 后，`claude` 和 `codex` 将通过 `cc-think` 拦截。

创建项目配置：

```bash
cc-think init
```

检查安装状态：

```bash
cc-think status
```

诊断问题：

```bash
cc-think doctor
```

预览将要运行的命令：

```bash
cc-think --dry-run run "构建带有角色权限的登录系统"
```

仅分析：

```bash
cc-think analyze "重构计费服务，不破坏公共 API"
```

分析、确认，然后用 Claude 执行：

```bash
cc-think run "为工作区管理员添加设置页面"
```

使用 Codex 运行：

```bash
cc-think --agent codex run "修复支付重试流程中的不稳定测试"
```

### 透明模式

执行 `cc-think install` 后，工具会为 `claude` 和 `codex` 添加 PATH shim。

行为：

- `claude` 交互式会话：`cc-think` 注入简短的"先思考"守护提示，用户无需记住额外命令。
- `claude "某个提示"`：低风险提示附加守护提示后直接通过。
- 包含 `auth`、`payment`、`migration`、`database` 或 `delete` 等术语的高风险提示：`cc-think` 中断，运行结构化规划，保存计划，并在一次性执行前要求确认。
- `claude --help`、`claude auth ...`、`codex login` 等管理命令原样通过。

这保持了正常使用的低摩擦，同时在更容易出错的任务前设置了硬性门槛。

### 命令

#### `cc-think analyze <task>`

仅运行规划阶段，并将结果保存到 `.cc-think/plans/`。

有用的标志：

- `--json`：打印原始分析对象
- `--strict`：强制严格规划模式
- `--agent claude|codex`：选择底层代理
- `--analysis-timeout`：限制规划步骤的运行时间
- `--dry-run`：打印包装命令而不执行

#### `cc-think run <task>`

先运行规划，显示结果，保存报告，并在移交给底层代理前要求确认。

有用的标志：

- `-y`, `--yes`：跳过确认
- `--non-interactive`：使用一次性执行模式
- `--strict`：强制严格模式
- `--analysis-timeout`：限制规划时间
- `--execution-timeout`：限制一次性执行时间
- `--dry-run`：打印分析和执行命令

#### `cc-think init`

写入示例 `.ccthink.toml`。

#### `cc-think install`

将全局 shim 安装到 `~/.local/share/cc-think/shims`，将全局配置写入 `~/.config/cc-think/config.toml`，并更新 shell rc 文件，使 `claude` 和 `codex` 透明地通过 `cc-think` 路由。

#### `cc-think status`

显示全局配置、shim 和 shell 集成是否已安装。

#### `cc-think doctor`

诊断安装和安全问题。检查：
- 配置文件权限
- 代理命令路径
- CC_THINK_BYPASS 环境变量
- Shim 安装
- Shell 配置
- PATH 配置

#### `cc-think uninstall`

卸载 cc-think shim 和配置。删除：
- `~/.local/share/cc-think/shims` 中的 shim
- `~/.config/cc-think/config.toml` 中的全局配置
- Shell rc 修改

备份保留在 `~/.local/state/cc-think/backups`。

使用 `-y` 或 `--yes` 跳过确认提示。

### 安全

#### CC_THINK_BYPASS 环境变量

设置 `CC_THINK_BYPASS=1` 完全绕过所有 cc-think 保护，直接将命令传递给底层代理。适用于：
- 调试 cc-think 问题
- 需要直接访问的紧急情况
- 不需要规划层的自动化脚本

**⚠️ 警告**：启用绕过时，所有安全检查、分析和确认提示都被禁用。谨慎使用。

```bash
# 对单个命令绕过 cc-think
CC_THINK_BYPASS=1 claude "快速任务"

# 检查绕过是否激活
cc-think status  # 如果 CC_THINK_BYPASS=1 显示警告
cc-think doctor  # 将绕过报告为安全问题
```

#### 配置文件安全

cc-think 检查配置文件权限，并在以下情况下发出警告：
- 文件是全局可写的（权限如 666 或 777）
- 文件由其他用户拥有

运行 `cc-think doctor` 检查安全问题。

#### 命令路径验证

代理命令路径经过验证以确保：
- 存在且可执行
- 在安全的系统路径中（`/usr/bin`、`/usr/local/bin`、`/opt/homebrew/bin`）

系统路径外的命令会生成警告但仍然允许。

#### 备份

cc-think 在修改前自动备份文件：
- 更新前的配置文件
- 添加/删除片段前的 shell rc 文件
- 备份存储在 `~/.local/state/cc-think/backups`
- 每个文件保留最近 5 个备份

#### 日志

所有操作都记录到 `~/.local/state/cc-think/cc-think.log`，用于调试和审计。

### 故障排除

#### 检查安装状态
```bash
cc-think status
cc-think doctor
```

#### 查看日志
```bash
tail -f ~/.local/state/cc-think/cc-think.log
```

#### 从备份恢复
```bash
ls ~/.local/state/cc-think/backups/
# 复制要恢复的备份
cp ~/.local/state/cc-think/backups/config.toml.20240317_120000.backup ~/.config/cc-think/config.toml
```

#### 临时绕过 cc-think
```bash
CC_THINK_BYPASS=1 claude "你的命令"
```

#### 完全删除 cc-think
```bash
cc-think uninstall -y
```

### 配置

可以通过 `.ccthink.toml`、`ccthink.toml` 或 `pyproject.toml` 中的 `[tool.ccthink]` 配置包装器。

示例：

```toml
default_agent = "claude"
plan_dir = ".cc-think/plans"
strict_keywords = ["auth", "payment", "migration", "security", "database", "production", "refactor"]
```

全局安装配置位于 `~/.config/cc-think/config.toml`，存储 `claude` 和 `codex` 的真实路径。项目配置通常应该只包含策略，而不是二进制路径。

### 工作原理

1. 在显式模式下，`cc-think` 使用严格的 JSON schema 将任务发送到 `claude -p` 或 `codex exec`。
2. 代理必须返回：
   - 重述的任务
   - 目标
   - 约束
   - 假设
   - 未知项
   - 风险
   - 执行计划
   - 确认建议
3. 包装器在本地保存报告。
4. 只有在审查后才启动真正的执行提示。
5. 在透明模式下，大多数正常命令直接通过，但高风险提示会自动升级到严格规划门槛。

### 注意事项

- `claude` 和 `codex` 需要单独安装和认证。
- `codex exec` 在 git 外运行，因为此包装器传递 `--skip-git-repo-check`。
- 该工具有意保持小巧。如果需要更强的策略执行，请在其周围添加钩子或 shell 别名。
