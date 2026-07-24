from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


LAST30DAYS_SCRIPT = Path(".tmp/last30days-skill-cn/scripts/last30days.py")


@dataclass(frozen=True)
class Last30DaysResult:
    report: dict[str, Any]
    items: list[dict[str, Any]]


def run_last30days(
    query: str,
    script_path: Path = LAST30DAYS_SCRIPT,
    quick: bool = True,
    search: str | None = None,
    timeout_seconds: int = 120,
) -> Last30DaysResult:
    if not script_path.exists():
        raise ValueError(
            f"last30days script not found: {script_path}. "
            "Clone Jesseovo/last30days-skill-cn into .tmp/last30days-skill-cn first."
        )
    command = [
        "python",
        str(script_path),
        query,
        "--emit",
        "json",
    ]
    if quick:
        command.append("--quick")
    if search:
        command.extend(["--search", search])

    env = os.environ.copy()
    env.setdefault("LAST30DAYS_DISABLE_BROWSER", "1")
    completed = subprocess.run(
        command,
        cwd=Path.cwd(),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
        check=False,
    )
    output = (completed.stdout or "") + "\n" + (completed.stderr or "")
    report = _extract_first_json_object(output)
    if completed.returncode != 0 and not report:
        raise ValueError(f"last30days failed: {output[-1000:]}")
    return Last30DaysResult(report=report, items=_flatten_items(report))


def _extract_first_json_object(text: str) -> dict[str, Any]:
    start = text.find("{")
    if start == -1:
        return {}
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start : index + 1])
    return {}


def _flatten_items(report: dict[str, Any]) -> list[dict[str, Any]]:
    items = []
    for source in (
        "weibo",
        "xiaohongshu",
        "bilibili",
        "zhihu",
        "douyin",
        "wechat",
        "baidu",
        "toutiao",
    ):
        for item in report.get(source) or []:
            if isinstance(item, dict):
                normalized = dict(item)
                normalized["source_platform"] = source
                items.append(normalized)
    return items


def compact_evidence(items: list[dict[str, Any]], limit: int = 12) -> list[dict[str, Any]]:
    compact = []
    for item in items[:limit]:
        compact.append(
            {
                "source_platform": item.get("source_platform"),
                "title": item.get("title") or item.get("text") or item.get("id"),
                "text": item.get("desc")
                or item.get("excerpt")
                or item.get("snippet")
                or item.get("abstract")
                or item.get("text")
                or item.get("description")
                or "",
                "url": item.get("url") or "",
                "date": item.get("date") or "",
                "score": item.get("score"),
                "engagement": item.get("engagement"),
                "why_relevant": item.get("why_relevant") or "",
            }
        )
    return compact
