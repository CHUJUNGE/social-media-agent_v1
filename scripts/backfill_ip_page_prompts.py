from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from social_media_agent.config import Settings
from social_media_agent.integrations.feishu import FeishuApiError
from social_media_agent.ip_mapping import IPMapping
from social_media_agent.ip_workflow import build_ip_feishu_client


def main() -> int:
    settings = Settings.load()
    settings.require_feishu()
    mapping = IPMapping.load("config/feishu_mapping_ip.json")
    client = build_ip_feishu_client(settings, mapping)
    fields = mapping.comic_panels.fields

    page_prompt_field = fields["page_prompt"]
    page_negative_prompt_field = fields["page_negative_prompt"]
    records = client.list_records(mapping.comic_panels.table_id)

    updated = 0
    skipped = 0
    for record in records:
        record_id = str(record.get("record_id") or record.get("id") or "")
        if not record_id:
            skipped += 1
            continue
        record_fields = record.get("fields", {})
        page_prompt = _page_prompt(fields, record_fields)
        page_negative_prompt = _page_negative_prompt(fields, record_fields)
        update: dict[str, Any] = {}
        if page_prompt and not _field_text(record_fields.get(page_prompt_field)):
            update[page_prompt_field] = page_prompt
        if page_negative_prompt and not _field_text(record_fields.get(page_negative_prompt_field)):
            update[page_negative_prompt_field] = page_negative_prompt
        if not update:
            skipped += 1
            continue
        client.update_record(mapping.comic_panels.table_id, record_id, update)
        updated += 1

    print(f"Backfilled page prompts: updated={updated}, skipped={skipped}")
    return 0


def _page_prompt(field_names: dict[str, str], fields: dict[str, Any]) -> str:
    parts = [
        _label("Page purpose", fields.get(field_names["page_purpose"])),
        _label(
            "Page text intent, reserve space but do not render as text",
            fields.get(field_names["page_text"]),
        ),
        _label("Top panel", fields.get(field_names["panel_1_prompt"])),
        _label("Bottom panel", fields.get(field_names["panel_2_prompt"])),
        _label(
            "Dialogue or caption to reserve space for, but do not render as text",
            fields.get(field_names["dialogue_or_caption"]),
        ),
        _label("Layout notes", fields.get(field_names["layout_notes"])),
    ]
    return "\n".join(part for part in parts if part)


def _page_negative_prompt(field_names: dict[str, str], fields: dict[str, Any]) -> str:
    prompts = [
        _field_text(fields.get(field_names["panel_1_negative_prompt"])),
        _field_text(fields.get(field_names["panel_2_negative_prompt"])),
    ]
    seen: set[str] = set()
    cleaned: list[str] = []
    for prompt in prompts:
        if not prompt or prompt in seen:
            continue
        seen.add(prompt)
        cleaned.append(prompt)
    return "\n".join(cleaned)


def _label(label: str, value: Any) -> str:
    text = _field_text(value)
    return f"{label}: {text}" if text else ""


def _field_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "、".join(_field_text(item) for item in value if _field_text(item))
    if isinstance(value, dict):
        for key in ("text", "name", "value"):
            if key in value:
                return _field_text(value[key])
    return str(value).strip()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, FeishuApiError) as exc:
        print(f"Error: {exc}")
        raise SystemExit(1)
