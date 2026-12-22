"""Test cases (one JSON object per line) and deterministic grading."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Case:
    id: str
    tool: str
    question: str
    response: Any
    expect: dict[str, Any]
    args: dict[str, Any] = field(default_factory=dict)
    split: str = "train"


def load_suite(path: str | Path, split: str | None = None) -> list[Case]:
    path = Path(path)
    cases = []
    for number, line in enumerate(path.read_text("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            if "response_file" in raw:
                source = path.parent / raw.pop("response_file")
                raw["response"] = json.loads(source.read_text("utf-8"))
            case = Case(**raw)
            if case.expect["type"] not in GRADERS or "value" not in case.expect:
                raise ValueError(f"bad expect: {case.expect}")
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"{path}:{number}: {error}") from error
        cases.append(case)
    if len({c.id for c in cases}) != len(cases):
        raise ValueError(f"{path}: case ids must be unique")
    return [c for c in cases if split is None or c.split == split]


def _norm(text: Any) -> str:
    return " ".join(re.findall(r"[^\W_]+", str(text).casefold()))


def _text(answer: str, want: Any) -> bool:
    """The expected words appear in order, and the answer is not a long hedge."""
    got, need = _norm(answer), _norm(want)
    short = len(got.split()) <= len(need.split()) + 8
    return bool(need) and short and f" {need} " in f" {got} "


def _number(answer: str, want: Any) -> bool:
    """Exactly one distinct number, equal to the expected one."""
    found = re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d{3}\b)", "", answer))
    return len({float(n) for n in found}) == 1 and abs(float(found[0]) - float(want)) < 0.005


def _set(answer: str, want: list[Any]) -> bool:
    got = {_norm(part) for part in re.split(r"[,;\n]|\band\b", answer)} - {""}
    return got == {_norm(item) for item in want}


GRADERS = {"text": _text, "number": _number, "set": _set}


def grade(answer: str, expect: dict[str, Any]) -> bool:
    return GRADERS[expect["type"]](answer, expect["value"])
