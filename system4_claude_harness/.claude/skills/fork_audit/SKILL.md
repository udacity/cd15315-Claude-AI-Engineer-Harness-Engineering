---
name: fork-audit
description: Audit forked investigation branches in an isolated context using read-only tools.
context: fork
allowed-tools:
  - Read
  - Grep
  - Glob
---

# Fork Audit Skill

Run in a forked context (`context: fork`) with read-only tools (`Read`, `Grep`, `Glob`) so auditing competing investigation hypotheses cannot modify repository files or main state.