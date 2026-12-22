"""Compare ways of trimming tool output on the same cases."""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from typing import Any

from .agent import Outcome, run_case
from .lock import Lock, ToolRule
from .model import Model
from .paths import leaf_paths, leaves, project
from .shaker import Shaker
from .suite import Case, _norm

NOISE_KEY = re.compile(r"(url|href|node_id|etag|avatar|gravatar)s?$", re.IGNORECASE)


def generic_trim(value: Any) -> Any:
    """Baseline "heuristic": what people strip by hand. Nulls, empties, links, opaque ids."""
    if isinstance(value, dict):
        out = {k: generic_trim(v) for k, v in value.items() if not NOISE_KEY.search(k)}
        return {k: v for k, v in out.items() if v not in (None, "", [], {})}
    if isinstance(value, list):
        return [generic_trim(v) for v in value]
    return value


def static_lock(train: list[Case]) -> Lock:
    """Baseline "static": keep fields whose value occurs in a question or an answer.

    It needs no model calls, but it cannot see fields used for comparing or adding up.
    """
    tools = {}
    for name in dict.fromkeys(c.tool for c in train):
        cases = [c for c in train if c.tool == name]
        seen = leaf_paths(c.response for c in cases)
        keep = set()
        for case in cases:
            want = case.expect["value"]
            words = want if isinstance(want, list) else [want]
            text = f" {_norm(case.question)} {' '.join(_norm(w) for w in words)} "
            for path, value in leaves(case.response):
                if value not in (None, "", [], {}) and f" {_norm(value)} " in text:
                    keep.add(path)
        tools[name] = ToolRule(drop=[p for p in seen if p not in keep], seen=seen)
    return Lock(tools)


def _projector(lock: Lock, tool: str) -> Callable[[Any], Any] | None:
    rule = lock.tools.get(tool)
    return (lambda v: project(v, rule.drop_set, rule.prune)) if rule else None


MODES = ("full", "heuristic", "static", "shaken", "shaken+expand")


def run_mode(model: Model, mode: str, case: Case, lock: Lock, static: Lock) -> Outcome:
    if mode == "full":
        return run_case(model, case)
    if mode == "heuristic":
        return run_case(model, case, generic_trim)
    if mode == "static":
        return run_case(model, case, _projector(static, case.tool))
    if mode == "shaken":
        return run_case(model, case, _projector(lock, case.tool))
    if mode == "shaken+expand":
        return run_case(model, case, shaker=Shaker(lock))
    raise ValueError(f"unknown mode {mode!r}")


def wilson(good: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95% confidence interval for a proportion; behaves well for small samples."""
    if not total:
        return 0.0, 1.0
    p, z2 = good / total, z * z
    middle = (p + z2 / (2 * total)) / (1 + z2 / total)
    half = z / (1 + z2 / total) * math.sqrt(p * (1 - p) / total + z2 / (4 * total**2))
    return max(0.0, middle - half), min(1.0, middle + half)


def summarise(results: dict[str, list[Outcome]]) -> list[dict[str, Any]]:
    """One row per mode. ``broke`` and ``fixed`` compare case by case with full output."""
    full = {o.case: o for o in results["full"]}
    full_tokens = sum(o.prompt_tokens for o in full.values())
    rows = []
    for mode, outcomes in results.items():
        good = sum(o.ok for o in outcomes)
        low, high = wilson(good, len(outcomes))
        tokens = sum(o.prompt_tokens for o in outcomes)
        rows.append(
            {
                "mode": mode,
                "cases": len(outcomes),
                "correct": good,
                "ci95": [round(low, 3), round(high, 3)],
                "wrong": sum(not o.ok and not o.abstained for o in outcomes),
                "abstained": sum(not o.ok and o.abstained for o in outcomes),
                "broke": sum(full[o.case].ok and not o.ok for o in outcomes),
                "fixed": sum(not full[o.case].ok and o.ok for o in outcomes),
                "prompt_tokens": round(tokens / len(outcomes)),
                "tokens_saved": round(1 - tokens / full_tokens, 3) if full_tokens else 0.0,
                "seconds": round(sum(o.seconds for o in outcomes) / len(outcomes), 2),
                "expands": sum(o.expands for o in outcomes),
            }
        )
    return rows


def to_markdown(title: str, rows: list[dict[str, Any]]) -> str:
    lines = [
        f"### {title}",
        "",
        "| Mode | Correct | 95% CI | Wrong answer | Said not available | Broke / fixed vs full "
        "| Prompt tokens | Saved |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        low, high = r["ci95"]
        lines.append(
            f"| {r['mode']} | {r['correct']}/{r['cases']} | {low:.0%} to {high:.0%} "
            f"| {r['wrong']} | {r['abstained']} | {r['broke']} / {r['fixed']} "
            f"| {r['prompt_tokens']} | {r['tokens_saved']:.0%} |"
        )
    return "\n".join(lines) + "\n"
