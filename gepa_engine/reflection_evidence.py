"""Bounded views of training evidence for the reflection model only."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from .datasets import SECRET_SUFFIXES, canonical_json, sha256_of

# These are never training targets, even when embedded in an adapter's evaluator field.
_PRIVATE_SUFFIXES = (*SECRET_SUFFIXES, "token", "privatekey", "cookie", "headers", "pwd", "reasoning", "reasoningcontent",
                     "chainofthought", "thinking", "trace", "traces", "stdout", "stderr", "transcript", "rawresponse",
                     "filecontent", "filecontents", "resourcecontent")
_PRIVATE_FIELDS = {"auth", "files", "auxiliaryfiles", "resources", "attachments", "messages", "raw", "steps", "turns"}
_REASONING = re.compile(r"<(think|thinking|reasoning)>.*?(?:</\1>|\Z)", re.I | re.S)
_CREDENTIAL = re.compile(
    r"""(?ix)\b(?:bearer\s+[^\s,;]+|(?:api[_-]?key|auth(?:orization)?|password|secret|token|credentials?)["']?\s*[:=]\s*"""
    r"""(?:(?:bearer|basic)\s+)?(?:"[^"]*"|'[^']*'|[^\s,;]+))"""
)


def _private(name: str, value: Any, case_data: bool) -> bool:
    compact = re.sub("[^a-z0-9]", "", name.lower())
    if case_data:
        # An approved expectedStdout is a reference, unlike raw stdout in a tool trace.
        if compact.endswith(("stdout", "stderr")) and compact not in ("stdout", "stderr"):
            return False
        if compact.endswith("pertoken") and isinstance(value, (int, float)):
            return False
    return compact in _PRIVATE_FIELDS or compact.endswith(_PRIVATE_SUFFIXES)


def public(value: Any, *, case_data: bool = False) -> Any:
    """Strip private fields before taking excerpts, including from structured references."""
    if isinstance(value, Mapping):
        safe = {}
        for key, child in value.items():
            if not _private(key, child, case_data):
                safe[key] = public(child, case_data=case_data)
            elif case_data:
                safe[key] = "[omitido: dato privado]"
        return safe
    if isinstance(value, list):
        return [public(v, case_data=case_data) for v in value]
    if isinstance(value, str):
        return _CREDENTIAL.sub("[omitido]", _REASONING.sub("[omitido]", value))
    return value


def excerpt(value: Any, limit: int = 2000) -> Any:
    return bounded(public(value), limit)


def bounded(safe: Any, limit: int = 2000) -> Any:
    """Keep small JSON values intact. Retain start, middle and end plus a digest of the safe value."""
    text = safe if isinstance(safe, str) else canonical_json(safe)
    if len(text) <= limit:
        return safe
    marker = "…[sha256=" + sha256_of(safe) + "]…"
    width = (limit - len(marker) - 1) // 3
    start = (len(text) - width) // 2
    return text[:width] + "…" + text[start:start + width] + marker + text[-width:]


def _step(entry: Any) -> dict[str, Any] | None:
    """Project engine-owned event types, never free text, arguments, file paths or replies."""
    if not isinstance(entry, Mapping):
        return None
    if "action" in entry:
        action = entry["action"]
        if action in ("read_file", "write_file", "list_files", "final", None):
            return {"action": action, "ok": entry.get("ok") is True}
        return None
    phase, kind = entry.get("phase"), entry.get("kind")
    if phase not in ("execute", "evaluate"):
        return None
    if kind == "omitted" and type(entry.get("entries")) is int:
        return {"omitted": entry["entries"]}
    if kind == "command":
        fields = ("exitCode", "timedOut", "seconds")
    elif kind == "model":
        fields = ("truncated", "latencyMs")
    else:
        return None
    step = {"phase": phase, "kind": kind}
    if kind == "model" and entry.get("role") in ("executor", "judge"):
        step["role"] = entry["role"]
    for key in fields:
        if key in entry and isinstance(entry[key], (int, float, type(None))):
            step[key] = entry[key]
    return step


def execution(result: Mapping[str, Any]) -> dict[str, Any]:
    """Retain the first and last actions, including the final failure, with explicit omissions."""
    events = result.get("session", {}).get("turns", result.get("steps", []))
    steps = [step for entry in events if (step := _step(entry)) is not None]
    if len(steps) > 12:
        steps = [*steps[:6], {"omitted": len(steps) - 12}, *steps[-6:]]
    latency = result.get("latencyMs")
    error = result.get("error")
    return {"steps": steps, "latencyMs": latency if isinstance(latency, (int, float)) else None,
            "error": excerpt(error, 512) if isinstance(error, str) else None}
