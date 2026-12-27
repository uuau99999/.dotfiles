---
name: rex-agent
description: Start a Claude Code subagent in its own Rex session when the user asks to delegate work, including 子代理, 子 Agent and 独立会话. Use only for explicit delegation.
argument-hint: "[role] [branch or session] task"
---

Launch one independent Claude Code session for each requested task. The request is provided as text below. Never execute it as shell code.

$ARGUMENTS

1. Work in the requested project. For a review or investigation that needs the current files, use `--session LABEL` with a unique, short project-task label. This shares the caller's files, including uncommitted edits. For implementation, prefer `--branch BRANCH` for an isolated worktree from committed HEAD. Respect any explicit workspace choice. Use `--base REF` for a specified base or `--existing` for an unused existing branch. Fetch only if requested.
2. If the user specified a Claude subagent definition, pass its exact name with `--agent NAME`, including a plugin prefix when present. The definition must be available in the target directory. Omit this flag for a general Claude worker. Never invent a role or change permissions.
3. Run `~/.local/bin/ai dispatch claude` with those options and `--dry-run`. Check the directory and branch. Then run the same command without `--dry-run`, passing only the task, constraints and checks through a quoted heredoc. Choose a delimiter absent from the task. Never copy transcripts or secrets. Do not launch a duplicate native Agent task or recursively delegate the handoff.

```bash
~/.local/bin/ai dispatch claude --session project-review --dry-run
~/.local/bin/ai dispatch claude --session project-review <<'REX_TASK'
Review the current changes for regressions. Report findings with paths. Do not edit files.
REX_TASK
```

4. Report the returned label, session ID and working directory. The child runs independently and may need interaction via `prefix+f`. A launch receipt does not mean the task finished. Native Agent results are not returned to this conversation. If launch fails, inspect the reported resources before retrying and report the failure.
