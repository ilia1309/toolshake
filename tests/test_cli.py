import json
from pathlib import Path

from toolshake.cli import main

ROOT = Path(__file__).parent.parent
ISSUES = str(ROOT / "benchmarks/payloads/list_issues-0.json")


def write_lock(tmp_path):
    lock = {"format": 1, "tools": {"t": {"drop": ["/a"], "seen": ["/a", "/b"], "info": {}}}}
    (tmp_path / "lock.json").write_text(json.dumps(lock))
    (tmp_path / "v.json").write_text('{"a": 1, "b": 2, "c": 3}')
    return ["t", str(tmp_path / "v.json"), "--lock", str(tmp_path / "lock.json")]


def test_inspect(capsys):
    assert main(["inspect", ISSUES, "--top", "3"]) == 0
    assert "/items/*/" in capsys.readouterr().out


def test_apply_and_drift(tmp_path, capsys):
    rest = write_lock(tmp_path)
    assert main(["apply", *rest]) == 0
    assert json.loads(capsys.readouterr().out) == {"b": 2, "c": 3}
    assert main(["drift", *rest]) == 1
    assert "new field: /c" in capsys.readouterr().out


def test_errors_are_short(tmp_path, capsys):
    rest = write_lock(tmp_path)
    assert main(["apply", "missing", *rest[1:]]) == 2
    assert main(["inspect", str(tmp_path / "nope.json")]) == 2
    assert "error:" in capsys.readouterr().err
