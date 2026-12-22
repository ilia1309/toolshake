"""Runtime: apply a lock to tool results and serve omitted fields on request."""

from __future__ import annotations

import json
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from .lock import Lock
from .paths import is_under, project

EXPAND_TOOL = "toolshake_expand"
EXPAND_DESCRIPTION = (
    "Return fields that were omitted from an earlier tool result. "
    "Call it only when the visible fields cannot answer the question."
)
EXPAND_SCHEMA = {
    "type": "object",
    "properties": {
        "ref": {"type": "string", "description": "The ref from the omission note."},
        "fields": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Omitted field paths, copied from the note.",
        },
    },
    "required": ["ref", "fields"],
}


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


@dataclass
class Shaken:
    value: Any
    omitted: list[str]
    ref: str | None = None

    @property
    def note(self) -> str:
        if not self.omitted:
            return ""
        return (
            f"[toolshake] Omitted fields: {', '.join(self.omitted)}. If the answer needs one "
            f'of them, call {EXPAND_TOOL} with ref "{self.ref}".'
        )


class Shaker:
    """Holds the newest ``keep`` full results in memory so they can be expanded."""

    def __init__(self, lock: Lock, keep: int = 32):
        self.lock = lock
        self.keep = keep
        self._full: OrderedDict[str, tuple[str, Any]] = OrderedDict()
        self._count = 0

    def shake(self, tool: str, value: Any) -> Shaken:
        rule = self.lock.tools.get(tool)
        if rule is None or not rule.drop:
            return Shaken(value, [])
        omitted: set[str] = set()
        small = project(value, rule.drop_set, rule.prune, omitted)
        if not omitted:
            return Shaken(value, [])
        self._count += 1
        ref = f"r{self._count}"
        self._full[ref] = (tool, value)
        while len(self._full) > self.keep:
            self._full.popitem(last=False)
        return Shaken(small, sorted(omitted), ref)

    def expand(self, ref: str, fields: list[str]) -> Any:
        """The shaken result again, this time with ``fields`` left in."""
        if ref not in self._full:
            raise KeyError(f"unknown or expired ref {ref!r}; call the original tool again")
        tool, value = self._full[ref]
        rule = self.lock.tools[tool]
        wanted = [f for f in fields if f.startswith("/")]
        known = [f for f in wanted if any(is_under(d, f) for d in rule.drop)]
        if not known:
            raise KeyError(f"none of these fields were omitted: {fields}")
        back = {d for d in rule.drop if any(is_under(d, f) for f in known)}
        drop = rule.drop_set - back
        return project(
            value, drop, {p for p in rule.prune if not any(is_under(b, p) for b in back)}
        )
