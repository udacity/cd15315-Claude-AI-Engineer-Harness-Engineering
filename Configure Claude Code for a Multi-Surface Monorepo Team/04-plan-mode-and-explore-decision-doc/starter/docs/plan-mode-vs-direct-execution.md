# Plan Mode vs. Direct Execution vs. Explore Sub-Agent

> Anchor talk: Knight-Webb, "SWE Is Becoming Plan and Review."

Choosing an execution mode in Claude Code is about matching the **shape of the problem**, not guessing how big the task feels. Use this guide to pick between **Plan Mode**, **Direct Execution**, the **Explore sub-agent**, and the **Combined Workflow** so teammates make consistent decisions across the monorepo.

---

## Worked Examples

### 1. Plan Mode: Extracting a Shared Cart-State Hook Across Multiple Components

* **Task:** Refactor cart state across src/components/Cart.tsx, src/components/Checkout.tsx, and src/components/MiniCart.tsx so they share a common cart-state hook before wiring rollout alongside `.claude/commands/review.md`, `.claude/skills/deploy-check/SKILL.md`, and `docs/plan-mode-vs-direct-execution.md`.
* **Mode:** Plan Mode
* **Why it fits:** This involves multi-file modifications across distinct UI surfaces (src/components/Cart.tsx, src/components/Checkout.tsx, and src/components/MiniCart.tsx) with multiple valid approaches (hook API shape, optimistic update handling, and selector granularity) and architectural decisions around state ownership. Planning first aligns on the shared contract and edge cases to prevent costly rework from mid-implementation refactors or broken component behavior.

### 2. Direct Execution: Adding Non-Negative Quantity Validation to One Function

* **Task:** Update the single function `updateOrderQuantity` in `src/api/orders/handler.ts` to validate that `quantity >= 0` before persisting.
* **Mode:** Direct Execution
* **Why it fits:** This is a simple, well-scoped change targeting a single function where the inputs, validation rule, and expected diff are already clear. Going straight to direct execution avoids unnecessary planning overhead on a localized edit.

### 3. Explore Sub-Agent: Finding Every Call Site of `processRefund`

* **Task:** Locate every direct and indirect reference to `processRefund` across services, workers, webhooks, and tests before modifying refund behavior.
* **Mode:** Explore Sub-Agent (with Scratchpad Pattern)
* **Why it fits:** Broad codebase searches produce large volumes of file matches, snippets, and candidate paths. Running discovery in an Explore sub-agent focuses on isolating verbose discovery output and returning summaries to preserve main conversation context, keeping raw search noise out of the primary thread. To ensure the full call-site inventory survives context compaction or long follow-up work, the discovery agent writes its structured findings to a scratchpad file so they persist outside the main session's context window.

### 4. Combined Workflow: Renaming `ordersRepo.findById` to `getById`

* **Task:** Rename `ordersRepo.findById` to `getById` across the repository (starting from `src/db/orders.ts` and all callers), including any dynamic lookups or indirect wrappers.
* **Mode:** Combined Workflow (Plan Mode for Discovery → Direct Execution for Implementation)
* **Why it fits:** The rename itself is mechanical once every call site is known, but finding all references—including dynamic property access or re-exports that a naive search might miss—benefits from plan mode first. Once the scope and call-site list are confirmed in the plan, switching to direct execution applies the edits cleanly without extra planning overhead.

---

## Anti-Patterns: When Picking the Wrong Mode Hurts

* **Plan Mode on a one-line fix:** Adds unnecessary back-and-forth and planning overhead when a single-line validation or guard in one function is already clear.
* **Direct Execution on a multi-surface refactor:** Risks partial edits across coupled UI or service files, inconsistent contracts, and **costly rework** when an architectural assumption breaks halfway through.
* **Running broad multi-file search in the main thread instead of Explore:** Floods the main conversation context with intermediate file listings and snippets, crowding out active implementation details.

---

## Connecting to `/review` and `/deploy-check`

1. **Before or during scoping:** Use Explore or Plan Mode to understand the change surface and write a clear plan.
2. **After implementing:** Use Direct Execution for small follow-up fixes, then run `/review` (defined in `.claude/commands/review.md`) for a consistent, read-only PR checklist pass.
3. **Before shipping:** Run `/deploy-check` (defined in `.claude/skills/deploy-check/SKILL.md`) in its forked sub-agent to verify readiness with a concise verdict.

---

## Quick Reference

| Mode / Pattern | Best For | Context Behavior |
| --- | --- | --- |
| **Plan Mode** | Large-scale changes, multiple valid approaches, architectural decisions, multi-file modifications | Investigates and proposes a plan before editing to prevent costly rework |
| **Direct Execution** | Simple, well-scoped changes with a predictable diff | Applies edits directly in the active session |
| **Explore Sub-Agent** | Broad discovery and search across the codebase | Isolates verbose output, returns summaries, and uses a scratchpad file to preserve findings |
| **Combined Workflow** | Tasks with uncertain scope/discovery followed by straightforward edits | Plans/discovers scope first, then executes changes directly |