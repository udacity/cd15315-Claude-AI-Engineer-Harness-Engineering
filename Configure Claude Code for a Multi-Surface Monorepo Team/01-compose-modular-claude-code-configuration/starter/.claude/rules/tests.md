---
paths: ["**/*.test.tsx", "**/*.test.ts"]
---

# Testing Conventions

- Co-locate unit and integration tests alongside implementation files using `*.test.ts` for modules and `*.test.tsx` for React components.
- Name test cases clearly around observable behavior and edge cases rather than internal implementation details.
- Use `describe` blocks to group related scenarios and `it` or `test` blocks for individual behaviors.
- Reset mocks, spies, timers, and test fixtures in `beforeEach` or `afterEach` so tests never leak state across runs.
- Query rendered React components by accessible roles, labels, or visible text (`getByRole`, `getByLabelText`, `findByText`) rather than brittle CSS selectors or internal component state.
- Simulate user interactions asynchronously (`await userEvent.click(...)`, `await waitFor(...)`) when testing state updates or async flows.
- Stub external network calls, clocks, and `src/db/` or `src/api/` boundaries deterministically instead of hitting live external services in unit tests.
- Assert both happy-path outputs and failure paths (validation errors, empty states, `400`/`404` responses, and thrown errors).
- Avoid snapshot-only assertions for complex UI or payloads; pair assertions with explicit checks on key behavior and fields.
- Keep each test focused on a single behavior with minimal setup so failures pinpoint the exact broken requirement.