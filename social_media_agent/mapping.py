from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TableMapping:
    table_id: str
    name: str
    fields: dict[str, str]
    status_values: dict[str, str]


@dataclass(frozen=True)
class FeishuMapping:
    materials: TableMapping
    topics: TableMapping
    templates: TableMapping
    canva_exports: dict[str, TableMapping]
    task_logs: TableMapping | None = None

    @classmethod
    def load(cls, path: str | Path = "config/feishu_mapping.example.json") -> "FeishuMapping":
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        tables = raw["tables"]
        return cls(
            materials=_table(tables["materials"]),
            topics=_table(tables["topics"]),
            templates=_table(tables["templates"]),
            task_logs=_table(tables["task_logs"]) if "task_logs" in tables else None,
            canva_exports={
                _template_id_from_key(key): _table(value)
                for key, value in tables.items()
                if key.startswith("canva_export_")
            },
        )

    def canva_export_for_template(self, template_id: str) -> TableMapping:
        normalized = template_id.strip() or "001"
        if normalized in self.canva_exports:
            return self.canva_exports[normalized]
        raise KeyError(
            f"No Canva export table mapping for template {normalized}. "
            f"Add canva_export_{normalized} to config mapping."
        )

    @property
    def material_discovery_fields(self) -> dict[str, str]:
        keys = {
            "source_platform",
            "source_url",
            "scout_keyword",
            "heat_metric",
            "collected_at",
            "adoption_status",
            "recommendation_reason",
            "suitable_column",
            "risk_notes",
            "quality_score",
            "topic_generation_status",
            "topic_generated_at",
        }
        return {key: value for key, value in self.materials.fields.items() if key in keys}


def _table(raw: dict[str, Any]) -> TableMapping:
    return TableMapping(
        table_id=raw["table_id"],
        name=raw["name"],
        fields=raw["fields"],
        status_values=raw.get("status_values", {}),
    )


def _template_id_from_key(key: str) -> str:
    return key.removeprefix("canva_export_")
