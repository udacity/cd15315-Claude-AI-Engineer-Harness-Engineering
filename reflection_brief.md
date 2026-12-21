# Reflection & Synthesis Brief

## 1. Stop-Reason-Driven Agentic Loop
- **Loop termination location:** Loop termination is decided in `system1_agentic_loop/loop.py` inside `should_terminate(stop_reason: str) -> bool`, which returns `False` for `"tool_use"`, `True` for `"end_turn"`, and raises `ValueError` on unexpected stop reasons.
- **Anti-pattern avoided:** It avoids arbitrary `max_turns` cutoffs that silently truncate valid multi-step tool chains (verified in `test_no_arbitrary_turn_cap_allows_six_turns` across 7 turns, and in artifact `system1_agentic_loop/artifacts/trace_sample.json` with `run_id: <your_run_id>`).
- **Claim outcomes:** In `system1_agentic_loop/artifacts/claims_run.json`, claims terminate cleanly in either `routed` or `escalated` (e.g., `<claim_id_1>` -> `<status_1>`, `<claim_id_2>` -> `<status_2>`).

## 2. Layer 3 Orchestration: Tiered State, Crash Recovery & Forking
- **Resume vs. fresh & staleness threshold:** In `system2_orchestration/recovery.py`, `decide_recovery(...)` compares checkpoint age (`now_epoch - heartbeat_epoch`) against `staleness_threshold_seconds` (default `300.0s`). Within threshold on an incomplete run it returns `"resume"`; when stale, missing, or already `"completed"`, it returns `"fresh"`.
- **SQL-filtered slice & hot-state budget:** In `system2_orchestration/artifacts/shift_run.json` (`run_id: run_s2_shift_a`), the shift processed `<sliced_defects_count>` defects out of `<total_historical_defects_in_db>` total rows in SQLite, while keeping `system2_orchestration/artifacts/hot_state.json` at `<hot_state_bytes>` bytes (under the `5120`-byte / ~5 KB budget).
- **Fork isolation:** In `system2_orchestration/fork.py`, `ForkManager.create_fork(...)` deep-copies `parent_state` into `snapshot_state` and gives each fork an independent `scratchpad` and `notes` list, keeping competing hypotheses isolated from main state (`fork_auth_hyp` vs. `fork_billing_hyp`).

## 3. Context Strategy: Token Reduction & Answerability
- **Summarized vs. verbatim:** Verbose operational logs (`raw_logs`) are deduplicated and summarized into `LOG SUMMARY`, while exact identifiers, amounts, dates, and thresholds are preserved verbatim in `CASE FACTS (VERBATIM)` via `system3_context_strategy/compressor.py`.
- **Token & evaluation evidence:** From `system3_context_strategy/artifacts/budget.json`, raw baseline tokens (`1612`) were compressed to `177` assembled tokens (`89.02%` reduction). Full context scored `6/6` (`system3_context_strategy/artifacts/eval_full.json`), whereas removing Case Facts in the control run regressed to `1/6` (`system3_context_strategy/artifacts/eval_no_case_facts.json`).

## 4. Claude Code Harness Configuration
- **Path-scoped rules vs. directory-level `CLAUDE.md`:** A path-scoped rule in `system4_claude_harness/.claude/rules/python_conventions.md` uses YAML frontmatter `paths` globs so conventions apply selectively to matching files across multiple directories without bloating `CLAUDE.md` or forcing unrelated file types to load irrelevant rules.
- **Forked read-only skill:** `system4_claude_harness/.claude/skills/fork_audit/SKILL.md` sets `context: fork` and restricts `allowed-tools` to `Read`, `Grep`, and `Glob` so audits run in an isolated context without mutating files or main state.

## 5. Verification & What Automated Tests Reveal
- **Test suites:** All four suites passed (`30` in `system1_agentic_loop/tests/test_agentic_loop.py`, `33` in `system2_orchestration/tests/test_orchestration.py`, `30` in `system3_context_strategy/tests/test_context_strategy.py`, and `35` in `system4_claude_harness/tests/test_harness.py` = `128` tests total), alongside `validator.py` exiting `0` (`OK`).
- **Beyond single-run inspection:** A single successful run would not test boundary conditions such as `test_recovery_resume_at_exact_staleness_boundary`, `test_hot_state_rejects_oversized_payload`, `test_unsupported_stop_reason_raises`, or `test_validator_fails_when_skill_has_write_tool`.

## 6. Cross-Project Synthesis
- **Three layers in named files:**
  - **Model:** `system1_agentic_loop/loop.py` (`AgenticLoop.run_claim` and `should_terminate` consuming model `stop_reason` and tool calls).
  - **Harness:** `system4_claude_harness/CLAUDE.md` and `system4_claude_harness/.claude/skills/fork_audit/SKILL.md` (standards imports, scoped rules, commands, and read-only forked skill constraints).
  - **Orchestration:** `system2_orchestration/orchestrator.py` and `system2_orchestration/state_store.py` (SQLite slice queries, `<5 KB` hot-state checkpointing, staleness recovery, and fork isolation).
- **Deterministic enforcement vs. prompt guidance:**
  - *Deterministic enforcement:* `TieredStateStore.write_hot_state(...)` in `system2_orchestration/state_store.py` raises `ValueError` when hot state exceeds `max_bytes`, and `should_terminate(...)` in `system1_agentic_loop/loop.py` raises `ValueError` on unsupported `stop_reason` values.
  - *Prompt guidance:* `system4_claude_harness/.claude/commands/triage_claim.md` instructs the assistant on how to inspect `$ARGUMENTS` and justify routing vs. escalation decisions.
- **Context management comparison (Context Strategy vs. Orchestration):** System 3 compresses a single-case prompt from `1612` tokens to `177` tokens (`89.02%` reduction) via log summarization plus verbatim Case Facts, whereas System 2 manages multi-defect shift state across tiers—filtering SQLite rows by `shift_id`/`severity` and keeping `hot_state.json` under `5120` bytes (`< ~5 KB`).