import json

import pytest

from toolshake.model import Reply
from toolshake.suite import Case


class FakeModel:
    """Answers correctly only if every field a case needs is visible in the tool result."""

    name = "fake"

    def __init__(self, needs):
        self.needs = needs  # question -> (markers that must be visible, answer)
        self.calls = 0

    def chat(self, messages, tools):
        self.calls += 1
        content = messages[-1]["content"]
        markers, answer = self.needs[messages[1]["content"]]
        if all(marker in content for marker in markers):
            return Reply(answer, prompt_tokens=len(content))
        if tools:
            note = content.split("[toolshake]")[-1]
            ref = note.split('ref "')[1].split('"')[0]
            fields = note.split("fields: ")[1].split(". If")[0].split(", ")
            call = {
                "name": tools[0]["function"]["name"],
                "arguments": {"ref": ref, "fields": fields},
            }
            return Reply("", [call], prompt_tokens=len(content))
        return Reply("NOT AVAILABLE", prompt_tokens=len(content))


@pytest.fixture
def payload():
    return {
        "total": 2,
        "items": [
            {"id": 1, "title": "red door", "user": {"login": "ada", "url": "u1"}, "tags": ["a"]},
            {"id": 2, "title": "blue door", "user": {"login": "bob", "url": "u2"}, "tags": []},
        ],
    }


@pytest.fixture
def cases(payload):
    ask = [("Title of 1?", "red door"), ("Login of 2?", "bob")]
    return [
        Case(f"c{i}", "list", q, json.loads(json.dumps(payload)), {"type": "text", "value": a})
        for i, (q, a) in enumerate(ask)
    ]


@pytest.fixture
def fake():
    return FakeModel(
        {
            "Title of 1?": (['"title"', '"id"'], "red door"),
            "Login of 2?": (['"login"', '"id"'], "bob"),
        }
    )
