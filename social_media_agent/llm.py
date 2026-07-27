from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from social_media_agent.site_packages import ensure_user_site

ensure_user_site()

from openai import OpenAI

from social_media_agent.config import Settings


@dataclass(frozen=True)
class ModelClient:
    client: OpenAI
    model: str

    @classmethod
    def from_settings(cls, settings: Settings) -> "ModelClient":
        settings.require_model()
        return cls(
            client=OpenAI(
                api_key=settings.model_api_key,
                base_url=settings.model_base_url,
                timeout=settings.model_timeout_seconds,
                max_retries=2,
            ),
            model=settings.model_name,
        )

    def complete_text(self, system: str, user: str, max_tokens: int = 200) -> str:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
            max_tokens=max_tokens,
        )
        content = response.choices[0].message.content
        return content or ""

    def complete_json(
        self, system: str, user: str, max_tokens: int = 4000
    ) -> dict[str, Any]:
        text = self.complete_text(system=system, user=user, max_tokens=max_tokens)
        return _parse_json_object(text)


def test_model_connection(settings: Settings) -> str:
    model_client = ModelClient.from_settings(settings)
    return model_client.complete_text(
        system="你是一个只做连通性测试的助手。",
        user="请只回复：模型连接正常",
        max_tokens=30,
    )


def _parse_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()

    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start == -1 or end == -1 or end <= start:
            _write_json_parse_failure(text)
            raise ValueError(f"Model did not return a JSON object: {text[:500]}")
        try:
            parsed = json.loads(stripped[start : end + 1])
        except json.JSONDecodeError:
            failure_path = _write_json_parse_failure(text)
            raise ValueError(
                f"Model returned invalid JSON. Raw response saved to {failure_path}"
            )
    if not isinstance(parsed, dict):
        raise ValueError("Model JSON response must be an object.")
    return parsed


def _write_json_parse_failure(text: str) -> Path:
    errors_dir = Path("runs") / "model_errors"
    errors_dir.mkdir(parents=True, exist_ok=True)
    path = errors_dir / f"json_parse_failure_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    path.write_text(text, encoding="utf-8")
    return path
