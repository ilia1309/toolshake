# toolshake

[![CI](https://github.com/ilia1309/toolshake/actions/workflows/ci.yml/badge.svg)](https://github.com/ilia1309/toolshake/actions/workflows/ci.yml)

**Tree-shaking for LLM tool outputs.** toolshake measures which JSON fields your agent
needs, writes them to a lock file, and removes the rest before they reach the model.

On held-out data with an 8B local model:

- **Questions of a kind the search has seen:** 47 of 48 correct with **82% fewer prompt tokens**
  (full output: 48 of 48).
- **New kinds of question:** 0 of 36 from the trimmed data alone. With the expand tool the agent
  gets 36 of 36, but then it saves no tokens (1% more than full output).

**Use it when** you can list the kinds of question your agent gets, such as a fixed workflow.
**Do not use it when** you cannot, such as an open-ended assistant. A simple heuristic that
strips links and ids saved 18% here without losing a single answer, and is the safer choice.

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
uv run toolshake inspect benchmarks/payloads/list_issues-5.json --top 8
```

![Output of toolshake inspect](docs/img/inspect.svg)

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

Install the command:

```bash
uv tool install git+https://github.com/ilia1309/toolshake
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

## Results

| Method | Known kinds: correct | Tokens saved | New kinds: correct | Tokens saved |
|---|---|---|---|---|
| Full output | 48/48 | 0% | 36/36 | 0% |
| Simple heuristic: remove links, opaque ids, empty values | 48/48 | 18% | 36/36 | 18% |
| Static match: keep fields whose value appears in a training question or answer | 44/48 | 80% | 0/36 | 80% |
| **toolshake, trimmed data only** | 47/48 | 82% | 0/36 | 82% |
| **toolshake with the expand tool** | 44/48 | 35% | 36/36 | -1% |

Model: Qwen3-VL 8B Instruct (4-bit, Ollama), temperature 0. "Tokens saved" is prompt tokens
compared with full output, including the omission note and all expand calls.

**Setup.** Four tools (issues, orders, weather, flights) return synthetic data shaped like common
APIs. The search used 32 questions on 8 payloads. The held-out test has 84 questions on 12 other
payloads. Expected answers are computed by code, not by a model. The search needed 521 model
calls and kept 21 of 146 fields.

**What went wrong**

- With trimmed data only, 13 of the 36 new kinds of question got a confident wrong answer
  instead of "not available". Asked for the assignee, for example, the model can name the author.
- With the expand tool, 4 of 48 known questions broke. In three of them the model gave an order
  total that was about one shipping fee too high.
- For flights, the search kept `price/base` and dropped the final price, because both rank the
  offers in the same order in the training data. Review the lock file before you use it.

**Two rounds.** In a first round, on other payloads, the expand tool recovered only 20 of 36 new
kinds of question. In 12 of the 16 failures the model wrote the call as text instead of making it.
I then compared three wordings of the note on separate tuning questions and tested the best one
on new payloads. The new wording also has a cost: on known kinds, savings with the expand tool
fell from 60% to 35% and correct answers from 48 to 44 of 48. The round 1 report is
[in the git history](https://github.com/ilia1309/toolshake/blob/8583a55/benchmarks/results.json).

With 48 and 36 questions the uncertainty is large: 47 of 48 has a 95% interval of 89% to 100%.
[results.json](benchmarks/results.json) has all intervals and every wrong answer.

**Check the numbers yourself.** All model answers are recorded, so this needs no model. CI runs
it on every push:

```bash
./benchmarks/reproduce.sh
```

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

- **It only protects what you test.** Fields that no case needs are dropped. The "new
  kinds" columns above show what happens then.
- The benchmark is small and uses synthetic data shaped like common APIs. It covers one
  8B model and one data tool call per question. Longer agent runs are not measured.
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
