from __future__ import annotations

import json
import unittest
from typing import Any

from social_media_agent.mapping import FeishuMapping
from social_media_agent.workflow import write_topic_to_feishu


class _FakeFeishuClient:
    def __init__(
        self,
        records_by_table: dict[str, list[dict[str, Any]]],
        fields_by_table: dict[str, list[dict[str, Any]]],
    ) -> None:
        self.records_by_table = records_by_table
        self.fields_by_table = fields_by_table
        self.created: list[tuple[str, dict[str, Any]]] = []
        self.updated: list[tuple[str, str, dict[str, Any]]] = []

    def list_records(self, table_id: str) -> list[dict[str, Any]]:
        return list(self.records_by_table.get(table_id, []))

    def list_fields(self, table_id: str) -> list[dict[str, Any]]:
        return list(self.fields_by_table.get(table_id, []))

    def create_record(self, table_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        record_id = f"created-{len(self.created) + 1}"
        self.created.append((table_id, fields))
        self.records_by_table.setdefault(table_id, []).append(
            {"record_id": record_id, "fields": fields}
        )
        return {"record_id": record_id}

    def update_record(
        self, table_id: str, record_id: str, fields: dict[str, Any]
    ) -> dict[str, Any]:
        self.updated.append((table_id, record_id, fields))
        for record in self.records_by_table.setdefault(table_id, []):
            if record.get("record_id") == record_id:
                record.setdefault("fields", {}).update(fields)
                return {"record_id": record_id}
        self.records_by_table[table_id].append({"record_id": record_id, "fields": fields})
        return {"record_id": record_id}


class OfficialWorkflowTests(unittest.TestCase):
    def test_write_topic_updates_existing_canva_export_record(self) -> None:
        mapping = FeishuMapping.load("config/feishu_mapping.example.json")
        export = mapping.canva_export_for_template("001")
        existing_export_record_id = "export-existing-1"
        topic_record_id = "topic-1"
        result_json = json.dumps(
            {
                "canva_export_record_id": existing_export_record_id,
                "content_fields": {"theme_title": "old"},
            }
        )
        topic = {
            "record_id": topic_record_id,
            "fields": {
                mapping.topics.fields["title"]: "Topic title",
                mapping.topics.fields["core_point"]: "Core point",
                mapping.topics.fields["description"]: "Description",
                mapping.topics.fields["materials"]: [],
                mapping.topics.fields["canva_template"]: "001",
                mapping.topics.fields["status"]: mapping.topics.status_values["confirmed"],
                mapping.topics.fields["result_json"]: result_json,
                mapping.topics.fields["requirements"]: "",
            },
        }
        client = _FakeFeishuClient(
            records_by_table={
                mapping.topics.table_id: [topic],
                export.table_id: [
                    {"record_id": existing_export_record_id, "fields": {"theme_title": "old"}}
                ],
            },
            fields_by_table={
                export.table_id: [
                    {"field_name": "theme_title", "ui_type": "Text"},
                    {"field_name": "main_headline", "ui_type": "Text"},
                    {"field_name": "page_number", "ui_type": "Text"},
                ]
            },
        )

        result = write_topic_to_feishu(
            client=client,  # type: ignore[arg-type]
            mapping=mapping,
            topic_record_id=topic_record_id,
        )

        self.assertEqual(result.export_record_id, existing_export_record_id)
        self.assertEqual(client.created, [])
        export_updates = [
            update
            for update in client.updated
            if update[0] == export.table_id and update[1] == existing_export_record_id
        ]
        self.assertEqual(len(export_updates), 1)
        topic_status_updates = [
            update[2].get(mapping.topics.fields["status"])
            for update in client.updated
            if update[0] == mapping.topics.table_id and update[1] == topic_record_id
        ]
        self.assertEqual(
            topic_status_updates[-1],
            mapping.topics.status_values["pending_canva"],
        )


if __name__ == "__main__":
    unittest.main()
