from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from social_media_agent.integrations.feishu import FeishuBaseClient
from social_media_agent.mapping import FeishuMapping, TableMapping


TASK_LOG_TABLE_NAME = "Agent任务日志表"
TASK_LOG_FIELDS = {
    "task_name": "任务名称",
    "task_type": "任务类型",
    "status": "状态",
    "trigger": "触发方式",
    "lock_date": "锁定日期",
    "started_at": "开始时间",
    "finished_at": "结束时间",
    "materials_created": "创建素材数",
    "topics_created": "创建选题数",
    "canva_rows_written": "写入Canva数",
    "params_json": "运行参数JSON",
    "result_json": "结果JSON",
    "error": "错误信息",
}
TASK_LOG_STATUS = {
    "running": "运行中",
    "success": "成功",
    "failed": "失败",
    "skipped": "跳过",
}


@dataclass(frozen=True)
class TaskLogMappingResult:
    table_id: str
    name: str
    fields: dict[str, str]
    status_values: dict[str, str]

    def to_json_block(self) -> dict[str, Any]:
        return {
            "table_id": self.table_id,
            "name": self.name,
            "fields": self.fields,
            "status_values": self.status_values,
        }


class TaskLogStore:
    def __init__(self, client: FeishuBaseClient, table: TableMapping) -> None:
        self.client = client
        self.table = table

    def has_success(self, task_type: str, lock_date: date) -> bool:
        return self.has_status(task_type, lock_date, self.table.status_values["success"])

    def has_running(self, task_type: str, lock_date: date) -> bool:
        return self.has_status(task_type, lock_date, self.table.status_values["running"])

    def has_recent_running(
        self, task_type: str, lock_date: date, max_age_minutes: int
    ) -> bool:
        cutoff = datetime.now() - timedelta(minutes=max_age_minutes)
        lock = lock_date.isoformat()
        for record in self.client.list_records(self.table.table_id):
            fields = record.get("fields", {})
            if (
                _text(fields.get(self.table.fields["task_type"])) != task_type
                or _text(fields.get(self.table.fields["lock_date"])) != lock
                or _text(fields.get(self.table.fields["status"]))
                != self.table.status_values["running"]
            ):
                continue
            started_at = _parse_datetime(_text(fields.get(self.table.fields["started_at"])))
            if not started_at or started_at >= cutoff:
                return True
        return False

    def has_status(self, task_type: str, lock_date: date, status: str) -> bool:
        lock = lock_date.isoformat()
        for record in self.client.list_records(self.table.table_id):
            fields = record.get("fields", {})
            if (
                _text(fields.get(self.table.fields["task_type"])) == task_type
                and _text(fields.get(self.table.fields["lock_date"])) == lock
                and _text(fields.get(self.table.fields["status"])) == status
            ):
                return True
        return False

    def create_running(
        self,
        task_type: str,
        trigger: str,
        lock_date: date,
        params: dict[str, Any],
    ) -> str:
        now = datetime.now().isoformat(timespec="seconds")
        created = self.client.create_record(
            self.table.table_id,
            {
                self.table.fields["task_name"]: f"{task_type}-{lock_date.isoformat()}",
                self.table.fields["task_type"]: task_type,
                self.table.fields["status"]: self.table.status_values["running"],
                self.table.fields["trigger"]: trigger,
                self.table.fields["lock_date"]: lock_date.isoformat(),
                self.table.fields["started_at"]: now,
                self.table.fields["params_json"]: json.dumps(params, ensure_ascii=False),
                self.table.fields["error"]: "",
            },
        )
        return str(created.get("record_id") or created.get("id"))

    def mark_success(
        self,
        record_id: str,
        materials_created: int = 0,
        topics_created: int = 0,
        canva_rows_written: int = 0,
        result: dict[str, Any] | None = None,
    ) -> None:
        self.client.update_record(
            self.table.table_id,
            record_id,
            {
                self.table.fields["status"]: self.table.status_values["success"],
                self.table.fields["finished_at"]: datetime.now().isoformat(
                    timespec="seconds"
                ),
                self.table.fields["materials_created"]: materials_created,
                self.table.fields["topics_created"]: topics_created,
                self.table.fields["canva_rows_written"]: canva_rows_written,
                self.table.fields["result_json"]: json.dumps(
                    result or {}, ensure_ascii=False
                ),
                self.table.fields["error"]: "",
            },
        )

    def mark_failed(self, record_id: str, error: str) -> None:
        self.client.update_record(
            self.table.table_id,
            record_id,
            {
                self.table.fields["status"]: self.table.status_values["failed"],
                self.table.fields["finished_at"]: datetime.now().isoformat(
                    timespec="seconds"
                ),
                self.table.fields["error"]: error,
            },
        )


def ensure_task_log_table(client: FeishuBaseClient) -> TaskLogMappingResult:
    table_id = ""
    for table in client.list_tables():
        if table.get("name") == TASK_LOG_TABLE_NAME:
            table_id = str(table.get("table_id") or "")
            break

    if not table_id:
        created = client.create_table(
            TASK_LOG_TABLE_NAME,
            fields=[
                {"field_name": TASK_LOG_FIELDS["task_name"], "type": 1},
            ],
        )
        table_id = str(created.get("table_id") or "")

    existing_field_names = {
        field.get("field_name") for field in client.list_fields(table_id)
    }
    for field_name in TASK_LOG_FIELDS.values():
        if field_name in existing_field_names:
            continue
        client.create_field(table_id, field_name, field_type=1)

    return TaskLogMappingResult(
        table_id=table_id,
        name=TASK_LOG_TABLE_NAME,
        fields=dict(TASK_LOG_FIELDS),
        status_values=dict(TASK_LOG_STATUS),
    )


def task_log_store(
    client: FeishuBaseClient, mapping: FeishuMapping
) -> TaskLogStore | None:
    if not mapping.task_logs:
        return None
    return TaskLogStore(client, mapping.task_logs)


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return ", ".join(filter(None, (_text(item) for item in value)))
    if isinstance(value, dict):
        for key in ("text", "name", "link", "url", "value"):
            if key in value:
                return _text(value[key])
    return str(value)


def _parse_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
