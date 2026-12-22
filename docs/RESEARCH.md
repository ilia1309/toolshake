# Research and decision

Date: 22 December 2026. Method: GitHub repository search plus web search. This was a
time-boxed scan, not a full survey. Descriptions of other tools come from their own
pages; I did not benchmark them.

## Ideas compared

| Idea | What already exists | Gap left | Verdict |
|---|---|---|---|
| Mutation testing for prompts and evals ("would your evals notice a broken prompt?") | [muteval](https://pypi.org/project/muteval/), [llm-mutation](https://pypi.org/project/llm-mutation/), [clastogen](https://github.com/burakkaygusuz/clastogen) | Small. muteval already mutates prompts, context, tools and models | Rejected |
| Check that MCP annotations such as `readOnlyHint` are true | [mcp-annotation-check](https://github.com/anip-protocol/mcp-annotation-check), [hintlint](https://github.com/complira/hintlint), [dssguard](https://github.com/ranausmanai/dssguard) | Small. Static, dynamic and runtime versions all exist | Rejected |
| **Find which tool-response fields an agent needs, and drop the rest** | [mcp-rtk](https://github.com/ThomasTartrau/mcp-rtk), [headroom](https://github.com/chopratejas/headroom) | Nothing found that *measures* need per field and tests the result on held-out questions | **Chosen** |

Also checked and dropped: fault injection for agents
([agentbreak](https://pypi.org/project/agentbreak/), [mcp-drill](https://pypi.org/project/mcp-drill/))
and shrinking failing agent traces ([failmin](https://pypi.org/project/failmin/)).

## Closest tools to the chosen idea

- **mcp-rtk** is an MCP proxy with a filter pipeline, including `keep_fields` and
  `strip_fields`. A person decides which fields go in those lists.
- **headroom** compresses tool output with general statistics (variance, uniqueness,
  change points) and can fetch the original back. It does not use your tasks to decide.
- **MuleSoft's payload policy** is commercial. It
  [removes nulls and reformats repeated JSON](https://docs.mulesoft.com/gateway/latest/policies-included-mcp-payload-optimization).

## Why the need looks real

- Developers already trim responses by hand and warn that removing too much hurts the
  agent ([example](https://towardsai.net/p/machine-learning/making-agentic-tool-usage-91-more-efficient-with-json-response-filtering)).
- Another developer describes an agent failing after compression
  [lost one field name](https://dev.to/lars_winstand/i-stopped-trusting-same-answers-fewer-tokens-after-watching-an-agent-lose-1-field-name-and-burn-54a8).

The missing step is evidence: which fields can go, and what breaks when they do.

## Decision

Build `toolshake`. It borrows two known ideas: tree-shaking from JavaScript bundlers and
delta debugging ([Zeller and Hildebrandt](https://arxiv.org/pdf/cs/0012009)). The new part
is the combination: group-testing ablation driven by the user's own tasks, a reviewable
lock file, fail-open handling of unknown fields, and a held-out evaluation that includes
questions the search never saw.
