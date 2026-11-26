---
name: requirements-analysis
description: Analyse or refine raw requirements from a ticket, brief, email or meeting notes into user stories, Gherkin acceptance criteria, NFRs and open questions, for discovery, estimation or backlog grooming. When the feature will be built, use the spec skill instead.
---
# Requirements analysis

## Inputs
A Jira/ADO ticket (fetch via MCP if available), pasted text, or a doc path.

## Steps
1. Restate the business goal in one sentence and name the users/actors.
2. Read related code and docs to find what already exists (search before assuming).
3. Write user stories: `As a <actor>, I want <capability>, so that <value>`.
4. For each story, write acceptance criteria in Gherkin (`Given / When / Then`), including at least one negative path.
5. List non-functional requirements with numbers: latency, throughput, availability, security, data retention, audit.
6. List assumptions and **open questions** — do not guess answers to them.
7. Size each story (S/M/L) and flag dependencies on other teams or systems.

## Output
Write `docs/requirements/<feature-slug>.md` using `template.md` in this folder, then summarise the open questions in chat.
