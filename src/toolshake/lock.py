"""The lock file: which fields each tool may drop, and which fields were ever seen."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

from .paths import leaf_paths, prunable

FORMAT = 1


@dataclass
class ToolRule:
    drop: list[str]
    seen: list[str]
    info: dict[str, Any] = field(default_factory=dict)

    @cached_property
    def drop_set(self) -> set[str]:
        return set(self.drop)

    @cached_property
    def prune(self) -> set[str]:
        return prunable(self.seen, self.drop)

    def drift(self, value: Any) -> list[str]:
        """Fields in ``value`` that the search never saw. They are kept at runtime."""
        seen = set(self.seen)
        return [path for path in leaf_paths([value]) if path not in seen]


@dataclass
class Lock:
    tools: dict[str, ToolRule]
    model: str = ""

    @classmethod
    def load(cls, path: str | Path) -> Lock:
        raw = json.loads(Path(path).read_text("utf-8"))
        if raw.get("format") != FORMAT:
            raise ValueError(f"{path}: unsupported lock format {raw.get('format')!r}")
        tools = {name: ToolRule(**rule) for name, rule in raw["tools"].items()}
        return cls(tools=tools, model=raw.get("model", ""))

    def save(self, path: str | Path) -> None:
        tools = {
            name: {"info": rule.info, "drop": sorted(rule.drop), "seen": sorted(rule.seen)}
            for name, rule in sorted(self.tools.items())
        }
        raw = {"format": FORMAT, "model": self.model, "tools": tools}
        Path(path).write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n", "utf-8")
