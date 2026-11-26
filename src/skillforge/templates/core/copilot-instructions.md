# Copilot instructions (managed by skillforge)

Follow the team rules in `AGENTS.md` at the repo root — they apply to every task.

Copilot specifics:
- Team skills are in `{{SKILLS_DIR}}/`. Invoke one directly with `/skill-name`. Stack skills (Spring Boot, JPA, FastAPI, SQLAlchemy, Angular, testing) load automatically when a task matches them.
- Custom agents are in `.github/agents/`: pick `orchestrator`, `architect` or `reviewer` from the agent dropdown.
- Features use spec-driven development: `/spec` → `/plan` → `/tasks` → `/implement-task` → `/spec-verify`, with all files for a feature in `{{FEATURES_DIR}}/NNN-<slug>/` (catalog: `{{FEATURES_DIR}}/README.md`). The spec is the source of truth.
- Language rules in `.github/instructions/` apply automatically by file type.
