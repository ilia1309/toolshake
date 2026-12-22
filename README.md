# toolshake

[![CI](https://github.com/ilia1309/toolshake/actions/workflows/ci.yml/badge.svg)](https://github.com/ilia1309/toolshake/actions/workflows/ci.yml)

**Tree-shaking for LLM tool outputs.** toolshake measures which JSON fields your agent
needs, writes them to a lock file, and removes the rest before they reach the model.

@@HEADLINE@@

## The problem

Tools return far more JSON than an agent reads. One issue from an issue tracker carries
avatar links, node ids and API URLs next to its title. Every field costs tokens on each turn.

Trimming by hand is guesswork. Remove too little and you save nothing. Remove one field too
many and the agent gives worse answers, often without an error. toolshake replaces the guess
with a test: it removes fields, asks your questions again and keeps what changes the answers.

## How it works

```mermaid
flowchart LR
    S[Test cases:<br/>question, tool result,<br/>expected answer] --> G[Drop a group of fields]
    G --> M[Ask the model again]
    M -->|all correct| D[Group stays dropped]
    M -->|a case breaks| B[Split the group in half]
    B --> G
    D --> L[(toolshake.lock.json)]
    L --> P[MCP proxy]
    A[Agent] <--> P
    P <--> T[Any stdio MCP server]
```

1. **Search.** Fields are dropped in groups. If every case still passes, the whole group goes.
   If one breaks, the group is split in half and each half is tried. Expensive fields go
   first, so when a login also appears inside a long URL, the short field survives.
2. **Lock.** The result is a small JSON file that you can review in a pull request.
3. **Run.** A proxy applies the lock to any MCP server that talks over stdio. The server and
   the agent need no code changes.

Two safety rules:

- **Unknown fields stay.** If the API adds a field that the search never saw, it is kept.
  `toolshake drift` reports it.
- **Dropped fields can be fetched.** The proxy tells the agent what it left out and adds a
  `toolshake_expand` tool that returns those fields from memory.

## Quick start

You need [uv](https://docs.astral.sh/uv/). These steps need no model and no API key.

```bash
git clone https://github.com/ilia1309/toolshake && cd toolshake
uv sync
```

See which fields cost the most:

```bash
uv run toolshake inspect benchmarks/payloads/list_issues-5.json
```

Run a demo MCP server directly and through the proxy:

```bash
uv run python examples/try_proxy.py
```

![Demo: the same tool call directly and through the proxy](docs/img/proxy.svg)

### Use it on your own tools

Write one test case per line. Expected answers can be `text`, `number` or `set`:

```json
{"id": "1", "tool": "list_issues", "question": "Who opened issue 12?", "response_file": "issues.json", "expect": {"type": "text", "value": "ada"}}
```

Then search with a local [Ollama](https://ollama.com) model, or any OpenAI-compatible server
through `--base-url` (the key is read from `OPENAI_API_KEY`):

```bash
uv run toolshake shake cases.jsonl --model qwen3-vl:8b-instruct
```

Put the proxy in front of your server in the MCP client's configuration:

```json
{"command": "toolshake", "args": ["proxy", "--lock", "toolshake.lock.json", "--", "your-server", "--its-args"]}
```

| Command | Purpose |
|---|---|
| `inspect` | Show which fields use the most characters |
| `shake` | Run the search and write the lock file |
| `eval` | Compare trimming methods on held-out cases; `--max-lost 0` makes it a CI gate |
| `apply` | Shake one JSON file |
| `drift` | List fields the lock has never seen |
| `proxy` | Run an MCP server behind the lock |

@@RESULTS@@

## What is different from existing tools

This comes from a time-boxed search in December 2026, using the projects' own descriptions.
Details are in [docs/RESEARCH.md](docs/RESEARCH.md).

| | How it decides what to drop | Uses your tasks as evidence |
|---|---|---|
| [mcp-rtk](https://github.com/ThomasTartrau/mcp-rtk) | Filter rules, including field lists written by a person | No |
| [headroom](https://github.com/chopratejas/headroom) | General statistics about the data | No |
| **toolshake** | Drops fields and checks the answers | Yes |

The building blocks are not new: tree-shaking comes from JavaScript bundlers, and splitting
failing groups comes from [delta debugging](https://arxiv.org/pdf/cs/0012009).

## Limitations

- **It only protects what you test.** Fields that no case needs are dropped. `new_kind` above
  shows what happens then.
- The benchmark is small and uses synthetic data shaped like common APIs. It covers one
  8B model and one tool call per question. Longer agent runs are not measured.
- Only JSON results are shaken. Plain text passes through unchanged.
- The search assumes a mostly stable model. Use `--repeats` if answers vary.
- The proxy supports stdio servers, not HTTP. For tools in the lock it removes
  `outputSchema` and `structuredContent`, because a shaken result may not match them.

## Development

```bash
uv run pytest
uv run ruff check .
```

toolshake has no runtime dependencies. Development uses
[pytest](https://github.com/pytest-dev/pytest) (MIT), [ruff](https://github.com/astral-sh/ruff)
(MIT) and the official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
(MIT), which provides the client and server for the end-to-end test. Screenshots are made with
[rich](https://github.com/Textualize/rich) (MIT). The benchmark model is Qwen3-VL 8B, run with
Ollama.

Built with help from Claude Code.

## Licence

[MIT](LICENSE)
