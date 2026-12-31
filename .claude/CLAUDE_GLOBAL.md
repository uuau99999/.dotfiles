## Language Preference

- **始终使用中文回答用户的问题**（Always respond in Chinese）
- 代码注释、commit 消息、文档内容等仍可根据项目惯例使用英文
- 技术术语可保留英文原文，避免生硬翻译

## Development Workflow

### Planning for Complex Tasks

- For non-trivial requirements, automatically use `superpowers:brainstorm` or `superpowers:write-plan` to create a detailed plan
- When user requests implementation based on a plan document, use `superpowers:execute-plan`
- Before implementing, create a detailed plan covering:
  1. current architecture analysis,
  2. proposed changes with rationale,
  3. files to modify,
  4. potential edge cases,
  5. verification steps. Wait for my approval before executing.

## Testing & Verification

### Code Quality Checks

- With check fails, show me the error before proceeding to commit
- For Redis/state management changes, verify synchronization logic at startup, runtime, and cleanup phases

### JS/TS Projects Only (skip if no `package.json`)

- Use the project's own configured type-check / lint / build scripts (read its CLAUDE.md / AGENTS.md and package.json first); if the project pins stack-specific tools (e.g. pnpm + vp/oxlint), follow those instead of npm/eslint
- Never override a project's package-manager or linter choices with a fixed command; when project-level CLAUDE.md/AGENTS.md conflicts with this file, the project file wins
- When initializing a JS/TS project, configure `.claude/settings.json` with PostToolUse hooks for eslint --fix and prettier --write on Edit/Write

## Hooks Configuration

### Smart Lint Hook (JS/TS projects only)

**Location**: `~/.claude/hooks/post-edit-lint-smart.sh`
- Auto-detects eslint/prettier; skips if no `package.json`
- Triggered on Edit/Write; auto-fixes then validates

### Task Completion Notification

**Location**: `~/.claude/hooks/task-completion-notify.sh`
- Sends system notification on task complete (macOS/Linux/Windows)
- Non-blocking; degrades gracefully

## Session Handoff

### Session 开始时

- 如果 `.claude/HANDOFF.md` 存在，先用 Read 工具读取它以恢复上次工作上下文
- 根据 HANDOFF 中的信息继续工作或等待用户指示

## Documentation Management

### Project CLAUDE.md Synchronization

**CRITICAL**: Always keep project-level CLAUDE.md (and AGENTS.md if present) up-to-date. Update immediately when:

- Project structure or directory organization changes
- Core project goals or objectives evolve
- Key architectural decisions are made
- Important technical constraints or requirements change
- New critical dependencies or integrations are added

### Technical Insights Recording

- When discovering or implementing important technical background during development, record it in the project's CLAUDE.md under an `## Insights` section
- Include context about why certain technical decisions were made
- Document non-obvious implementation details that future developers should know
- Keep insights concise but informative

## Insights

### UI Verification

- After making UI changes, always verify on a real device or simulator before committing
- Pay special attention to: transparency/overlay effects, animation smoothness, color consistency, and text language (English vs Chinese)

### SwiftUI Best Practices

- When fixing SwiftUI bugs, prefer programmatic navigation over NavigationLink wrappers
- Avoid using `.infinity` for concrete frame dimensions
- Use opacity-based transitions instead of conditional rendering to prevent layout jitter

### Text Processing

- When implementing text processing (markdown stripping, tag removal, structured output), ensure the implementation handles ALL markup symbols (`##`, `**`, `` ` ``, etc.) not just some
- Test with real streaming output before committing

### Build Verification by Language

- **Go projects**: always run `goimports` and `go build` after proto changes
- **TypeScript/Vue projects**: run the project's configured lint and type-check (e.g. `vp check` or `oxlint` + `vue-tsc`, per project config) after changes
- Always verify builds pass before committing

## Rex task titles

@~/.config/rex/title-rule.md
