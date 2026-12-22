"""A stdio MCP proxy. It forwards every message and edits only tool lists and results.

Working on JSON-RPC lines instead of an SDK keeps the proxy transparent: requests,
notifications and protocol features it does not know pass through unchanged.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from typing import Any, TextIO

from .shaker import EXPAND_DESCRIPTION, EXPAND_SCHEMA, EXPAND_TOOL, Shaker, compact


class Rewriter:
    """Pure message logic, so it can be tested without processes."""

    def __init__(self, shaker: Shaker):
        self.shaker = shaker
        self._pending: dict[str, tuple[str, str]] = {}  # request id -> (method, tool)
        self._mutex = threading.Lock()

    def from_client(self, message: Any) -> Any | None:
        """Return an answer if the proxy handles the request itself, else None."""
        if not isinstance(message, dict) or "id" not in message:
            return None
        method = message.get("method")
        params = message.get("params") or {}
        if method == "tools/call" and params.get("name") == EXPAND_TOOL:
            return self._expand(message["id"], params.get("arguments") or {})
        if method in ("tools/call", "tools/list"):
            with self._mutex:
                key = json.dumps(message["id"])
                self._pending[key] = (method, str(params.get("name", "")))
        return None

    def from_server(self, message: Any) -> Any:
        if not isinstance(message, dict) or "id" not in message or "method" in message:
            return message
        with self._mutex:
            method, tool = self._pending.pop(json.dumps(message["id"]), ("", ""))
        result = message.get("result")
        if not isinstance(result, dict):
            return message
        if method == "tools/list":
            self._edit_list(result)
        elif method == "tools/call" and not result.get("isError"):
            self._edit_result(tool, result)
        return message

    def _edit_list(self, result: dict) -> None:
        for tool in result.get("tools", []):
            if tool.get("name") in self.shaker.lock.tools:
                # The shaken result may lack fields that the output schema requires.
                tool.pop("outputSchema", None)
        if not result.get("nextCursor"):
            result.setdefault("tools", []).append(
                {
                    "name": EXPAND_TOOL,
                    "description": EXPAND_DESCRIPTION,
                    "inputSchema": EXPAND_SCHEMA,
                    "annotations": {"readOnlyHint": True, "openWorldHint": False},
                }
            )

    def _edit_result(self, tool: str, result: dict) -> None:
        notes = []
        for block in result.get("content") or []:
            if block.get("type") != "text":
                continue
            try:
                value = json.loads(block["text"])
            except (KeyError, ValueError):
                continue  # not JSON: leave it alone
            shaken = self.shaker.shake(tool, value)
            if shaken.omitted:
                block["text"] = compact(shaken.value)
                notes.append({"type": "text", "text": shaken.note})
        if notes:
            result["content"] += notes
            # Otherwise the client could still show the model the full copy.
            result.pop("structuredContent", None)

    def _expand(self, request_id: Any, arguments: dict) -> dict:
        try:
            fields = arguments.get("fields") or []
            fields = [fields] if isinstance(fields, str) else [str(f) for f in fields]
            text, failed = compact(self.shaker.expand(str(arguments.get("ref")), fields)), False
        except KeyError as error:
            text, failed = str(error.args[0]), True
        result = {
            "resultType": "complete",  # required by newer protocol versions, ignored by older
            "content": [{"type": "text", "text": text}],
            "isError": failed,
        }
        return {"jsonrpc": "2.0", "id": request_id, "result": result}


def run_proxy(shaker: Shaker, command: list[str]) -> int:
    rewriter = Rewriter(shaker)
    child = subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8"
    )
    assert child.stdin and child.stdout
    write_lock = threading.Lock()

    def send(stream: TextIO, line: str) -> None:
        stream.write(line if line.endswith("\n") else line + "\n")
        stream.flush()

    def client_to_server() -> None:
        try:
            for line in sys.stdin:
                try:
                    answer = rewriter.from_client(json.loads(line))
                except ValueError:
                    answer = None
                if answer is None:
                    send(child.stdin, line)
                else:
                    with write_lock:
                        send(sys.stdout, compact(answer))
        except BrokenPipeError:
            pass
        finally:
            try:
                child.stdin.close()
            except BrokenPipeError:
                pass

    threading.Thread(target=client_to_server, daemon=True).start()
    for line in child.stdout:
        try:
            line = compact(rewriter.from_server(json.loads(line)))
        except ValueError:
            pass
        with write_lock:
            send(sys.stdout, line)
    return child.wait()
