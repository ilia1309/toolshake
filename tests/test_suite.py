import json

import pytest

from toolshake.suite import grade, load_suite


@pytest.mark.parametrize(
    ("answer", "kind", "value", "ok"),
    [
        ("Mobile beta", "text", "mobile beta", True),
        ("The title is Mobile beta.", "text", "Mobile beta", True),
        ("Mobile betas", "text", "Mobile beta", False),
        ("paid", "text", "unpaid", False),
        ("unpaid", "text", "paid", False),
        ("", "text", "paid", False),
        (
            "it could be paid or pending or refunded or something else entirely",
            "text",
            "paid",
            False,
        ),
        ("08:05", "text", "08:05", True),
        ("€1,234.50", "number", 1234.5, True),
        ("-3", "number", -3, True),
        ("3", "number", -3, False),
        ("12 or 13", "number", 12, False),
        ("NOT AVAILABLE", "number", 0, False),
        ("412, 77", "set", [77, 412], True),
        ("412 and 77", "set", [77, 412], True),
        ("412", "set", [77, 412], False),
        ("412, 77, 5", "set", [77, 412], False),
    ],
)
def test_grade(answer, kind, value, ok):
    assert grade(answer, {"type": kind, "value": value}) is ok


def test_load_reads_response_file_and_filters(tmp_path):
    (tmp_path / "r.json").write_text('{"a": 1}')
    base = {"tool": "t", "question": "q", "expect": {"type": "number", "value": 1}}
    lines = [
        {**base, "id": "1", "response_file": "r.json"},
        {**base, "id": "2", "response": {"a": 2}, "split": "test"},
    ]
    path = tmp_path / "s.jsonl"
    path.write_text("\n".join(map(json.dumps, lines)))
    assert load_suite(path, "train")[0].response == {"a": 1}
    assert len(load_suite(path)) == 2


@pytest.mark.parametrize("bad", ['{"id": "1"}', "not json"])
def test_bad_line_names_file_and_line(tmp_path, bad):
    path = tmp_path / "s.jsonl"
    path.write_text(bad)
    with pytest.raises(ValueError, match=r"s\.jsonl:1"):
        load_suite(path)
