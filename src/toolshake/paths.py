"""General field paths for JSON values, and projection by path.

A path is a JSON Pointer in which every array index is replaced by ``*``:
``/items/*/user/login`` means "the login of the user of every item".
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

_GONE = object()


def escape(key: str) -> str:
    """Escape a key as JSON Pointer does. A key that is literally ``*`` becomes ``~2``."""
    return "~2" if key == "*" else key.replace("~", "~0").replace("/", "~1")


def leaves(value: Any, path: str = "") -> Iterator[tuple[str, Any]]:
    """Yield (path, value) for each scalar and each empty container."""
    if isinstance(value, dict) and value:
        for key, child in value.items():
            yield from leaves(child, f"{path}/{escape(key)}")
    elif isinstance(value, list) and value:
        for child in value:
            yield from leaves(child, f"{path}/*")
    else:
        yield path, value


def leaf_paths(values: Iterable[Any]) -> list[str]:
    """Distinct leaf paths of several payloads, in first-seen order."""
    return list(dict.fromkeys(path for value in values for path, _ in leaves(value)))


def is_under(path: str, ancestor: str) -> bool:
    return path == ancestor or path.startswith(ancestor + "/")


def prunable(seen: Iterable[str], drop: Iterable[str]) -> set[str]:
    """Containers whose every known leaf is dropped, so the empty shell can go too."""
    dropped = set(drop)
    containers: set[str] = set()
    alive: set[str] = set()
    for leaf in seen:
        parent = leaf
        while "/" in parent:
            parent = parent.rpartition("/")[0]
            if parent:
                (containers if leaf in dropped else alive).add(parent)
    return containers - alive


def project(value: Any, drop: set[str], prune: set[str], omitted: set[str] | None = None) -> Any:
    """Remove dropped leaves. Anything not listed in ``drop`` stays (fail-open)."""
    found: set[str] = set()

    def walk(node: Any, path: str) -> Any:
        if isinstance(node, dict) and node:
            kept: Any = {}
            for key, child in node.items():
                new = walk(child, f"{path}/{escape(key)}")
                if new is not _GONE:
                    kept[key] = new
        elif isinstance(node, list) and node:
            kept = [new for child in node if (new := walk(child, f"{path}/*")) is not _GONE]
        else:
            if path and path in drop:
                found.add(path)
                return _GONE
            return node
        if not kept and path in prune:
            found.add(path)
            return _GONE
        return kept

    result = walk(value, "")
    if omitted is not None:
        # Report the highest omitted container instead of each of its fields.
        omitted.update(p for p in found if not any(p != q and is_under(p, q) for q in found))
    return result
