---
description: "Run a consistent, read-only PR code review across monorepo surfaces using a fixed taxonomy, ambiguity interview, and bundling rules."
argument-hint: "<pr-number | HEAD~1..HEAD | path/to/file>"
allowed-tools:
  - Read
  - Grep
  - Glob
  - Bash(git diff:*)
  - Bash(git log:*)
  - Bash(git status:*)
  - Bash(git show:*)
  - Bash(gh pr view:*)
  - Bash(gh pr diff:*)
---

# `/review` — Monorepo PR Review Command

Review the target diff, commit range, or file(s) using read-only inspection tools only. Apply the phases in order so two teammates reviewing the same PR reach the same verdict.

## Phase 1: Context Gathering & Interview Pattern

1. **Inspect the target cleanly:** Use `Bash(git diff:*)`, `Bash(git log:*)`, `Bash(git status:*)`, `Bash(git show:*)`, `Bash(gh pr view:*)`, `Bash(gh pr diff:*)`, `Read`, `Grep`, and `Glob` to inspect changed files, surrounding callers, tests, and applicable `CLAUDE.md` / path-scoped rules.
2. **Interview pattern (ask BEFORE committing to a verdict):** When author intent is ambiguous, **stop and ask clarifying questions BEFORE reporting findings or issuing a verdict**. Do not guess intent or emit a premature finding that forces the author to defend an intentional design choice.

### Concrete Ambiguity Triggers
* **Unjustified refactor or behavior shift without tests:** A refactor PR removes, moves, or restructures logic without new/updated tests, and it is unclear whether coverage already exists upstream/integration or was intentionally deferred.
* **Dependency or config change without rationale:** Adding, upgrading, or removing a package, lockfile entry, or config flag without an explanation in the PR description/commits.
* **Unclear scope or intentional breaking contract:** A public signature, schema, event payload, or error shape changes without deprecation notes or migration context.
* **Ambiguous trade-off between surfaces:** Changes in shared/monorepo code that could affect multiple apps/services differently depending on rollout order.

### Interview Transcript Snippet (Verbatim Trigger Example)
> Before I finalize my review verdict, I have two quick clarifying questions on your intent:
> 1. **Test coverage:** This PR refactors `calculateOrderTotals` without adding unit tests directly on the refactored helper—is this behavior already covered by integration/upstream tests, or should we add targeted unit tests here?
> 2. **Scope / breaking behavior:** `packages/pricing` changes the rounding precision on subtotal output—is this an intentional breaking change coordinated across all consumers, or should it remain backward-compatible?

Once answered (or once you confirm there are no ambiguities), proceed to Phase 2.

---

## Phase 2: Explicit Must-Report vs. Skip Taxonomy

Classify every candidate observation against the taxonomy below. Only findings in **Must Report** advance to Phase 3.

| Category | Must Report (Always Flag) | Skip (Never Flag Alone) |
| --- | --- | --- |
| **Bugs & Logic** | Off-by-one/boundary errors, null/undefined dereferences, race conditions, missing `await`, swallowed errors, incorrect state transitions. | Hypothetical edge cases that cannot occur given validated inputs/contracts. |
| **Security** | SQL/command/template injection, unvalidated user input reaching sinks, authz/authn bypasses, exposed secrets/tokens, unsafe deserialization. | Hardening suggestions on non-sensitive internal constants with no untrusted input path. |
| **Convention Violations** | Direct violations of repo `CLAUDE.md` or path-scoped rules (e.g., forbidden imports, disallowed raw queries, wrong layer boundaries). | Personal style preferences not codified in repo rules. |
| **Breaking Changes** | Incompatible API/RPC/CLI/schema/type changes, removed exports/fields, altered return shapes without compatibility/migration plan. | Internal symbol renames strictly scoped to unexported private modules. |
| **Migration Safety** | Non-backward-compatible DB migrations, lock-heavy DDL without rollout plan, data backfills without idempotency/rollback safety. | Routine column defaults/indexes already following approved migration guidelines. |
| **Formatting & Style** | *(Skip)* | Indentation, quote style, import ordering, or line wrapping handled by formatter/linter. |
| **Naming & Bikeshed** | *(Skip)* | Variable/function/test naming bikeshedding when existing names are clear and idiomatic. |

---

## Phase 3: Bundling & Verdict Rules (Interacting vs. Independent)

Group accepted findings before rendering Phase 4:

* **Bundling Heuristic (Shared Fix vs. Independent Fix):**
  * **Interacting findings (Bundle into ONE detailed item):** Two or more findings on the same function, component, or tightly coupled code path that **share a single root-cause fix or cohesive refactor** (for example, a missing `await` and a missing transaction wrapper inside the same async mutation handler, where fixing the transaction/error flow naturally addresses both). Present them as **one combined finding** with unified root cause and one cohesive fix.
  * **Independent findings (Report SEQUENTIALLY as separate items):** Findings in different handlers/files/modules—or separate issues in the same file that **do not share a single fix** (for example, a missing 404 response shape in `GET /orders/:id` and a raw SQL interpolation in `POST /reports/export`). Report each as its own sequential item so each can be fixed and verified independently.

---

## Phase 4: Output Format

Structure the final review output consistently:

1. **Verdict:** `APPROVE` | `REQUEST_CHANGES` | `NEEDS_DISCUSSION` (use `NEEDS_DISCUSSION` when waiting on interview answers).
2. **Open Questions (if any):** Bulleted list of clarifying questions from Phase 1.
3. **Findings:**
   * Sequential numbered items (`1.`, `2.`, ...).
   * Prefix each finding with `[bug]`, `[security]`, `[convention]`, `[breaking]`, or `[migration]` (or `[bug + convention]` when an interacting bundle spans two categories).
   * Include **Location**, **Why it matters**, and **Suggested fix**.
4. **Summary:** Brief 1–3 sentence wrap-up of overall risk and readiness.

---

## Examples

### Example 1: Independent Findings (Reported Sequentially)

**Input:** Diff touches `src/api/orders/getOrder.ts` (returns `null` with HTTP `200` when order is missing instead of `404`) and `src/api/reports/exportCsv.ts` (interpolates `req.query.sortBy` directly into a SQL `ORDER BY` clause).

**Output:**
1. **Verdict:** `REQUEST_CHANGES`
2. **Open Questions:** None.
3. **Findings:**
   1. `[breaking]` **Missing `404` status on nonexistent order lookup**
      * **Location:** `src/api/orders/getOrder.ts`
      * **Why it matters:** Returning HTTP `200` with `null` breaks API clients expecting a `404` status code on missing resources.
      * **Suggested fix:** Return a `404` response (matching the service error shape) when no order record is found.
   2. `[security]` **Unsanitized sort column interpolated into SQL query**
      * **Location:** `src/api/reports/exportCsv.ts`
      * **Why it matters:** Interpolating `req.query.sortBy` directly into SQL exposes the endpoint to SQL injection.
      * **Suggested fix:** Validate `sortBy` against an explicit allowlist of permitted column identifiers before constructing the query.
4. **Summary:** Two independent issues—one breaking HTTP status behavior and one SQL injection risk—must be resolved before merging.

### Example 2: Interacting Findings (Bundled Into One Detailed Item)

**Input:** Diff updates `createInvoice(txInput)` in `src/billing/invoiceService.ts`, omitting `await` on `reserveCredit(...)` and omitting a database transaction around `reserveCredit(...)` and `insertInvoiceRecord(...)`.

**Output:**
1. **Verdict:** `REQUEST_CHANGES`
2. **Open Questions:** None.
3. **Findings:**
   1. `[bug + migration]` **Unawaited credit reservation and missing transaction boundary in `createInvoice`**
      * **Location:** `src/billing/invoiceService.ts` (`createInvoice`)
      * **Why it matters:** Leaving `reserveCredit(...)` unawaited causes a promise floating outside execution order, and running credit reservation and invoice creation outside a transaction risks partial writes/inconsistent ledger state on failure.
      * **Suggested fix:** Wrap `await reserveCredit(...)` and `await insertInvoiceRecord(...)` inside a single atomic transaction so both steps await completion and roll back together on error.
4. **Summary:** One interacting reliability issue in `createInvoice` requires an atomic, awaited transaction before merging.

### Example 3: Security Finding (SQL Injection via User Input)

**Input:** Diff adds `searchUsers(rawTerm)` in `src/users/userRepository.ts` executing raw SQL string concatenation with `rawTerm`.

**Output:**
1. **Verdict:** `REQUEST_CHANGES`
2. **Open Questions:** None.
3. **Findings:**
   1. `[security]` **Raw SQL string concatenation with unparameterized `rawTerm`**
      * **Location:** `src/users/userRepository.ts` (`searchUsers`)
      * **Why it matters:** Concatenating `rawTerm` directly into a raw SQL string allows untrusted input to manipulate query structure (SQL injection).
      * **Suggested fix:** Use a parameterized query / bound placeholder for `rawTerm` rather than string interpolation or concatenation.
4. **Summary:** A high-severity SQL injection vulnerability in `searchUsers` must be parameterized prior to merge.

---

## Notes

* Keep reviews deterministic, concise, and grounded strictly in inspected files and diffs.
* Do not edit repository files during `/review`; only inspect and report.