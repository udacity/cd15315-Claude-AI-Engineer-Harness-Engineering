---
name: deploy-check
description: "Run pre-deployment validation in an isolated forked sub-agent so verbose checks stay out of the main session."
context: fork
argument-hint: "[target-ref] (defaults to HEAD)"
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash(git status:*)
  - Bash(git diff:*)
  - Bash(git log:*)
  - Bash(git rev-parse:*)
  - Bash(gh pr checks:*)
metadata:
  version: "1.0.0"
---

# `/deploy-check` — Forked Pre-Deployment Validation Skill

Run pre-deployment checks against the target git ref or PR in a forked sub-agent and return only a concise, actionable deployment verdict.

## Skill vs. `CLAUDE.md` Decision Rubric

* **Skill (`context: fork`):** Use for **on-demand, task-specific, forked** workflows whose intermediate output is verbose, ephemeral once summarized, and triggered at specific moments (such as right before a deployment).
* **`CLAUDE.md`:** Use for **always-loaded, universal** conventions every session needs automatically (such as repository architecture rules, co-located tests, or standard error types).

## Why `context: fork`

Running `/deploy-check` with `context: fork` keeps verbose intermediate output (file scans, diff parsing, git log inspection, and CI status output) **out of the main session/conversation** so the parent context stays clean and focused on implementation work. Conceptually, `context: fork` is analogous to the **Branching Reality** pattern—establishing a shared starting point and branching into isolated work whose raw working noise does not pollute the parent—except it operates at the **skill-invocation layer** rather than session or git-branch level.

## Pre-Deployment Checks

Execute each check using read-only tools and classify every check as **PASS** or **FAIL**:

### 1. Dirty Working Tree & Uncommitted Release Artifacts
* **Detect:** Run `Bash(git status:*)` and `Bash(git diff:*)` (plus `Glob` if checking build/dist artifacts) to inspect modified, untracked, or staged files in the workspace.
* **Pass:** Clean working tree (or only intentionally scoped changes on the target ref) with no stray build artifacts, debug statements, or unintended uncommitted edits.
* **Fail:** Uncommitted changes, untracked files, or leftover build/temp artifacts exist when deploying a clean commit/ref.

### 2. Pending Migrations & Schema/Contract Drift
* **Detect:** Inspect changed files via `Bash(git diff:*)` and `Grep` / `Read` for database migrations, schema definitions, ORM models, or shared API/event contracts.
* **Pass:** Any schema or migration changes are present with matching rollout/rollback safeguards and no unaddressed contract drift across affected surfaces.
* **Fail:** Schema, model, or contract changes are missing required migration/compatibility safeguards or introduce uncoordinated breaking drift.

### 3. CI / Release Verification Readiness
* **Detect:** Inspect recent commits with `Bash(git log:*)` and check CI/PR status via `Bash(gh pr checks:*)` (or verify required test/lint config presence via `Read`/`Glob` if remote CI is unavailable).
* **Pass:** Target commit/PR has passing required checks and no unverified release blockers on the target ref.
* **Fail:** Required checks are failing, pending/incomplete without waiver, or recent commits show unverified broken states.

### 4. Oversized Diff Without Sufficient Context
* **Detect:** Measure diff size via `Bash(git diff:*)` and inspect commit/PR context via `Bash(git log:*)` or `Bash(gh pr checks:*)`.
* **Pass:** Diff size is within standard review/deploy bounds, or a large diff (> 500 changed lines) is accompanied by clear explanatory context (> 200 characters in PR/commit notes).
* **Fail:** Diff exceeds 500 changed lines without a clear explanation (> 200 characters) documenting why such a large change is safe to deploy.

## Output Format

Return a structured summary to the main session:

* **Verdict:** `READY` | `BLOCKED`
* **Check Results:** Bullet list of each check (`1.`–`4.`) showing `PASS` or `FAIL` and a one-line evidence note.
* **Blockers / Next Steps:** Concrete actions required before deploying (or `None` if `READY`).

## Personalization Note

If a teammate wants a stricter personal variant—such as requiring zero warnings or enforcing tighter diff/check thresholds—they can create a personal skill at `~/.claude/skills/deploy-check-strict/` with its own `SKILL.md` rather than weakening the shared team skill.

## What This Skill Deliberately Does Not Do

* Does not modify source files, stage/commit changes, push branches, or trigger deployments directly.
* Does not dump raw logs, full diffs, or verbose intermediate command output into the main conversation.