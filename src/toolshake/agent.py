"""The smallest agent step that matters: question, tool result, answer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .model import Model
from .shaker import EXPAND_DESCRIPTION, EXPAND_SCHEMA, EXPAND_TOOL, Shaker, compact
from .suite import Case, grade

SYSTEM = (
    "You answer questions using tool results. Reply with only the answer: no explanation, "
    "no full sentence. Give several values as a comma-separated list. "
    "If the tool results do not contain the answer, reply exactly: NOT AVAILABLE"
)
EXPAND_SPEC = {
    "type": "function",
    "function": {
        "name": EXPAND_TOOL,
        "description": EXPAND_DESCRIPTION,
        "parameters": EXPAND_SCHEMA,
    },
}
MAX_EXPANDS = 2


@dataclass
class Outcome:
    case: str
    ok: bool
    answer: str
    prompt_tokens: int
    seconds: float
    expands: int = 0

    @property
    def abstained(self) -> bool:
        return "not available" in self.answer.casefold()


def _call(name: str, arguments: dict[str, Any]) -> dict:
    function = {"name": name, "arguments": arguments}
    return {"role": "assistant", "content": "", "tool_calls": [{"function": function}]}


def run_case(
    model: Model,
    case: Case,
    transform: Callable[[Any], Any] | None = None,
    shaker: Shaker | None = None,
) -> Outcome:
    """Answer one case. ``transform`` edits the result; ``shaker`` adds the expand tool."""
    tools: list[dict] = []
    if shaker is not None:
        shaken = shaker.shake(case.tool, case.response)
        content = compact(shaken.value)
        if shaken.omitted:
            content += "\n" + shaken.note
            tools = [EXPAND_SPEC]
    else:
        content = compact(transform(case.response) if transform else case.response)
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": case.question},
        _call(case.tool, case.args),
        {"role": "tool", "tool_name": case.tool, "content": content},
    ]
    tokens, seconds, expands = 0, 0.0, 0
    while True:
        reply = model.chat(messages, tools if expands < MAX_EXPANDS else [])
        tokens += reply.prompt_tokens
        seconds += reply.seconds
        call = next((c for c in reply.calls if c["name"] == EXPAND_TOOL), None)
        if call is None or shaker is None or expands >= MAX_EXPANDS:
            break
        expands += 1
        arguments = call.get("arguments") or {}
        fields = arguments.get("fields") or []
        try:
            fields = [fields] if isinstance(fields, str) else [str(f) for f in fields]
            result = compact(shaker.expand(str(arguments.get("ref")), fields))
        except KeyError as error:
            result = f"error: {error.args[0]}"
        messages += [
            _call(EXPAND_TOOL, arguments),
            {"role": "tool", "tool_name": EXPAND_TOOL, "content": result},
        ]
    ok = grade(reply.text, case.expect)
    return Outcome(case.id, ok, reply.text, tokens, seconds, expands)
