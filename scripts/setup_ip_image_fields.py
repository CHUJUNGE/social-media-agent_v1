from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from social_media_agent.config import Settings
from social_media_agent.integrations.feishu import FeishuApiError
from social_media_agent.ip_mapping import IPMapping
from social_media_agent.ip_workflow import build_ip_feishu_client


ATTACHMENT_FIELD_TYPE = 17
TARGETS = {
    "page_image": "页面图片附件",
    "panel_1_image": "画面1图片附件",
    "panel_2_image": "画面2图片附件",
}
TEXT_TARGETS = {
    "page_image_local_path": "页面图片本地路径",
    "page_prompt": "页面生成提示词",
    "page_negative_prompt": "页面反向提示词",
}


def main() -> int:
    mapping_path = Path("config/feishu_mapping_ip.json")
    settings = Settings.load()
    settings.require_feishu()
    mapping = IPMapping.load(mapping_path)
    client = build_ip_feishu_client(settings, mapping)

    raw = json.loads(mapping_path.read_text(encoding="utf-8-sig"))
    fields = client.list_fields(mapping.comic_panels.table_id)
    by_name = {str(field.get("field_name")): field for field in fields}

    changes: list[str] = []
    for logical_name, field_name in TEXT_TARGETS.items():
        if field_name not in by_name:
            try:
                client.create_field(mapping.comic_panels.table_id, field_name, field_type=1)
                changes.append(f"CREATED text field: {field_name}")
            except FeishuApiError as exc:
                if "FieldNameDuplicated" not in str(exc):
                    raise
                changes.append(f"SKIP duplicated during create: {field_name}")
        else:
            changes.append(f"OK existing text: {field_name}")
        raw["tables"]["comic_panels"]["fields"][logical_name] = field_name

    for logical_name, attachment_name in TARGETS.items():
        current_name = mapping.comic_panels.fields[logical_name]
        current = by_name.get(current_name, {})
        if current.get("type") == ATTACHMENT_FIELD_TYPE:
            changes.append(f"OK existing attachment: {current_name}")
            continue

        if attachment_name not in by_name:
            try:
                client.create_field(
                    mapping.comic_panels.table_id,
                    attachment_name,
                    field_type=ATTACHMENT_FIELD_TYPE,
                )
                changes.append(f"CREATED attachment field: {attachment_name}")
            except FeishuApiError as exc:
                if "FieldNameDuplicated" not in str(exc):
                    raise
                changes.append(f"SKIP duplicated during create: {attachment_name}")
        else:
            field = by_name[attachment_name]
            if field.get("type") != ATTACHMENT_FIELD_TYPE:
                raise ValueError(
                    f"Field exists but is not Attachment type: {attachment_name}"
                )
            changes.append(f"OK existing attachment: {attachment_name}")

        raw["tables"]["comic_panels"]["fields"][logical_name] = attachment_name

    mapping_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n".join(changes))
    print(f"Updated mapping: {mapping_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
