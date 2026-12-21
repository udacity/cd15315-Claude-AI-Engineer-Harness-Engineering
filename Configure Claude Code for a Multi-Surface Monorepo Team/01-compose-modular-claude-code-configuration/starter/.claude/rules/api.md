---
paths: ["src/api/**/*"]
---

# API Conventions

- Validate request bodies, query params, and route parameters at the handler entry point (`req.body`, `req.query`, `req.params`) before calling service or `src/db/` repository functions.
- Reject malformed or missing inputs early with HTTP `400` and a structured validation error payload.
- Enforce authentication and authorization checks before executing state-changing operations, returning `401` when unauthenticated or `403` when unauthorized.
- Return `404` when a requested resource or entity ID does not exist in the store.
- Map expected domain/conflict errors cleanly to appropriate HTTP status codes (`400`, `409`, `422`) rather than generic `500` responses.
- Catch unexpected errors in route handlers or error middleware and return a safe JSON error response with status `500`.
- Never leak raw error stack traces, internal file paths, or PostgreSQL driver error messages to API clients.
- Delegate all database queries and SQL operations to repository modules under `src/db/` rather than embedding SQL inside `src/api/` handlers.
- Keep HTTP status codes, headers, and response JSON shapes consistent across endpoints in `src/api/`.
- Check boundary and empty/null cases (empty arrays, missing optional fields, invalid IDs) in handler logic.