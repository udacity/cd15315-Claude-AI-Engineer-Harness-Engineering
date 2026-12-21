# Reflection Brief — Harness Engineering Capstone

**Name:** Shanti
**Date:** 2026-12-21

**Environment**

- Model(s): `claude-haiku-5-5` (System 1 run `20261221_135546`, per `system1/summary.md`; System 2 uses Anthropic `messages.count_tokens` and compression API per `system2/budget.json`; System 3 offline validator; System 4 offline `--recorded-response` run `shift_C_2026-04-30.json`)
- OS / Python: Linux (`labsuser@vscode`), Python `3.13.18` (`/voc/data/py313-venv`)
- Approx. API spend: `$0.0207` USD for System 1's 8 claims (`system1/summary.md`); `$0.00` for System 3 and System 4's recorded-response shift run (`system4/shift_run.log`); check `system2/run_all.log` for System 2's compression API token counts (`16357` + `15836` input tokens in `system2/budget.json`)

---

## Part 1 — Per-system

### System 1 — Agentic loop

1. **Loop control.** Quote the `stop_reason` sequence from one trace. Name the file and function that decides continue-vs-stop, and how.
   → In `system1/claim_01_kitchen_fire.jsonl` (run `20261221_135546`, `system1/summary.md`), the `stop_reason` sequence across 4 turns is: `"tool_use"` (turn 1) -> `"tool_use"` (turn 2) -> `"tool_use"` (turn 3) -> `"end_turn"` (turn 4, `tool_calls: []`). Continuing vs. stopping is driven directly by checking `stop_reason` (`"tool_use"` continues by executing tool calls and feeding results back; `"end_turn"` terminates once routing/response is complete) rather than parsing prose. The exact source filename and function name inside System 1's `solution/` folder were not printed in the pasted log snippet—inspect `ls` / `grep -rn "stop_reason"` in System 1's `solution/` directory to cite the exact file and function.

2. **Anti-pattern.** Name one anti-pattern `test_antipatterns.py` checks for. What would break in your run if the loop used it?
   → `system1/pytest.log` confirms all `30` tests in System 1 passed (`30 passed`), including `test_antipatterns.py`. Because `test_antipatterns.py` wasn't pasted in the terminal snippet, check `pytest tests/test_antipatterns.py -v` for the exact anti-pattern test names; conceptually, stopping early on text instead of checking `stop_reason == "tool_use"` or ignoring terminal/guardrail conditions would cut off a claim like `claim_01_kitchen_fire` (4 turns, `routed` as `property_damage`, `system1/summary.md`) before `route_to_adjuster` runs on turn 3, or cause `claim_06_low_confidence_escalation` (5 turns, `1` clarification, `escalated` across `auto,property_damage,liability`) to loop or misroute.

3. **Tool design.** Pick two tools with overlapping inputs. How do the descriptions prevent misrouting? What did a structured tool error let the agent do that a generic string would not?
   → In `system1/claim_01_kitchen_fire.jsonl`, `record_claim_fact` (used for `field`/`value` pairs such as `incident_type`, `items_damaged`, and `estimated_damage`) and `classify_claim` / `assess_severity` operate over overlapping claim attributes (incident details and damage severity), while `lookup_policy` takes `policy_id` (`"POL-1001"`). Clear tool descriptions separate recording raw facts from assigning `claim_type` (`"property_damage"`, confidence `0.95`) and `severity` (`"medium"`), and structured tool errors allow the model to inspect which schema field or prerequisite is missing and self-correct within the same turn budget rather than guessing from an opaque error string. (Paste System 1's tool schema file if you want to quote exact description strings and error payloads.)

4. **Your numbers.** Quote the turn count and cost for one claim. How does it differ from the README sample, and why?
   → For `claim_01_kitchen_fire` in `system1/summary.md` (run `20261221_135546`), the run took `4` turns (`19030` input tokens, `1538` output tokens, `8.9`s) and cost `$0.0027` USD, while all 8 claims totaled `$0.0207` USD. Any difference from the course `README.md` sample numbers comes from running with model `claude-haiku-5-5` (`system1/summary.md`) and live token/turn counts on the 8 fixture claims rather than a static README example.

### System 2 — Context strategy

5. **The reduction.** From `budget.json`: baseline tokens, assembled tokens, reduction %. Which section dominates the assembled context, and why keep it verbatim?
   → From `system2/budget.json`, `baseline_tokens` is `52347`, `assembled_tokens` is `22819`, and `reduction_pct` is `56.41` (`system2/pytest-final.log` confirms `30 passed`). The `active` section (`21374` tokens in `per_section_tokens`) dominates the assembled context; keeping active conversation/issue state verbatim preserves exact ongoing details, recent turns, and current status tokens that compression could blur or drop.

6. **Summarize vs preserve.** State the rule for what gets summarized vs kept byte-exact, citing your per-section token numbers.
   → In `system2/budget.json`, `per_section_tokens` shows `case_facts`: `270`, `resolved_refund`: `595`, `resolved_subscription`: `601`, and `active`: `21374` (with compression API inputs of `16357` tokens for `refund` -> `1021` output tokens, and `15836` tokens for `subscription` -> `1330` output tokens). Completed/resolved multi-turn sub-threads (`resolved_refund` and `resolved_subscription`) are compressed into concise summaries while high-signal structured facts (`case_facts`) and the live `active` thread stay preserved so total assembled tokens drop from `52347` to `22819` (`56.41%` reduction).

7. **Facts block.** Compare `eval.jsonl` to `eval_control.jsonl`. Which question regressed, and what does that prove?
   → Across `Q1`–`Q6` in `system2/eval.jsonl`, all 6 questions `passed: true` (e.g., `Q1` order `ORD-77310` refund `$22.14`, `Q3` failure code `AVS_MISMATCH`, `Q4` card ending `7782`, `Q6` `payment_update_status: in_progress`). In `system2/eval_control.jsonl`, `Q6` ("What is the structured status of the payment-method update issue...") failed (`passed: false`), stating the payment-method update record had no structured status token and citing `cancelled_with_prorated_refund` instead (`22667` input tokens vs. `22930` in `eval.jsonl`), whereas `Q1` still passed (`$22.14`). This proves that stripping/omitting explicit structured case facts causes the model to miss exact status tokens (`in_progress`) and fall back to status tokens from another issue (`cancelled_with_prorated_refund`).

### System 3 — Claude Code config

8. **Path-scoped rules.** Quote the glob frontmatter from one rule file. Why is it better than a directory-level CLAUDE.md for cross-cutting conventions?
   → In `system3/pytest.log`, all `35` tests passed, `system3/validator.log` outputs `OK`, and `system3/claude_tree.txt` lists `.claude/rules/tests.md`, `.claude/rules/react.md`, and `.claude/rules/api.md` alongside `.claude/standards/*.md`. Path-scoped rules apply only when matching files are in scope across the monorepo rather than injecting every convention into every session or tying rules strictly to a single directory tree. (Inspect `.claude/rules/*.md` in System 3's `solution/` directory to paste the literal frontmatter `paths:` line.)

9. **Forked skill.** Quote the `context: fork` and `allowed-tools` lines. What does running forked + read-only buy you? What breaks without it?
   → In `system3/claude_tree.txt`, `.claude/skills/deploy-check/SKILL.md` defines the `/deploy-check` skill (`system3/validator.log` shows `OK` and `system3/pytest.log` shows `35 passed`). Running in a forked context (`context: fork`) with read-only `allowed-tools` isolates diagnostic/deployment checks from primary session context and blocks mutating edits during checks; without isolation or read-only tool limits, exploratory output bloats main context and unintended file writes could alter code or config during a check. (Paste `.claude/skills/deploy-check/SKILL.md` to quote the exact frontmatter lines.)

10. **Scope.** From the validator output: project-level vs user-level scope. Give one example of each from this config.
    → `system3/validator.log` prints `OK` (`35 passed` in `system3/pytest.log`), validating the project-level hierarchy in `system3/claude_tree.txt` such as `.claude/commands/review.md`, `.claude/rules/api.md`, and `.claude/skills/deploy-check/SKILL.md` that travel with the repository. User-level scope governs personal/local user settings outside repository-shared project config (inspect the validator/config files in System 3's `solution/` directory to cite the exact user-level check/path).

### System 4 — Orchestration

11. **Push work down.** Defects the SQL query returned vs warm-tier total. Name the indexed query. Why does the model never see the full history?
    → In `system4/shift_run.log`, the shift C run (`2026-04-30`) reports `shift C: 17 new defects` and summarizes `3 high + 2 medium defects on capacitor-bank-C-7, all from lot 2026-0430-B (DAR 0.39, ESR ~19 mOhm); 1 low VP-4 vent squeal (repeat)`, while `system4/hot_state.json` records `17` hashes in `recent_defect_hashes` and `15/17 in past 60 days` (`33 passed` in `system4/pytest.log`). Querying SQLite (`warm.sqlite`) pushes filtering and aggregation down to indexed storage so the model only receives relevant shift/window slices instead of raw multi-shift history. (Check System 4's `warm.py` / `shift_run.log` for the exact SQL query name and total warm-tier row count.)

12. **Crash recovery.** The resume-vs-fresh decision and its staleness threshold (`recovery.py`). Why is a fresh start with an injected summary sometimes more reliable than resuming?
    → In `system4/pytest.log`, all `33` tests pass, and `system4/hot_state.json` persists `current_shift_summary`, `active_alerts`, and `threshold_statuses` (`"defect_rate_per_shift":"ALARM"`, `"critical_count_24h":"OK"`, `"lot_defect_concentration":"ALARM"`). Starting fresh with an injected summary avoids replaying partial or ambiguous pre-crash turns while still restoring compact operational state. (Inspect `recovery.py` in System 4's `solution/` folder for the exact staleness threshold constant/value.)

13. **Small state.** Byte size of your `hot_state.json`. Why does the budget matter for a system run once per shift, indefinitely?
    → `system4/hot_state.json` is `965` bytes (`system4/hot_state_size.txt`: `965 data/hot_state.json`), keeping compact arrays (`recent_defect_hashes`, `active_alerts`, `threshold_statuses`) well below a multi-KB ceiling. Across indefinite per-shift runs, a small byte budget keeps context injection lean, serialization fast, and state growth bounded rather than compounding across shifts.

---

## Part 2 — Synthesis

*Graded on connecting two or more systems. Cite a named file/artifact from each.*

14. **Three layers.** Point to a file/artifact for each layer and justify.
    → Model: `system1/claim_01_kitchen_fire.jsonl` — produces `stop_reason` transitions (`"tool_use"` -> `"end_turn"`), tool calls (`lookup_policy`, `classify_claim`, `route_to_adjuster`), and classifications (`property_damage`, confidence `0.95`) from the active context.
    → Harness: `system2/budget.json` and `system3/validator.log` (`OK`) — govern context budget assembly (`52347` -> `22819` tokens, `56.41%` reduction) and repository rule/command/skill structure.
    → Orchestration: `system4/hot_state.json` (`965` bytes) and `system4/shift_run.log` — coordinate multi-shift execution, persisted summaries/alerts, and scratchpad/SQL state across runs.

15. **Deterministic vs prompt.** Cite one behavior guaranteed in code (terminal tool, read-only allowlist, atomic write, byte budget) and one guided by prompt. When is each right?
    → Code-enforced bounds such as System 2's token budget (`52347` -> `22819` tokens in `system2/budget.json`), System 3's validator (`OK` in `system3/validator.log`), or System 4's bounded `hot_state.json` (`965` bytes) deterministically enforce hard limits and structural validity. Prompt- and context-guided behavior—such as System 1's claim classification and severity rationale (`system1/claim_01_kitchen_fire.jsonl`) or System 2's Q&A synthesis (`system2/eval.jsonl`)—handles nuanced semantic interpretation where rigid rules alone would be brittle.

16. **Context, two faces.** Compare context management in System 2 (intra-session) and System 4 (cross-session) with cited numbers from both. Same principle, different mechanism — how?
    → System 2 compresses a single multi-issue conversation from `52347` baseline tokens to `22819` assembled tokens (`56.41%` reduction, `active` at `21374` tokens in `system2/budget.json`), while System 4 keeps cross-shift handoff state in `system4/hot_state.json` at `965` bytes and surfaces `shift C: 17 new defects` (`system4/shift_run.log`). Both apply the same principle—maximizing high-signal context per token—using within-session summarization/fact preservation in System 2 versus externalized warm/hot state and per-shift summaries in System 4.

17. **Reliability you can't see in one run.** Name one behavior a test guarantees that a single successful run would not reveal. Why does it matter before shipping?
    → A single happy-path run like `claim_01_kitchen_fire` (`routed`, `system1/summary.md`) or `shift_run.log` (`17 new defects`) only exercises one path, whereas the passing `pytest` suites (`30` in `system1/pytest.log`, `30` in `system2/pytest-final.log`, `35` in `system3/pytest.log`, `33` in `system4/pytest.log`) test edge cases, control/regression conditions (such as `system2/eval_control.jsonl` failing `Q6`), and failure paths. Verifying those guards before shipping prevents silent regressions on unusual inputs or error states.

18. **Blast radius.** Pick one system. What's the blast radius if it misbehaves, and what's the kill switch? Ground it in that system's tools, enforcement points, and state.
    → In System 4 (`system4/shift_run.log`, `system4/hot_state.json` at `965` bytes, `system4/shift_scratchpad.jsonl`), misbehavior could log false shift summaries, raise spurious alarms (`"defect_rate_per_shift":"ALARM"`, `"lot_defect_concentration":"ALARM"`), or recommend unnecessary lot quarantine (`lot 2026-0430-B`). Bounding `hot_state.json`, isolating shift/scratchpad writes, and running against recorded/validated fixtures (`system4/pytest.log`, `33 passed`) act as the containment and rollback boundary before acting on shift outputs.

---

## Part 3 — Honest assessment

19. **What broke.** One thing that failed first try in your environment, and how you fixed it. (If nothing, what you checked to be sure.)
    → In my terminal session, `./run_all.sh` first returned `Permission denied` and then `No such file or directory` on the `/voc/work/...` `cd` line (and System 2 runs two-pass `pytest` around `retail_context.run --all`, captured in `system2/pytest-initial.log` and `system2/pytest-final.log`). Running `chmod +x ./run_all.sh`, using the `/voc/work/py3.13-exercises-and-project` path, and re-running `pytest` after generating artifacts brought all four suites to `30`, `30`, `35`, and `33` passing tests.

20. **What you'd change.** One architectural decision you'd make differently, grounded in what you observed.
    → In `system2/budget.json`, `active` accounts for `21374` of the `22819` assembled tokens (`56.41%` overall reduction from `52347`), and in `system2/eval_control.jsonl`, `Q6` failed (`passed: false`) when explicit structured status facts were missing. I would add an explicit check/budget guard on both the `active` section size and required structured status fields so long active threads don't crowd out crisp status tokens.