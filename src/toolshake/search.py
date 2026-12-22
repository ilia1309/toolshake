"""Find droppable fields by group testing: drop many at once, bisect when a case breaks.

Fields are tried from most to least expensive. When two fields carry the same information
(a login, and a URL that contains the login), the expensive one goes and the cheap one stays.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .agent import run_case
from .lock import ToolRule
from .model import Model
from .paths import leaf_paths, leaves, project, prunable
from .shaker import compact
from .suite import Case


def by_cost(cases: list[Case], seen: list[str]) -> list[str]:
    """Fields sorted by the characters they use across all payloads, largest first."""
    cost = dict.fromkeys(seen, 0)
    for case in cases:
        for path, value in leaves(case.response):
            cost[path] += len(path.rpartition("/")[2]) + len(compact(value))
    return sorted(seen, key=lambda path: -cost[path])


@dataclass
class SearchStats:
    trials: int = 0
    calls: int = 0
    skipped: list[str] = field(default_factory=list)  # cases that fail with full output


def shake_tool(
    model: Model,
    cases: list[Case],
    repeats: int = 1,
    log: Callable[[str], None] = lambda _: None,
) -> tuple[ToolRule, SearchStats]:
    """Search one tool. Every accepted drop keeps all usable cases passing."""
    stats = SearchStats()
    seen = leaf_paths(case.response for case in cases)

    def passes(case: Case, drop: set[str]) -> bool:
        prune = prunable(seen, drop)
        for _ in range(repeats):
            stats.calls += 1
            if not run_case(model, case, lambda v: project(v, drop, prune)).ok:
                return False
        return True

    active = []
    for case in cases:
        if passes(case, set()):
            active.append(case)
        else:
            stats.skipped.append(case.id)
    if not active:
        raise ValueError("no case passes with the full output, so nothing can be measured")

    dropped: set[str] = set()

    def attempt(group: list[str]) -> None:
        stats.trials += 1
        trial = dropped | set(group)
        for case in active:
            if not passes(case, trial):
                # Ask the case that just failed first next time: it is likely to fail again.
                active.remove(case)
                active.insert(0, case)
                break
        else:
            dropped.update(group)
            log(f"  drop {len(group):>3} field(s)")
            return
        if len(group) == 1:
            log(f"  keep {group[0]}  (needed by {active[0].id})")
            return
        middle = len(group) // 2
        attempt(group[:middle])
        attempt(group[middle:])

    attempt(by_cost(cases, seen))
    prune = prunable(seen, dropped)
    before = sum(len(compact(c.response)) for c in cases)
    after = sum(len(compact(project(c.response, dropped, prune))) for c in cases)
    info = {
        "cases": len(active),
        "skipped_cases": stats.skipped,
        "trials": stats.trials,
        "model_calls": stats.calls,
        "chars_before": before,
        "chars_after": after,
    }
    return ToolRule(drop=sorted(dropped), seen=seen, info=info), stats
