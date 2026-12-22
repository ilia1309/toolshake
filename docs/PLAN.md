# Plan

1. `paths`: turn JSON into general field paths (`/items/*/user/login`) and project it.
2. `search`: drop groups of fields, re-ask the model, bisect on failure.
3. `lock`: store the result as a small file that can be reviewed in a pull request.
4. `proxy`: apply the lock to any stdio MCP server, with an `expand` tool as escape hatch.
5. Benchmark: train questions, held-out questions of the same kind, and new kinds of
   question. Baselines: full output, a generic heuristic, and a static value match.
6. Record all model answers, so anyone can recompute the numbers without a GPU.

Later change: a `dev` split was added to tune the omission note without touching the test data.

Not in scope: free-text outputs, HTTP transport, choosing tools.
