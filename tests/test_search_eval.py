import json

import pytest

from toolshake.evaluate import generic_trim, run_mode, static_lock, summarise, wilson
from toolshake.lock import Lock
from toolshake.model import CachedModel, CacheMiss, OpenAIModel, Reply
from toolshake.search import shake_tool
from toolshake.shaker import Shaker, group_paths, matches


def test_search_keeps_exactly_the_needed_fields(fake, cases):
    rule, stats = shake_tool(fake, cases)
    kept = set(rule.seen) - set(rule.drop)
    assert kept == {"/items/*/id", "/items/*/title", "/items/*/user/login"}
    assert stats.calls == fake.calls


def test_cheapest_carrier_of_the_same_information_survives(cases):
    """Regression: the first version kept a long URL because it contained the login."""
    for item in cases[1].response["items"]:
        item["user"]["url"] = f"https://api.example.com/users/{item['user']['login']}/repos"

    class Reader:
        name = "reader"

        def chat(self, messages, tools):
            return Reply("bob" if "bob" in messages[-1]["content"] else "NOT AVAILABLE")

    rule, _ = shake_tool(Reader(), cases[1:])
    assert set(rule.seen) - set(rule.drop) == {"/items/*/user/login"}


def test_search_skips_cases_that_fail_anyway(fake, cases):
    cases[1].expect["value"] = "somebody else"
    rule, stats = shake_tool(fake, cases)
    assert stats.skipped == ["c1"]
    assert "/items/*/user/login" in rule.drop


def test_search_refuses_when_nothing_passes(fake, cases):
    for case in cases:
        case.expect["value"] = "never"
    with pytest.raises(ValueError, match="nothing can be measured"):
        shake_tool(fake, cases)


def test_repeats_multiply_calls(fake, cases):
    _, one = shake_tool(fake, cases)
    _, two = shake_tool(fake, cases, repeats=2)
    assert two.calls > one.calls


def test_lock_round_trip_and_drift(tmp_path, fake, cases, payload):
    rule, _ = shake_tool(fake, cases)
    Lock({"list": rule}, "fake").save(tmp_path / "lock.json")
    lock = Lock.load(tmp_path / "lock.json")
    assert lock.tools["list"].drop == rule.drop
    assert lock.tools["list"].drift(payload) == []
    payload["items"][0]["priority"] = 1
    assert lock.tools["list"].drift(payload) == ["/items/*/priority"]


def test_lock_rejects_other_formats(tmp_path):
    (tmp_path / "x.json").write_text('{"format": 99, "tools": {}}')
    with pytest.raises(ValueError, match="99"):
        Lock.load(tmp_path / "x.json")


def test_expand_mode_recovers_a_dropped_field(fake, cases):
    rule, _ = shake_tool(fake, cases[:1])  # never saw the login question
    lock = Lock({"list": rule})
    assert not run_mode(fake, "shaken", cases[1], lock, lock).ok
    outcome = run_mode(fake, "shaken+expand", cases[1], lock, lock)
    assert outcome.ok and outcome.expands == 1


def test_expand_errors_and_eviction(fake, cases, payload):
    rule, _ = shake_tool(fake, cases)
    shaker = Shaker(Lock({"list": rule}), keep=1)
    first, second = shaker.shake("list", payload), shaker.shake("list", payload)
    with pytest.raises(KeyError, match="expired"):
        shaker.expand(first.ref, ["/total"])
    with pytest.raises(KeyError, match="none of these"):
        shaker.expand(second.ref, ["/items/*/id"])
    assert shaker.expand(second.ref, ["/total"])["total"] == 2
    assert shaker.shake("unknown tool", payload).value is payload


@pytest.mark.parametrize(
    ("field", "ok"),
    [
        ("/items/*/user", True),
        ("/items/0/user/login", True),
        ("user", True),
        ("user/login", True),
        ("/items/*/{user}", True),
        ("use", False),
        ("/items/*/use", False),
        ("", False),
        ("/", False),
    ],
)
def test_field_names_models_write(field, ok):
    assert matches("/items/*/user/login", field) is ok


def test_note_names_each_parent_once():
    paths = ["/items/*/id", "/items/*/url", "/total"]
    assert group_paths(paths) == "/items/*/{id, url} /{total}"


def test_static_lock_keeps_matching_values_only(cases):
    rule = static_lock(cases).tools["list"]
    assert set(rule.seen) - set(rule.drop) == {
        "/total",  # its value 2 also occurs in "Login of 2?"
        "/items/*/id",
        "/items/*/title",
        "/items/*/user/login",
    }


def test_generic_trim():
    value = {"html_url": "x", "note": None, "a": {"node_id": "y"}, "n": 0, "ok": False}
    assert generic_trim(value) == {"n": 0, "ok": False}


def test_summary_counts(fake, cases):
    rule, _ = shake_tool(fake, cases[:1])
    lock = Lock({"list": rule})
    results = {m: [run_mode(fake, m, c, lock, lock) for c in cases] for m in ("full", "shaken")}
    full, shaken = summarise(results)
    assert (full["correct"], shaken["correct"]) == (2, 1)
    assert (shaken["broke"], shaken["fixed"], shaken["abstained"]) == (1, 0, 1)
    assert shaken["tokens_saved"] > 0


def test_wilson():
    low, high = wilson(10, 10)
    assert 0.7 < low < 0.75 and high == 1.0
    assert wilson(0, 0) == (0.0, 1.0)


def test_cache_records_then_replays(tmp_path, fake, cases):
    path = tmp_path / "cache.jsonl"
    live = CachedModel(path, "fake", fake)
    rule, _ = shake_tool(live, cases)
    replay = CachedModel(path, "fake")
    again, _ = shake_tool(replay, cases)
    assert again.drop == rule.drop and replay.misses == 0
    cases[0].question = "Something new?"
    with pytest.raises(CacheMiss):
        shake_tool(replay, cases)


def test_openai_message_conversion():
    call = {"function": {"name": "t", "arguments": {"a": 1}}}
    messages = [
        {"role": "assistant", "content": "", "tool_calls": [call]},
        {"role": "tool", "tool_name": "t", "content": "{}"},
    ]
    out = OpenAIModel._convert(messages)
    assert json.loads(out[0]["tool_calls"][0]["function"]["arguments"]) == {"a": 1}
    assert out[1] == {"role": "tool", "content": "{}", "tool_call_id": "call_1"}
