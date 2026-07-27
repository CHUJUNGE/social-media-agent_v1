from __future__ import annotations

import json

from social_media_agent.config import Settings
from social_media_agent.integrations.feishu import (
    FeishuApiError,
    FeishuAuthClient,
    FeishuBaseClient,
)


APP_TOKEN = "N5EhbEk2FaOfYis5L3kcAhbmn3g"
CHARACTER_TABLE_ID = "tbl1hr2ayBPW9HVY"
ATTACHMENT_FIELD_TYPE = 17
TEXT_FIELD_TYPE = 1

CHARACTER_ATTACHMENT_FIELDS = [
    "正面半身参考图",
    "全身参考图",
    "表情参考图",
    "动作参考图",
]

VISUAL_REFERENCE_TABLE = "画风参考表"
VISUAL_REFERENCE_FIELDS = [
    ("参考ID", TEXT_FIELD_TYPE),
    ("参考名称", TEXT_FIELD_TYPE),
    ("参考类型", TEXT_FIELD_TYPE),
    ("参考图", ATTACHMENT_FIELD_TYPE),
    ("说明", TEXT_FIELD_TYPE),
    ("是否启用", TEXT_FIELD_TYPE),
]


def main() -> int:
    settings = Settings.load()
    settings.require_feishu()
    token = FeishuAuthClient(
        settings.feishu_app_id,
        settings.feishu_app_secret,
        settings.feishu_api_base_url,
    ).get_tenant_access_token()
    client = FeishuBaseClient(
        app_token=APP_TOKEN,
        tenant_access_token=token,
        api_base_url=settings.feishu_api_base_url,
    )

    result = {
        "character_reference_fields": _ensure_fields(
            client,
            CHARACTER_TABLE_ID,
            [(name, ATTACHMENT_FIELD_TYPE) for name in CHARACTER_ATTACHMENT_FIELDS],
        )
    }

    existing_tables = {table.get("name"): table for table in client.list_tables()}
    if VISUAL_REFERENCE_TABLE in existing_tables:
        visual_table_id = existing_tables[VISUAL_REFERENCE_TABLE]["table_id"]
        visual_created = False
    else:
        visual_table = client.create_table(
            VISUAL_REFERENCE_TABLE,
            fields=[
                {
                    "field_name": VISUAL_REFERENCE_FIELDS[0][0],
                    "type": VISUAL_REFERENCE_FIELDS[0][1],
                }
            ],
            default_view_name="表格",
        )
        visual_table_id = visual_table["table_id"]
        visual_created = True

    result["visual_reference_table"] = {
        "table_id": visual_table_id,
        "created": visual_created,
        "fields_added": _ensure_fields(
            client,
            visual_table_id,
            VISUAL_REFERENCE_FIELDS[1:],
        ),
    }

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _ensure_fields(
    client: FeishuBaseClient, table_id: str, fields: list[tuple[str, int]]
) -> list[str]:
    current_fields = {field.get("field_name") for field in client.list_fields(table_id)}
    added = []
    for field_name, field_type in fields:
        if field_name in current_fields:
            continue
        try:
            client.create_field(table_id, field_name, field_type=field_type)
        except FeishuApiError as exc:
            if "FieldNameDuplicated" not in str(exc):
                raise
        else:
            added.append(field_name)
    return added


if __name__ == "__main__":
    raise SystemExit(main())
