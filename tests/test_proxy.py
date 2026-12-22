"""End to end: official MCP client -> toolshake proxy -> real MCP server, over stdio."""

import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from toolshake.lock import Lock, ToolRule
from toolshake.paths import leaf_paths
from toolshake.proxy import Rewriter
from toolshake.shaker import EXPAND_TOOL, Shaker

ROOT = Path(__file__).parent.parent
PAYLOAD = json.loads((ROOT / "benchmarks/payloads/list_issues-2.json").read_text("utf-8"))


def make_lock(path):
    seen = leaf_paths([PAYLOAD])
    keep = {"/items/*/number", "/items/*/title"}
    Lock({"list_issues": ToolRule([p for p in seen if p not in keep], seen)}).save(path)


def test_real_client_through_proxy(tmp_path):
    make_lock(tmp_path / "lock.json")
    command = ["-m", "toolshake.cli", "proxy", "--lock", str(tmp_path / "lock.json"), "--"]
    params = StdioServerParameters(
        command=sys.executable,
        args=[*command, sys.executable, str(ROOT / "examples/demo_server.py")],
    )

    async def talk():
        async with Client(params) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            assert names == {"list_issues", "ping", "fail", EXPAND_TOOL}

            result = await client.call_tool("list_issues", {"repo": "acme/shop"})
            small = json.loads(result.content[0].text)
            assert small == {
                "items": [{"number": i["number"], "title": i["title"]} for i in PAYLOAD["items"]]
            }
            assert result.structured_content is None
            note = result.content[1].text
            assert "/items/*/assignee" in note and "/items/*/assignee/login" not in note

            ref = note.split('ref "')[1].split('"')[0]
            arguments = {"ref": ref, "fields": ["/items/*/assignee/login"]}
            more = json.loads((await client.call_tool(EXPAND_TOOL, arguments)).content[0].text)
            assert more["items"][0]["assignee"] == {
                "login": PAYLOAD["items"][0]["assignee"]["login"]
            }

            bad = await client.call_tool(EXPAND_TOOL, {"ref": "r99", "fields": ["/x"]})
            assert bad.is_error
            assert (await client.call_tool("ping", {})).content[0].text == "pong"
            assert (await client.call_tool("fail", {})).is_error

    asyncio.run(asyncio.wait_for(talk(), 30))


def test_unrelated_messages_pass_unchanged():
    rewriter = Rewriter(Shaker(Lock({})))
    for message in ({"method": "notifications/x"}, [1], {"id": 1, "result": {"a": 1}}):
        assert rewriter.from_client(message) is None
        assert rewriter.from_server(json.loads(json.dumps(message))) == message
