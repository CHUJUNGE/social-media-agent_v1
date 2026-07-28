from __future__ import annotations

import unittest
from typing import Any

from social_media_agent.mapping import FeishuMapping, TableMapping
from social_media_agent.official_orchestrator import (
    plan_official_material_next,
    plan_official_topic_next,
)


class _FakeFeishuClient:
    def __init__(self, records_by_table: dict[str, list[dict[str, Any]]]) -> None:
        self.records_by_table = records_by_table

    def get_record(self, table_id: str, record_id: str) -> dict[str, Any]:
        for record in self.records_by_table.get(table_id, []):
            if record.get("record_id") == record_id:
                return record
        raise KeyError(record_id)


def _record(record_id: str, fields: dict[str, Any]) -> dict[str, Any]:
    return {"record_id": record_id, "fields": fields}


def _mapping() -> FeishuMapping:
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
                "topic_generated": "topic_generated",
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


class OfficialOrchestratorTests(unittest.TestCase):
    def test_pending_material_plans_parse(self) -> None:
        mapping = _mapping()
        client = _FakeFeishuClient(
            {"materials": [_record("material-1", {"parse_status": "pending"})]}
        )

        plan = plan_official_material_next(
            client,  # type: ignore[arg-type]
            mapping,
            "material-1",
        )

        self.assertEqual(plan.action, "parse-material")

    def test_parsed_adopted_material_plans_candidates(self) -> None:
        mapping = _mapping()
        client = _FakeFeishuClient(
            {
                "materials": [
                    _record(
                        "material-1",
                        {
                            "parse_status": "parsed",
                            "adoption_status": "",
                            "topic_generation_status": "topic_pending",
                        },
                    )
                ]
            }
        )

        plan = plan_official_material_next(
            client,  # type: ignore[arg-type]
            mapping,
            "material-1",
        )

        self.assertEqual(plan.action, "create-candidates")

    def test_topic_after_canva_write_waits(self) -> None:
        mapping = _mapping()
        client = _FakeFeishuClient(
            {"topics": [_record("topic-1", {"status": "pending_canva"})]}
        )

        plan = plan_official_topic_next(
            client,  # type: ignore[arg-type]
            mapping,
            "topic-1",
        )

        self.assertEqual(plan.action, "wait")


if __name__ == "__main__":
    unittest.main()
