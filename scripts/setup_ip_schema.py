from __future__ import annotations

import json

from social_media_agent.config import Settings
from social_media_agent.integrations.feishu import (
    FeishuApiError,
    FeishuAuthClient,
    FeishuBaseClient,
)


APP_TOKEN = "N5EhbEk2FaOfYis5L3kcAhbmn3g"

TABLES = {
    "脚本表": [
        "脚本ID",
        "脚本标题",
        "关联种子",
        "关联素材",
        "一句话故事",
        "故事梗概",
        "角色JSON",
        "分幕结构JSON",
        "完整脚本",
        "对白JSON",
        "建议页数",
        "人工修改意见",
        "状态",
        "分镜JSON",
        "错误信息",
    ],
    "漫画分镜表": [
        "页面ID",
        "关联脚本",
        "页码",
        "页面作用",
        "页面文字",
        "画面1说明",
        "画面1提示词",
        "画面1反向提示词",
        "画面1图片",
        "画面1本地路径",
        "画面2说明",
        "画面2提示词",
        "画面2反向提示词",
        "画面2图片",
        "画面2本地路径",
        "对白/旁白",
        "排版说明",
        "角色一致性",
        "图片生成模型",
        "图片生成结果JSON",
        "状态",
        "错误信息",
    ],
    "小红书发布表": [
        "发布ID",
        "关联脚本",
        "关联页面",
        "标题选项",
        "推荐标题",
        "封面文案",
        "正文",
        "话题标签",
        "发布注意事项",
        "风险提示",
        "状态",
    ],
}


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

    existing = {table.get("name"): table for table in client.list_tables()}
    result = {}
    for table_name, field_names in TABLES.items():
        if table_name in existing:
            table_id = existing[table_name]["table_id"]
            created = False
        else:
            table = client.create_table(
                table_name,
                fields=[{"field_name": field_names[0], "type": 1}],
                default_view_name="表格",
            )
            table_id = table["table_id"]
            created = True

        current_fields = {field.get("field_name") for field in client.list_fields(table_id)}
        added_fields = []
        for field_name in field_names[1:]:
            if field_name in current_fields:
                continue
            try:
                client.create_field(table_id, field_name, field_type=1)
            except FeishuApiError as exc:
                if "FieldNameDuplicated" not in str(exc):
                    raise
            else:
                added_fields.append(field_name)

        result[table_name] = {
            "table_id": table_id,
            "created": created,
            "fields_added": added_fields,
        }

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
