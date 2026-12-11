# Save the evidence for your reflection

Use the four final `solution/` folders listed in the [capstone README](README.md), not the exercise starters. You’re submitting evidence of your runs and your interpretation of them, not a new implementation. This checklist is for you; you don’t need to submit it or get an agent’s approval.

## As you finish each system

Save that system’s `pytest` result in its evidence folder. A screenshot or pasted terminal output is fine: include enough of the path or header to show which suite ran. If a test fails because of your environment, keep the actual result and document the cause rather than reporting a pass.

- [ ] **Claims intake:** Save your run’s `summary.md` and one claim trace. Can you follow the `stop_reason` turn by turn and find that claim’s outcome in the summary?
- [ ] **Retail context:** Save `budget.json`, `eval.jsonl`, and `eval_control.jsonl` from the same run. Rerun the tests after generating those files and save that result. Can you locate the token counts and compare a question across both evaluations?
- [ ] **Claude Code configuration:** Save the validator output showing `OK` and evidence of the `CLAUDE.md` hierarchy and `.claude/` rules, command, and skill. Make sure hidden paths are visible in what you share.
- [ ] **Shift monitoring:** Save the shift output. Note how many defects were selected versus the warm-tier total, and record the byte size of `data/hot_state.json` after the run. The recorded-response run in the README is valid evidence.

## Before uploading

- [ ] Complete the [reflection brief](reflection-brief-template.md) in your own words. For every answer, point to a specific artifact from your run so the reviewer can check the claim.
- [ ] Open the ZIP you intend to upload. At its top level, can you see one evidence folder per system and your completed `reflection-brief-template.md`, without opening a wrapper folder?
- [ ] Pick a citation from your brief and follow it **inside the ZIP**. Can you find the trace line, count, or output you cited, not just the original in your workspace?

**Optional workspace-agent prompt:** “Use this checklist to help me locate my evidence. Show me the paths you can verify and ask about anything you can’t find. Distinguish files in my workspace from files you can see in my ZIP. Help me check my citations, but leave the interpretation and writing to me. Don’t invent results.”
