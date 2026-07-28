from __future__ import annotations

import unittest
from typing import Any
from unittest.mock import patch

from social_media_agent import cli
from social_media_agent.ip_mapping import IPMapping
from social_media_agent.mapping import FeishuMapping, TableMapping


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


def _ip_mapping() -> IPMapping:
    empty = TableMapping("empty", "empty", {"status": "status"}, {})
    return IPMapping(
        app_token="app",
        characters=empty,
        story_materials=TableMapping(
            "materials",
            "materials",
            {"status": "status"},
            {"pending_seed": "pending"},
        ),
        story_seeds=TableMapping(
            "seeds",
            "seeds",
            {"status": "status"},
            {"confirmed_for_script": "confirmed"},
        ),
        scripts=TableMapping(
            "scripts",
            "scripts",
            {"status": "status"},
            {
                "confirmed_for_comic": "confirmed_for_comic",
                "pending_image_generation": "pending_image_generation",
            },
        ),
        comic_panels=TableMapping(
            "pages",
            "pages",
            {
                "source_script": "source_script",
                "page_number": "page_number",
                "status": "status",
            },
            {
                "pending_image_generation": "pending_image_generation",
                "ready_for_publish": "ready",
            },
        ),
        xhs_publishing=TableMapping(
            "xhs",
            "xhs",
            {"source_script": "source_script"},
            {},
        ),
    )


def _official_mapping() -> FeishuMapping:
    return FeishuMapping(
        materials=TableMapping(
            "materials",
            "materials",
            {
                "parse_status": "parse_status",
                "adoption_status": "adoption_status",
                "topic_generation_status": "topic_generation_status",
            },
            {
                "pending": "pending",
                "failed": "failed",
                "processing": "processing",
                "parsed": "parsed",
                "topic_pending": "topic_pending",
                "topic_failed": "topic_failed",
            },
        ),
        topics=TableMapping(
            "topics",
            "topics",
            {"status": "status"},
            {
                "confirmed": "confirmed",
                "failed": "failed",
                "pending_canva": "pending_canva",
            },
        ),
        templates=TableMapping("templates", "templates", {}, {}),
        canva_exports={},
    )


class CliBatchTests(unittest.TestCase):
    def test_ip_batch_does_not_plan_package_when_publish_record_exists(self) -> None:
        mapping = _ip_mapping()
        client = _FakeFeishuClient(
            {
                "materials": [],
                "seeds": [],
                "scripts": [_record("script-1", {"status": "pending_image_generation"})],
                "pages": [
                    _record(
                        "page-1",
                        {
                            "source_script": "script-1",
                            "page_number": "1",
                            "status": "ready",
                        },
                    )
                ],
                "xhs": [_record("publish-1", {"source_script": "script-1"})],
            }
        )

        with (
            patch.object(cli.IPMapping, "load", return_value=mapping),
            patch.object(cli, "build_ip_feishu_client", return_value=client),
        ):
            plans = cli._collect_ip_batch_plans(  # type: ignore[attr-defined]
                settings=object(),  # type: ignore[arg-type]
                mapping_path="unused.json",
                limit=5,
            )

        self.assertEqual(plans, [])

    def test_official_batch_plans_confirmed_topic(self) -> None:
        mapping = _official_mapping()
        client = _FakeFeishuClient(
            {
                "materials": [],
                "topics": [_record("topic-1", {"status": "confirmed"})],
            }
        )

        with (
            patch.object(cli.FeishuMapping, "load", return_value=mapping),
            patch.object(cli, "build_feishu_client", return_value=client),
        ):
            plans = cli._collect_official_batch_plans(  # type: ignore[attr-defined]
                settings=object(),  # type: ignore[arg-type]
                mapping_path="unused.json",
                limit=5,
            )

        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0]["scope"], "official")
        self.assertEqual(plans[0]["target_kind"], "topic")
        self.assertEqual(plans[0]["record_id"], "topic-1")
        self.assertEqual(plans[0]["action"], "write-topic")

    def test_official_batch_skips_pending_canva_topic(self) -> None:
        mapping = _official_mapping()
        client = _FakeFeishuClient(
            {
                "materials": [],
                "topics": [_record("topic-1", {"status": "pending_canva"})],
            }
        )

        with (
            patch.object(cli.FeishuMapping, "load", return_value=mapping),
            patch.object(cli, "build_feishu_client", return_value=client),
        ):
            plans = cli._collect_official_batch_plans(  # type: ignore[attr-defined]
                settings=object(),  # type: ignore[arg-type]
                mapping_path="unused.json",
                limit=5,
            )

        self.assertEqual(plans, [])


if __name__ == "__main__":
    unittest.main()
