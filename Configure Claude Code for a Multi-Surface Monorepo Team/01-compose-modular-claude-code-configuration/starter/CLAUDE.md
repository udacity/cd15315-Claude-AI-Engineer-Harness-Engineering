# E-Commerce Platform — Shared Claude Code Conventions

This file is the **project-level** entry point for the e-commerce monorepo. Every teammate's Claude session loads it automatically.

## Scope: what belongs here vs. elsewhere

| Scope | Where It Lives | Shared via Git? | What Belongs Here & Example |
| :--- | :--- | :--- | :--- |
| **Project-level** | `./CLAUDE.md`, `.claude/standards/*.md`, `.claude/rules/*.md` | **Yes** (committed to repo) | Team-wide monorepo standards and path-scoped coding/test rules (e.g., shared API validation or `**/*.test.tsx` rules) |
| **User-level** | `~/.claude/CLAUDE.md`, `~/.claude/rules/*.md` | **No** (personal machine only; never shared with teammates via version control) | Personal workflow preferences that shouldn't force teammates' habits (e.g., preferred commit message style or personal debugging notes) |
| **Directory-level** | Subdirectory `CLAUDE.md` (e.g., `src/api/CLAUDE.md`) | **Yes** (committed to repo) | Local conventions scoped narrowly to a specific directory tree when working inside that folder |

Keeping shared team conventions in project-level files (and subdirectory `CLAUDE.md` files only when narrowing scope to a folder) ensures every teammate gets consistent standards without personal preferences leaking into shared repo rules or accidentally being committed from `~/.claude/`.

## Shared standards (modular via @-imports)

The actual conventions live in focused files so this entry point stays scannable:

@.claude/standards/frontend.md
@.claude/standards/api.md
@.claude/standards/database.md
@.claude/standards/testing.md

Path-scoped rules in [.claude/rules/](.claude/rules/) layer on top of these standards and activate only when Claude is editing matching files (React components, API handlers, test files).

## Repository layout

## Troubleshooting

Troubleshooting: if a `CLAUDE.md` instruction isn't taking effect, run `/memory` to list loaded memory and hierarchy files in the current session.