from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from social_media_agent.config import Settings
from social_media_agent.image_generation import GeneratedPage, generate_ip_page_images
from social_media_agent.integrations.feishu import FeishuBaseClient
from social_media_agent.ip_mapping import IPMapping
from social_media_agent.ip_workflow import (
    IPBriefResult,
    IPPackagingResult,
    create_ip_comic_brief,
    create_ip_xhs_packaging,
    make_ip_skill_runner,
)


@dataclass(frozen=True)
class IPPipelinePlan:
    script_record_id: str
    action: str
    reason: str
    page_count: int = 0
    pending_image_page_ids: tuple[str, ...] = ()
    ready_page_count: int = 0
    result_ids: tuple[str, ...] = ()
    executed: bool = False


def plan_ip_script_pipeline(
    client: FeishuBaseClient,
    mapping: IPMapping,
    script_record_id: str,
) -> IPPipelinePlan:
    script = client.get_record(mapping.scripts.table_id, script_record_id)
    script_status = _field_text(
        script.get("fields", {}).get(mapping.scripts.fields["status"])
    )
    script_status_values = mapping.scripts.status_values
    page_records = _page_records_for_script(client, mapping, script_record_id)

    if script_status == script_status_values["confirmed_for_comic"]:
        return IPPipelinePlan(
            script_record_id=script_record_id,
            action="brief",
            reason="Script is confirmed for comic; generate or refresh page briefs.",
            page_count=len(page_records),
        )

    if not page_records:
        return IPPipelinePlan(
            script_record_id=script_record_id,
            action="wait",
            reason=f"No comic page records found; script status is {script_status or '<empty>'}.",
        )

    page_status = mapping.comic_panels.status_values
    pending_image_pages = [
        record
        for record in page_records
        if _field_text(record.get("fields", {}).get(mapping.comic_panels.fields["status"]))
        == page_status["pending_image_generation"]
    ]
    if pending_image_pages:
        return IPPipelinePlan(
            script_record_id=script_record_id,
            action="images",
            reason="Some pages are waiting for image generation.",
            page_count=len(page_records),
            pending_image_page_ids=tuple(_record_id(record) for record in pending_image_pages),
            ready_page_count=_ready_page_count(mapping, page_records),
        )

    ready_count = _ready_page_count(mapping, page_records)
    if ready_count == len(page_records):
        publish_records = _xhs_publish_records_for_script(client, mapping, script_record_id)
        if publish_records:
            return IPPipelinePlan(
                script_record_id=script_record_id,
                action="wait",
                reason="XHS publishing record already exists; waiting for human review/publish.",
                page_count=len(page_records),
                ready_page_count=ready_count,
            )
        return IPPipelinePlan(
            script_record_id=script_record_id,
            action="package",
            reason="All pages for this script are ready for publishing.",
            page_count=len(page_records),
            ready_page_count=ready_count,
        )

    return IPPipelinePlan(
        script_record_id=script_record_id,
        action="wait",
        reason="Waiting for human retouch/review before packaging.",
        page_count=len(page_records),
        ready_page_count=ready_count,
    )


def run_ip_script_pipeline_next(
    client: FeishuBaseClient,
    mapping: IPMapping,
    settings: Settings,
    script_record_id: str,
    *,
    upload_to_feishu: bool = False,
    dry_run: bool = False,
) -> IPPipelinePlan:
    plan = plan_ip_script_pipeline(client, mapping, script_record_id)
    if dry_run or plan.action == "wait":
        return plan

    if plan.action == "brief":
        result: IPBriefResult = create_ip_comic_brief(
            client=client,
            mapping=mapping,
            script_record_id=script_record_id,
            skill_runner=make_ip_skill_runner(settings),
        )
        return _executed(plan, result_ids=tuple(result.page_ids))

    if plan.action == "images":
        generated: list[GeneratedPage] = []
        for page_record_id in plan.pending_image_page_ids:
            generated.append(
                generate_ip_page_images(
                    client=client,
                    mapping=mapping,
                    settings=settings,
                    page_record_id=page_record_id,
                    upload_to_feishu=upload_to_feishu,
                )
            )
        return _executed(plan, result_ids=tuple(page.page_id for page in generated))

    if plan.action == "package":
        result: IPPackagingResult = create_ip_xhs_packaging(
            client=client,
            mapping=mapping,
            script_record_id=script_record_id,
            skill_runner=make_ip_skill_runner(settings),
            require_ready_pages=True,
        )
        return _executed(plan, result_ids=tuple(result.publish_ids))

    return plan


def _executed(plan: IPPipelinePlan, result_ids: tuple[str, ...]) -> IPPipelinePlan:
    return IPPipelinePlan(
        script_record_id=plan.script_record_id,
        action=plan.action,
        reason=plan.reason,
        page_count=plan.page_count,
        pending_image_page_ids=plan.pending_image_page_ids,
        ready_page_count=plan.ready_page_count,
        result_ids=result_ids,
        executed=True,
    )


def _page_records_for_script(
    client: FeishuBaseClient,
    mapping: IPMapping,
    script_record_id: str,
) -> list[dict[str, Any]]:
    records = client.list_records(mapping.comic_panels.table_id)
    source_field = mapping.comic_panels.fields["source_script"]
    matches = [
        record
        for record in records
        if _field_text(record.get("fields", {}).get(source_field)) == script_record_id
    ]
    return sorted(
        matches,
        key=lambda record: _coerce_int(
            record.get("fields", {}).get(mapping.comic_panels.fields["page_number"]),
            999,
        ),
    )


def _ready_page_count(mapping: IPMapping, records: list[dict[str, Any]]) -> int:
    status_field = mapping.comic_panels.fields["status"]
    ready = mapping.comic_panels.status_values["ready_for_publish"]
    return sum(
        1
        for record in records
        if _field_text(record.get("fields", {}).get(status_field)) == ready
    )


def _record_id(record: dict[str, Any]) -> str:
    return str(record.get("record_id") or record.get("id") or "")


def _xhs_publish_records_for_script(
    client: FeishuBaseClient,
    mapping: IPMapping,
    script_record_id: str,
) -> list[dict[str, Any]]:
    source_field = mapping.xhs_publishing.fields["source_script"]
    return [
        record
        for record in client.list_records(mapping.xhs_publishing.table_id)
        if _field_text(record.get("fields", {}).get(source_field)) == script_record_id
    ]


def _field_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "、".join(_field_text(item) for item in value if _field_text(item))
    if isinstance(value, dict):
        for key in ("text", "name", "value"):
            if key in value:
                return _field_text(value[key])
        return str(value)
    return str(value).strip()


def _coerce_int(value: Any, default: int) -> int:
    try:
        return int(float(_field_text(value)))
    except (TypeError, ValueError):
        return default
