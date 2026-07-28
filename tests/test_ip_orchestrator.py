from __future__ import annotations

import unittest
from typing import Any

from social_media_agent.ip_mapping import IPMapping
from social_media_agent.ip_orchestrator import plan_ip_script_pipeline
from social_media_agent.mapping import TableMapping


class _FakeFeishuClient:
    def __init__(self, records_by_table: dict[str, list[dict[str, Any]]]) -> None:
        self.records_by_table = records_by_table

    def get_record(self, table_id: str, record_id: str) -> dict[str, Any]:
        for record in self.records_by_table.get(table_id, []):
            if record.get("record_id") == record_id:
                return record
        raise KeyError(record_id)

    def list_records(self, table_id: str) -> list[dict[str, Any]]:
        return list(self.records_by_table.get(table_id, []))


def _record(record_id: str, fields: dict[str, Any]) -> dict[str, Any]:
    return {"record_id": record_id, "fields": fields}


def _mapping() -> IPMapping:
    empty = TableMapping("empty", "empty", {}, {})
    return IPMapping(
        app_token="app",
        characters=empty,
        story_materials=empty,
        story_seeds=empty,
        scripts=TableMapping(
            table_id="scripts",
            name="scripts",
            fields={"status": "status"},
            status_values={
                "confirmed_for_comic": "确认生成漫画",
                "pending_image_generation": "待生成图片",
            },
        ),
        comic_panels=TableMapping(
            table_id="pages",
            name="pages",
            fields={
                "source_script": "source_script",
                "page_number": "page_number",
                "status": "status",
            },
            status_values={
                "pending_image_generation": "待生成图片",
                "ready_for_publish": "待发布",
            },
        ),
        xhs_publishing=TableMapping(
            table_id="xhs",
            name="xhs",
            fields={"source_script": "source_script"},
            status_values={},
        ),
    )


class IPOrchestratorTests(unittest.TestCase):
    def test_confirmed_script_plans_brief(self) -> None:
        mapping = _mapping()
        client = _FakeFeishuClient(
            {
                "scripts": [_record("script-1", {"status": "确认生成漫画"})],
                "pages": [],
                "xhs": [],
            }
        )

        plan = plan_ip_script_pipeline(client, mapping, "script-1")  # type: ignore[arg-type]

        self.assertEqual(plan.action, "brief")

    def test_existing_xhs_record_prevents_repackaging(self) -> None:
        mapping = _mapping()
        client = _FakeFeishuClient(
            {
                "scripts": [_record("script-1", {"status": "待生成图片"})],
                "pages": [
                    _record(
                        "page-1",
                        {
                            "source_script": "script-1",
                            "page_number": "1",
                            "status": "待发布",
                        },
                    ),
                    _record(
                        "page-2",
                        {
                            "source_script": "script-1",
                            "page_number": "2",
                            "status": "待发布",
                        },
                    ),
                ],
                "xhs": [_record("publish-1", {"source_script": "script-1"})],
            }
        )

        plan = plan_ip_script_pipeline(client, mapping, "script-1")  # type: ignore[arg-type]

        self.assertEqual(plan.action, "wait")
        self.assertIn("already exists", plan.reason)


if __name__ == "__main__":
    unittest.main()
