from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from social_media_agent.mapping import TableMapping


@dataclass(frozen=True)
class IPMapping:
    app_token: str
    characters: TableMapping
    story_materials: TableMapping
    story_seeds: TableMapping
    scripts: TableMapping
    comic_panels: TableMapping
    xhs_publishing: TableMapping

    @classmethod
    def load(cls, path: str | Path = "config/feishu_mapping_ip.json") -> "IPMapping":
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        base = raw.get("base", {})
        app_token = os.getenv(str(base.get("app_token_env") or "")) or str(
            base.get("app_token") or ""
        )
        if not app_token:
            raise ValueError(
                "IP mapping missing app token. Set base.app_token or the configured env var."
            )
        tables = raw["tables"]
        return cls(
            app_token=app_token,
            characters=_table(tables["characters"]),
            story_materials=_table(tables["story_materials"]),
            story_seeds=_table(tables["story_seeds"]),
            scripts=_table(tables["scripts"]),
            comic_panels=_table(tables["comic_panels"]),
            xhs_publishing=_table(tables["xhs_publishing"]),
        )


def _table(raw: dict[str, Any]) -> TableMapping:
    return TableMapping(
        table_id=raw["table_id"],
        name=raw["name"],
        fields=raw["fields"],
        status_values=raw.get("status_values", {}),
    )

