# API & Tooling Standards

- Every model turn that requests tool execution must return structured tool calls and loop on `stop_reason == "tool_use"`.
- Loop termination must be governed by `stop_reason == "end_turn"` rather than hardcoded turn caps.
- Tool errors must be returned as structured error payloads rather than silently swallowed.