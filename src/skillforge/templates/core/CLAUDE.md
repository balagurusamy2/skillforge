# CLAUDE.md (managed by skillforge)

@AGENTS.md

## Claude Code specifics
- Use subagents in `.claude/agents/` for isolated work: `architect` for design, `reviewer` for reviews, `orchestrator` to drive a feature end to end.
- Use plan mode for multi-file changes.
- Path-scoped rules live in `.claude/rules/`.
