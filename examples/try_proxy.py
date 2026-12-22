"""Call the demo server directly and through the proxy, and show the difference."""

import asyncio
import re
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

ROOT = Path(__file__).parent.parent
SERVER = [sys.executable, str(ROOT / "examples/demo_server.py")]
LOCK = str(ROOT / "benchmarks/toolshake.lock.json")
PROXY = [sys.executable, "-m", "toolshake.cli", "proxy", "--lock", LOCK, "--", *SERVER]


async def call(command, tool, arguments):
    async with Client(StdioServerParameters(command=command[0], args=command[1:])) as client:
        first = await client.call_tool(tool, arguments)
        texts = [block.text for block in first.content]
        if len(texts) > 1:  # the proxy added an omission note
            ref = re.search(r"result (r\d+)", texts[1])[1]
            more = {"ref": ref, "fields": ["/items/*/assignee/login"]}
            expanded = await client.call_tool("toolshake_expand", more)
            texts.append(expanded.content[0].text)
        return texts


async def main():
    direct = await call(SERVER, "list_issues", {"repo": "acme/shop"})
    shaken = await call(PROXY, "list_issues", {"repo": "acme/shop"})
    print(f"direct:   {len(direct[0])} characters\n  {direct[0][:150]}...\n")
    print(f"proxied:  {len(shaken[0])} characters\n  {shaken[0]}\n")
    print(f"note:     {len(shaken[1])} characters\n  {shaken[1]}\n")
    print(f"expanded: the agent asked for the assignee\n  {shaken[2]}")


asyncio.run(main())
