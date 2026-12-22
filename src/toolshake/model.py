"""Chat models: Ollama, any OpenAI-compatible server, and a recording cache."""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol


@dataclass
class Reply:
    text: str
    calls: list[dict[str, Any]] = field(default_factory=list)  # [{"name", "arguments"}]
    prompt_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0


class Model(Protocol):
    name: str

    def chat(self, messages: list[dict], tools: list[dict]) -> Reply: ...


def _post(url: str, body: dict, headers: dict[str, str] | None = None) -> dict:
    request = urllib.request.Request(
        url,
        json.dumps(body).encode(),
        {"Content-Type": "application/json", **(headers or {})},
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.load(response)


class OllamaModel:
    """Uses the native API because it lets us set the context size explicitly."""

    def __init__(self, name: str, url: str | None = None, context: int = 16384):
        self.name = name
        self.url = (url or os.environ.get("OLLAMA_URL") or "http://localhost:11434").rstrip("/")
        self.context = context

    def chat(self, messages: list[dict], tools: list[dict]) -> Reply:
        start = time.perf_counter()
        options = {"temperature": 0, "seed": 7, "num_ctx": self.context, "num_predict": 200}
        body = {"model": self.name, "messages": messages, "stream": False, "options": options}
        if tools:
            body["tools"] = tools
        raw = _post(f"{self.url}/api/chat", body)
        used = raw.get("prompt_eval_count", 0)
        if used >= self.context - options["num_predict"]:
            raise RuntimeError(f"prompt of {used} tokens does not fit in context {self.context}")
        message = raw["message"]
        return Reply(
            text=message.get("content", "").strip(),
            calls=[c["function"] for c in message.get("tool_calls") or []],
            prompt_tokens=used,
            output_tokens=raw.get("eval_count", 0),
            seconds=time.perf_counter() - start,
        )


class OpenAIModel:
    """Any server with /chat/completions. The key comes from OPENAI_API_KEY, if needed."""

    def __init__(self, name: str, url: str):
        self.name = name
        self.url = url.rstrip("/")

    @staticmethod
    def _convert(messages: list[dict]) -> list[dict]:
        out, last_ids, number = [], [], 0
        for message in messages:
            message = dict(message)
            if message.get("tool_calls"):
                last_ids, calls = [], []
                for call in message["tool_calls"]:
                    number += 1
                    last_ids.append(f"call_{number}")
                    function = call["function"]
                    arguments = json.dumps(function["arguments"])
                    calls.append(
                        {
                            "id": last_ids[-1],
                            "type": "function",
                            "function": {"name": function["name"], "arguments": arguments},
                        }
                    )
                message["tool_calls"] = calls
            elif message["role"] == "tool":
                message.pop("tool_name", None)
                message["tool_call_id"] = last_ids.pop(0)
            out.append(message)
        return out

    def chat(self, messages: list[dict], tools: list[dict]) -> Reply:
        start = time.perf_counter()
        body: dict[str, Any] = {
            "model": self.name,
            "messages": self._convert(messages),
            "temperature": 0,
        }
        if tools:
            body["tools"] = tools
        key = os.environ.get("OPENAI_API_KEY")
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        raw = _post(f"{self.url}/chat/completions", body, headers)
        message, usage = raw["choices"][0]["message"], raw.get("usage") or {}
        calls = [
            {
                "name": c["function"]["name"],
                "arguments": json.loads(c["function"]["arguments"] or "{}"),
            }
            for c in message.get("tool_calls") or []
        ]
        return Reply(
            text=(message.get("content") or "").strip(),
            calls=calls,
            prompt_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            seconds=time.perf_counter() - start,
        )


class CacheMiss(RuntimeError):
    pass


class CachedModel:
    """Records every reply by request hash. Without ``inner`` it only replays."""

    def __init__(self, path: str | Path, name: str, inner: Model | None = None):
        self.name, self.inner, self.path = name, inner, Path(path)
        self.hits = self.misses = 0
        self._store: dict[str, Reply] = {}
        if self.path.exists():
            for line in self.path.read_text("utf-8").splitlines():
                raw = json.loads(line)
                key = raw.pop("key")
                self._store[key] = Reply(**raw)

    def _key(self, messages: list[dict], tools: list[dict]) -> str:
        text = json.dumps([self.name, messages, tools], sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(text.encode()).hexdigest()[:24]

    def chat(self, messages: list[dict], tools: list[dict]) -> Reply:
        key = self._key(messages, tools)
        if key in self._store:
            self.hits += 1
            return self._store[key]
        if self.inner is None:
            raise CacheMiss("no recorded answer for this request; run without --replay")
        self.misses += 1
        reply = self.inner.chat(messages, tools)
        reply.seconds = round(reply.seconds, 3)
        self._store[key] = reply
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"key": key, **asdict(reply)}, ensure_ascii=False) + "\n")
        return reply
