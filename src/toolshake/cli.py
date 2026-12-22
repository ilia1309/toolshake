"""Command line interface."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .evaluate import MODES, run_mode, static_lock, summarise, to_markdown
from .lock import Lock
from .model import CachedModel, CacheMiss, OllamaModel, OpenAIModel
from .paths import leaves
from .proxy import run_proxy
from .search import shake_tool
from .shaker import Shaker, compact
from .suite import load_suite

DEFAULT_MODEL = "qwen3-vl:8b-instruct"


def say(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def read_json(path: str) -> Any:
    return json.loads(sys.stdin.read() if path == "-" else Path(path).read_text("utf-8"))


def build_model(args: argparse.Namespace) -> CachedModel:
    if args.replay:
        return CachedModel(args.replay, args.model)
    inner = OpenAIModel(args.model, args.base_url) if args.base_url else OllamaModel(args.model)
    return CachedModel(args.cache, args.model, inner)


def cmd_inspect(args: argparse.Namespace) -> int:
    value = read_json(args.file)
    sizes: dict[str, int] = {}
    for path, leaf in leaves(value):
        key = path.rpartition("/")[2]
        name = 0 if key == "*" else len(key) + 3
        sizes[path] = sizes.get(path, 0) + len(compact(leaf)) + name + 1
    total = sum(sizes.values()) or 1
    print(f"{len(compact(value))} characters, {len(sizes)} distinct fields\n")
    for path, size in sorted(sizes.items(), key=lambda item: -item[1])[: args.top]:
        share = size / total
        print(f"{share:6.1%}  {'█' * max(1, round(share * 60)):<18} {path or '/'}")
    return 0


def cmd_shake(args: argparse.Namespace) -> int:
    model = build_model(args)
    cases = load_suite(args.suite, args.split)
    if not cases:
        say(f"no cases in split {args.split!r}")
        return 2
    lock = Lock({}, args.model)
    for tool in dict.fromkeys(c.tool for c in cases):
        mine = [c for c in cases if c.tool == tool]
        say(f"{tool}: {len(mine)} cases")
        rule, stats = shake_tool(model, mine, args.repeats, say)
        lock.tools[tool] = rule
        for case in stats.skipped:
            say(f"  skipped {case}: wrong even with the full output")
        before, after = rule.info["chars_before"], rule.info["chars_after"]
        say(
            f"  => kept {len(rule.seen) - len(rule.drop)} of {len(rule.seen)} fields, "
            f"{1 - after / before:.0%} fewer characters, {stats.calls} model calls"
        )
    lock.save(args.output)
    say(f"wrote {args.output}")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    model = build_model(args)
    lock = Lock.load(args.lock)
    static = static_lock(load_suite(args.suite, "train"))
    report: dict[str, Any] = {"model": args.model, "splits": {}}
    failed = False
    text = []
    for split in args.splits.split(","):
        cases = load_suite(args.suite, split)
        if not cases:
            say(f"no cases in split {split!r}")
            return 2
        results = {}
        for mode in MODES:
            results[mode] = [run_mode(model, mode, case, lock, static) for case in cases]
            say(f"{split} {mode}: {sum(o.ok for o in results[mode])}/{len(cases)}")
        rows = summarise(results)
        report["splits"][split] = {
            "summary": rows,
            "failures": [
                {"mode": mode, "case": o.case, "answer": o.answer}
                for mode, outcomes in results.items()
                for o in outcomes
                if not o.ok
            ],
        }
        text.append(to_markdown(split, rows))
        by_mode = {r["mode"]: r for r in rows}
        lost = by_mode["full"]["correct"] - by_mode[args.gate_mode]["correct"]
        failed |= args.max_lost is not None and lost > args.max_lost
    print("\n".join(text))
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", "utf-8")
    if failed:
        say(f"FAILED: {args.gate_mode} lost more than {args.max_lost} case(s) in a split")
    return int(failed)


def cmd_apply(args: argparse.Namespace) -> int:
    lock = Lock.load(args.lock)
    if args.tool not in lock.tools:
        say(f"{args.tool!r} is not in the lock; it has: {', '.join(lock.tools)}")
        return 2
    value = read_json(args.file)
    shaken = Shaker(lock).shake(args.tool, value)
    print(json.dumps(shaken.value, indent=2, ensure_ascii=False))
    before, after = len(compact(value)), len(compact(shaken.value))
    say(f"{before} -> {after} characters ({1 - after / before:.0%} less)")
    return 0


def cmd_drift(args: argparse.Namespace) -> int:
    lock = Lock.load(args.lock)
    if args.tool not in lock.tools:
        say(f"{args.tool!r} is not in the lock; it has: {', '.join(lock.tools)}")
        return 2
    new = lock.tools[args.tool].drift(read_json(args.file))
    for path in new:
        print(f"new field: {path}")
    print(f"{len(new)} field(s) unknown to the lock" + (" (kept at runtime)" if new else ""))
    return 1 if new else 0


def cmd_proxy(args: argparse.Namespace) -> int:
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        say("give the server command after --")
        return 2
    return run_proxy(Shaker(Lock.load(args.lock)), command)


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="toolshake", description="Tree-shaking for tool outputs.")
    top.add_argument("--version", action="version", version=__version__)
    sub = top.add_subparsers(required=True)

    def add(name: str, run: Any, text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=text, description=text)
        p.set_defaults(run=run)
        return p

    def model_options(p: argparse.ArgumentParser) -> None:
        p.add_argument("--model", default=DEFAULT_MODEL)
        p.add_argument("--base-url", help="OpenAI-compatible server, for example .../v1")
        p.add_argument("--cache", default=".toolshake/cache.jsonl", help="record answers here")
        p.add_argument("--replay", help="use only answers recorded in this file; no model needed")

    p = add("inspect", cmd_inspect, "Show which fields of a JSON result cost most.")
    p.add_argument("file", help="JSON file, or - for stdin")
    p.add_argument("--top", type=int, default=15)

    p = add("shake", cmd_shake, "Find the fields your cases do not need and write a lock file.")
    p.add_argument("suite")
    p.add_argument("-o", "--output", default="toolshake.lock.json")
    p.add_argument("--split", default="train")
    p.add_argument("--repeats", type=int, default=1, help="every case must pass this many times")
    model_options(p)

    p = add("eval", cmd_eval, "Compare full, trimmed and shaken output on held-out cases.")
    p.add_argument("suite")
    p.add_argument("--lock", default="toolshake.lock.json")
    p.add_argument("--splits", default="seen_kind,new_kind")
    p.add_argument("--json", help="also write a report here")
    p.add_argument("--max-lost", type=int, help="exit 1 if more cases than this are lost")
    p.add_argument("--gate-mode", choices=MODES[1:], default="shaken+expand")
    model_options(p)

    p = add("apply", cmd_apply, "Shake one JSON result with a lock file.")
    p.add_argument("tool")
    p.add_argument("file", help="JSON file, or - for stdin")
    p.add_argument("--lock", default="toolshake.lock.json")

    p = add("drift", cmd_drift, "List fields the lock has never seen; exit 1 if there are any.")
    p.add_argument("tool")
    p.add_argument("file", help="JSON file, or - for stdin")
    p.add_argument("--lock", default="toolshake.lock.json")

    p = add("proxy", cmd_proxy, "Run a stdio MCP server behind the lock.")
    p.add_argument("--lock", default="toolshake.lock.json")
    p.add_argument("command", nargs=argparse.REMAINDER, help="-- server command")
    return top


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return args.run(args)
    except (OSError, ValueError, CacheMiss) as error:
        say(f"error: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
