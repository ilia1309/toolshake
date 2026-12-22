"""The committed benchmark must match its generator, and every label must be reachable."""

import importlib.util
import json
from pathlib import Path

from toolshake.suite import grade, load_suite

BENCH = Path(__file__).parent.parent / "benchmarks"


def test_files_match_generator():
    spec = importlib.util.spec_from_file_location("generate", BENCH / "generate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    payloads, cases = module.build()
    for name, data in payloads.items():
        assert json.loads((BENCH / name).read_text("utf-8")) == data
    lines = (BENCH / "suite.jsonl").read_text("utf-8").splitlines()
    assert [json.loads(line) for line in lines] == json.loads(json.dumps(cases))


def test_expected_answers_pass_their_own_grader():
    for case in load_suite(BENCH / "suite.jsonl"):
        value = case.expect["value"]
        answer = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
        assert grade(answer, case.expect), case.id


def test_splits_do_not_share_payloads():
    cases = load_suite(BENCH / "suite.jsonl")
    train = {json.dumps(c.response) for c in cases if c.split == "train"}
    held_out = {json.dumps(c.response) for c in cases if c.split != "train"}
    assert not train & held_out
