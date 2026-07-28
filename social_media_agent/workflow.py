from __future__ import annotations

import json
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from social_media_agent.config import Settings
from social_media_agent.excel.xlsx import write_xlsx
from social_media_agent.extraction import ExtractionError, extract_text
from social_media_agent.integrations.feishu import FeishuAuthClient, FeishuBaseClient
from social_media_agent.mapping import FeishuMapping, TableMapping
from social_media_agent.skill_runner import SkillRunner


@dataclass(frozen=True)
class WorkflowResult:
    task_id: str
    run_dir: Path
    excel_path: Path
    topic_title: str
    topic_record_id: str
    materials_count: int
    headers_count: int


@dataclass(frozen=True)
class FeishuWriteResult:
    topic_record_id: str
    topic_title: str
    export_record_id: str
    fields_count: int
    next_status: str
    export_table_name: str


@dataclass(frozen=True)
class MaterialParseResult:
    material_record_id: str
    material_name: str
    next_status: str


@dataclass(frozen=True)
class TopicCandidateResult:
    topic_record_id: str
    topic_title: str
    material_record_id: str
    skipped: bool = False


@dataclass(frozen=True)
class TopicCandidateBatchResult:
    material_record_id: str
    candidates: list[TopicCandidateResult]
    skipped: bool = False


def build_feishu_client(settings: Settings) -> FeishuBaseClient:
    token = FeishuAuthClient(
        app_id=settings.feishu_app_id,
        app_secret=settings.feishu_app_secret,
        api_base_url=settings.feishu_api_base_url,
    ).get_tenant_access_token()
    return FeishuBaseClient(
        app_token=settings.feishu_base_app_token,
        tenant_access_token=token,
        api_base_url=settings.feishu_api_base_url,
    )


def scan_confirmed_topics(
    client: FeishuBaseClient, mapping: FeishuMapping, limit: int = 10
) -> list[dict[str, Any]]:
    records = client.list_records(mapping.topics.table_id)
    status_field = mapping.topics.fields["status"]
    confirmed = mapping.topics.status_values["confirmed"]
    matches = [
        record
        for record in records
        if _field_text(record.get("fields", {}).get(status_field)) == confirmed
    ]
    return matches[:limit]


def scan_pending_materials(
    client: FeishuBaseClient, mapping: FeishuMapping, limit: int = 10
) -> list[dict[str, Any]]:
    records = client.list_records(mapping.materials.table_id)
    status_field = mapping.materials.fields["parse_status"]
    pending = mapping.materials.status_values["pending"]
    matches = [
        record
        for record in records
        if _field_text(record.get("fields", {}).get(status_field)) == pending
    ]
    return matches[:limit]


def scan_parsed_materials(
    client: FeishuBaseClient, mapping: FeishuMapping, limit: int = 10
) -> list[dict[str, Any]]:
    records = client.list_records(mapping.materials.table_id)
    status_field = mapping.materials.fields["parse_status"]
    parsed = mapping.materials.status_values["parsed"]
    matches = []
    for record in records:
        fields = record.get("fields", {})
        if _field_text(fields.get(status_field)) != parsed:
            continue
        if not _material_is_adopted_for_topics(mapping, fields):
            continue
        if not _material_needs_topic_generation(mapping, fields):
            continue
        matches.append(record)
    return matches[:limit]


def scan_parsed_materials_pending_adoption(
    client: FeishuBaseClient, mapping: FeishuMapping, limit: int = 10
) -> list[dict[str, Any]]:
    records = client.list_records(mapping.materials.table_id)
    status_field = mapping.materials.fields["parse_status"]
    parsed = mapping.materials.status_values["parsed"]
    adoption_field = mapping.materials.fields.get("adoption_status")
    if not adoption_field:
        return []
    matches = [
        record
        for record in records
        if _field_text(record.get("fields", {}).get(status_field)) == parsed
        and _field_text(record.get("fields", {}).get(adoption_field)) == "待采用"
    ]
    return matches[:limit]


def backfill_material_topic_generation_status(
    client: FeishuBaseClient, mapping: FeishuMapping
) -> tuple[int, int]:
    status_field = mapping.materials.fields.get("topic_generation_status")
    if not status_field:
        return (0, 0)
    materials = client.list_records(mapping.materials.table_id)
    topics = client.list_records(mapping.topics.table_id)
    material_ids_with_topics = set()
    for topic in topics:
        fields = topic.get("fields", {})
        for material_id in _linked_record_ids(fields.get(mapping.topics.fields["materials"])):
            material_ids_with_topics.add(material_id)

    updated = 0
    skipped = 0
    for material in materials:
        record_id = str(material.get("record_id") or material.get("id") or "")
        if not record_id:
            skipped += 1
            continue
        fields = material.get("fields", {})
        current = _field_text(fields.get(status_field))
        if current:
            skipped += 1
            continue
        if record_id in material_ids_with_topics:
            _mark_material_topic_generation(
                mapping,
                client,
                record_id,
                "topic_generated",
                generated_at=True,
            )
            updated += 1
        else:
            skipped += 1
    return updated, skipped


def parse_material_to_feishu(
    client: FeishuBaseClient,
    mapping: FeishuMapping,
    material_record_id: str,
) -> MaterialParseResult:
    material = _find_record(client, mapping.materials.table_id, material_record_id)
    fields = material.get("fields", {})
    client.update_record(
        mapping.materials.table_id,
        material_record_id,
        {
            mapping.materials.fields["parse_status"]: mapping.materials.status_values[
                "processing"
            ],
            mapping.materials.fields["error"]: "",
        },
    )
    try:
        extracted_text = _extract_material_attachment_text(client, fields, mapping)
        status = mapping.materials.status_values["parsed"]
        client.update_record(
            mapping.materials.table_id,
            material_record_id,
            _with_topic_generation_status(
                mapping,
                {
                mapping.materials.fields["parse_status"]: status,
                mapping.materials.fields["temporary_text"]: extracted_text,
                mapping.materials.fields["error"]: "",
                },
                "topic_pending",
            ),
        )
    except Exception as exc:
        client.update_record(
            mapping.materials.table_id,
            material_record_id,
            {
                mapping.materials.fields["parse_status"]: mapping.materials.status_values[
                    "failed"
                ],
                mapping.materials.fields["error"]: str(exc),
            },
        )
        raise
    return MaterialParseResult(
        material_record_id=material_record_id,
        material_name=_field_text(fields.get(mapping.materials.fields["name"])),
        next_status=status,
    )


def create_candidate_topic_from_material(
    client: FeishuBaseClient,
    mapping: FeishuMapping,
    material_record_id: str,
    skill_runner: SkillRunner | None = None,
) -> TopicCandidateBatchResult:
    material = _find_record(client, mapping.materials.table_id, material_record_id)
    fields = material.get("fields", {})
    if not _material_is_adopted_for_topics(mapping, fields):
        return TopicCandidateBatchResult(
            material_record_id=material_record_id,
            candidates=[],
            skipped=True,
        )
    if not _material_needs_topic_generation(mapping, fields):
        return TopicCandidateBatchResult(
            material_record_id=material_record_id,
            candidates=[],
            skipped=True,
        )
    _mark_material_topic_generation(mapping, client, material_record_id, "topic_generating")
    try:
        if skill_runner:
            result = _create_candidate_topic_with_skill(
                client=client,
                mapping=mapping,
                material=material,
                material_record_id=material_record_id,
                skill_runner=skill_runner,
            )
        else:
            result = _create_candidate_topic_without_skill(
                client=client,
                mapping=mapping,
                material_record_id=material_record_id,
                fields=fields,
            )
        if result.skipped:
            _mark_material_topic_generation(
                mapping, client, material_record_id, "topic_pending"
            )
        else:
            _mark_material_topic_generation(
                mapping,
                client,
                material_record_id,
                "topic_generated",
                generated_at=True,
            )
        return result
    except Exception as exc:
        _mark_material_topic_generation(
            mapping,
            client,
            material_record_id,
            "topic_failed",
            error=str(exc),
        )
        raise


def run_topic(
    client: FeishuBaseClient,
    mapping: FeishuMapping,
    topic_record_id: str,
    runs_dir: Path,
) -> WorkflowResult:
    topic = _find_record(client, mapping.topics.table_id, topic_record_id)
    topic_fields = topic.get("fields", {})
    material_records = _load_linked_materials(client, mapping, topic_fields)
    canva_export = _canva_export_for_topic(mapping, topic_fields)
    canva_headers = _load_canva_headers(client, canva_export)

    task_id = _task_id(topic_record_id)
    run_dir = runs_dir / task_id
    run_dir.mkdir(parents=True, exist_ok=True)

    topic_title = _field_text(topic_fields.get(mapping.topics.fields["title"]))
    row = _mock_canva_row(topic_fields, mapping, canva_headers, material_records)
    excel_path = run_dir / "canva_bulk_create.xlsx"

    _write_json(run_dir / "input_topic.json", topic)
    _write_json(run_dir / "input_materials.json", material_records)
    _write_json(run_dir / "canva_headers.json", canva_headers)
    _write_json(run_dir / "canva_fields.json", row)
    write_xlsx(excel_path, canva_headers, [row])

    summary = {
        "task_id": task_id,
        "topic_record_id": topic_record_id,
        "topic_title": topic_title,
        "materials_count": len(material_records),
        "headers_count": len(canva_headers),
        "excel_path": str(excel_path),
        "status": "canva_excel_generated",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _write_json(run_dir / "task_summary.json", summary)

    return WorkflowResult(
        task_id=task_id,
        run_dir=run_dir,
        excel_path=excel_path,
        topic_title=topic_title,
        topic_record_id=topic_record_id,
        materials_count=len(material_records),
        headers_count=len(canva_headers),
    )


def write_topic_to_feishu(
    client: FeishuBaseClient,
    mapping: FeishuMapping,
    topic_record_id: str,
    next_status: str | None = None,
    skill_runner: SkillRunner | None = None,
) -> FeishuWriteResult:
    topic = _find_record(client, mapping.topics.table_id, topic_record_id)
    topic_fields = topic.get("fields", {})
    material_records = _load_linked_materials(client, mapping, topic_fields)
    topic_title = _field_text(topic_fields.get(mapping.topics.fields["title"]))
    canva_export = _canva_export_for_topic(mapping, topic_fields)
    canva_headers = _load_canva_headers(client, canva_export)
    status = next_status or mapping.topics.status_values["pending_canva"]

    client.update_record(
        mapping.topics.table_id,
        topic_record_id,
        {
            mapping.topics.fields["status"]: mapping.topics.status_values["generating"],
            mapping.topics.fields["error"]: "",
        },
    )
    try:
        row = (
            _canva_row_with_skill(
                mapping=mapping,
                topic=topic,
                topic_fields=topic_fields,
                materials=material_records,
                canva_headers=canva_headers,
                canva_template=_field_text(
                    topic_fields.get(mapping.topics.fields["canva_template"])
                )
                or "001",
                skill_runner=skill_runner,
            )
            if skill_runner
            else _mock_canva_row(topic_fields, mapping, canva_headers, material_records)
        )
        existing_export_record_id = _existing_canva_export_record_id(mapping, topic_fields)
        if existing_export_record_id:
            saved = client.update_record(canva_export.table_id, existing_export_record_id, row)
        else:
            saved = client.create_record(canva_export.table_id, row)
        export_record_id = str(saved.get("record_id") or saved.get("id") or existing_export_record_id)
        result_payload = {
            "status": "success",
            "template_id": _field_text(
                topic_fields.get(mapping.topics.fields["canva_template"])
            )
            or "001",
            "content_fields": row,
            "canva_export_table": canva_export.name,
            "canva_export_record_id": export_record_id,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        client.update_record(
            mapping.topics.table_id,
            topic_record_id,
            {
                mapping.topics.fields["status"]: status,
                mapping.topics.fields["result_json"]: json.dumps(
                    result_payload, ensure_ascii=False
                ),
                mapping.topics.fields["error"]: "",
            },
        )
    except Exception as exc:
        client.update_record(
            mapping.topics.table_id,
            topic_record_id,
            {
                mapping.topics.fields["status"]: mapping.topics.status_values["failed"],
                mapping.topics.fields["error"]: str(exc),
            },
        )
        raise

    return FeishuWriteResult(
        topic_record_id=topic_record_id,
        topic_title=topic_title,
        export_record_id=export_record_id,
        fields_count=len(row),
        next_status=status,
        export_table_name=canva_export.name,
    )


def _create_candidate_topic_with_skill(
    client: FeishuBaseClient,
    mapping: FeishuMapping,
    material: dict[str, Any],
    material_record_id: str,
    skill_runner: SkillRunner,
) -> TopicCandidateBatchResult:
    fields = material.get("fields", {})
    recent_topics = [
        _field_text(topic.get("fields", {}).get(mapping.topics.fields["title"]))
        for topic in client.list_records(mapping.topics.table_id)
    ][-20:]
    payload = {
        "materials": [_material_payload(mapping, material)],
        "account": {
            "name": "MindSight",
            "positioning": "面向品牌、产品、消费者研究和营销团队的洞察型公众号内容。",
        },
        "default_content_type": "Aha卡片",
        "default_canva_template": "001",
        "candidate_goal": "Return 3-5 focused candidates if the material contains multiple products, trend words, modules, cases, or mechanisms.",
        "recent_topics": recent_topics,
    }
    result = skill_runner.run_material_topic(payload)
    material_update = _first_material_update(result, material_record_id)
    if material_update:
        client.update_record(
            mapping.materials.table_id,
            material_record_id,
            {
                mapping.materials.fields["summary"]: _truncate(
                    _field_text(material_update.get("summary")), 5000
                ),
                mapping.materials.fields["core_points"]: _truncate(
                    "\n".join(_as_text_list(material_update.get("core_points"))), 5000
                ),
                mapping.materials.fields["evidence"]: _truncate(
                    "\n".join(_as_text_list(material_update.get("evidence"))), 5000
                ),
                mapping.materials.fields["error"]: "",
            },
        )

    candidates = result.get("candidates") or []
    if not candidates:
        return TopicCandidateBatchResult(
            material_record_id=material_record_id,
            candidates=[],
            skipped=True,
        )
    created_or_updated = []
    for index, candidate in enumerate(candidates, start=1):
        topic_fields = _candidate_topic_fields_from_skill(
            mapping=mapping,
            material_record_id=material_record_id,
            candidate=candidate,
            material_update=material_update,
            candidate_index=index,
        )
        dedupe_key = topic_fields[mapping.topics.fields["dedupe_key"]]
        existing = _find_topic_by_dedupe_key(client, mapping, dedupe_key)
        if existing:
            client.update_record(
                mapping.topics.table_id,
                str(existing.get("record_id") or existing.get("id")),
                _topic_fields_for_existing_update(mapping, topic_fields),
            )
            created_or_updated.append(
                TopicCandidateResult(
                    topic_record_id=str(existing.get("record_id") or existing.get("id")),
                    topic_title=topic_fields[mapping.topics.fields["title"]],
                    material_record_id=material_record_id,
                )
            )
            continue
        created = client.create_record(mapping.topics.table_id, topic_fields)
        created_or_updated.append(
            TopicCandidateResult(
                topic_record_id=str(created.get("record_id") or created.get("id")),
                topic_title=topic_fields[mapping.topics.fields["title"]],
                material_record_id=material_record_id,
            )
        )
    return TopicCandidateBatchResult(
        material_record_id=material_record_id,
        candidates=created_or_updated,
    )


def _canva_row_with_skill(
    mapping: FeishuMapping,
    topic: dict[str, Any],
    topic_fields: dict[str, Any],
    materials: list[dict[str, Any]],
    canva_headers: list[str],
    canva_template: str,
    skill_runner: SkillRunner,
) -> dict[str, str]:
    payload = {
        "topic": _topic_payload(mapping, topic),
        "materials": [_material_payload(mapping, material) for material in materials],
        "canva_template": canva_template,
        "canva_fields": canva_headers,
        "char_limits": {},
        "brand_voice": {
            "name": "MindSight",
            "rules": [
                "洞察先行，克制表达",
                "面向品牌、产品、消费者研究和营销团队",
                "不夸大，不编造来源材料之外的事实",
            ],
        },
    }
    result = skill_runner.run_official_canva(payload)
    content_fields = result["content_fields"]
    missing = [header for header in canva_headers if header not in content_fields]
    if missing:
        raise ValueError(f"official-canva skill missed fields: {', '.join(missing)}")
    row = {header: _field_text(content_fields.get(header)) for header in canva_headers}
    _normalize_template_001_row(row)
    row.update(_fixed_canva_values(mapping, topic_fields, canva_headers))
    return row


def _create_candidate_topic_without_skill(
    client: FeishuBaseClient,
    mapping: FeishuMapping,
    material_record_id: str,
    fields: dict[str, Any],
) -> TopicCandidateBatchResult:
    topic_fields = _candidate_topic_fields(material_record_id, fields, mapping)
    dedupe_key = topic_fields[mapping.topics.fields["dedupe_key"]]
    existing = _find_topic_by_dedupe_key(client, mapping, dedupe_key)
    if existing:
        client.update_record(
            mapping.topics.table_id,
            str(existing.get("record_id") or existing.get("id")),
            _topic_fields_for_existing_update(mapping, topic_fields),
        )
        return TopicCandidateBatchResult(
            material_record_id=material_record_id,
            candidates=[
                TopicCandidateResult(
                    topic_record_id=str(existing.get("record_id") or existing.get("id")),
                    topic_title=topic_fields[mapping.topics.fields["title"]],
                    material_record_id=material_record_id,
                )
            ],
        )
    created = client.create_record(mapping.topics.table_id, topic_fields)
    return TopicCandidateBatchResult(
        material_record_id=material_record_id,
        candidates=[
            TopicCandidateResult(
                topic_record_id=str(created.get("record_id") or created.get("id")),
                topic_title=topic_fields[mapping.topics.fields["title"]],
                material_record_id=material_record_id,
            )
        ],
    )


def _load_linked_materials(
    client: FeishuBaseClient, mapping: FeishuMapping, topic_fields: dict[str, Any]
) -> list[dict[str, Any]]:
    value = topic_fields.get(mapping.topics.fields["materials"], [])
    record_ids = _linked_record_ids(value)
    materials = []
    for record_id in record_ids:
        materials.append(_find_record(client, mapping.materials.table_id, record_id))
    return materials


def _material_is_adopted_for_topics(
    mapping: FeishuMapping, material_fields: dict[str, Any]
) -> bool:
    adoption_field = mapping.materials.fields.get("adoption_status")
    if not adoption_field:
        return True
    adoption = _field_text(material_fields.get(adoption_field))
    # Uploaded/internal materials have no adoption field value and should keep flowing.
    if not adoption:
        return True
    return adoption == "采用"


def _extract_material_attachment_text(
    client: FeishuBaseClient, fields: dict[str, Any], mapping: FeishuMapping
) -> str:
    attachments = _attachments(fields.get(mapping.materials.fields["original_file"]))
    if not attachments:
        return ""

    parts = []
    with tempfile.TemporaryDirectory(prefix="social_media_agent_") as tmp_dir:
        for index, attachment in enumerate(attachments, start=1):
            name = _attachment_name(attachment, index)
            url = attachment.get("url") or attachment.get("tmp_url")
            if not url:
                continue
            path = Path(tmp_dir) / name
            client.download_url(url, path)
            try:
                text = extract_text(path)
            except ExtractionError as exc:
                parts.append(f"[{name}] 解析失败：{exc}")
                continue
            if text:
                parts.append(f"[{name}]\n{text}")
    return _truncate("\n\n".join(parts), 20000)


def _attachments(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    return []


def _attachment_name(attachment: dict[str, Any], index: int) -> str:
    name = (
        attachment.get("name")
        or attachment.get("file_name")
        or attachment.get("text")
        or f"attachment_{index}"
    )
    return str(name).replace("/", "_").replace("\\", "_")


def _material_payload(mapping: FeishuMapping, material: dict[str, Any]) -> dict[str, Any]:
    fields = material.get("fields", {})
    return {
        "material_record_id": str(material.get("record_id") or material.get("id") or ""),
        "material_name": _field_text(fields.get(mapping.materials.fields["name"])),
        "material_type": _field_text(fields.get(mapping.materials.fields["type"])),
        "parse_status": _field_text(fields.get(mapping.materials.fields["parse_status"])),
        "summary": _field_text(fields.get(mapping.materials.fields["summary"])),
        "core_points": _field_text(fields.get(mapping.materials.fields["core_points"])),
        "evidence": _field_text(fields.get(mapping.materials.fields["evidence"])),
        "temporary_text": _truncate(
            _field_text(fields.get(mapping.materials.fields["temporary_text"])), 18000
        ),
    }


def _topic_payload(mapping: FeishuMapping, topic: dict[str, Any]) -> dict[str, Any]:
    fields = topic.get("fields", {})
    return {
        "topic_record_id": str(topic.get("record_id") or topic.get("id") or ""),
        "topic_title": _field_text(fields.get(mapping.topics.fields["title"])),
        "source": _field_text(fields.get(mapping.topics.fields["source"])),
        "core_point": _field_text(fields.get(mapping.topics.fields["core_point"])),
        "topic_description": _field_text(fields.get(mapping.topics.fields["description"])),
        "recommended_title": _field_text(
            fields.get(mapping.topics.fields["recommended_title"])
        ),
        "target_audience": _field_text(fields.get(mapping.topics.fields["audience"])),
        "content_type": _field_text(fields.get(mapping.topics.fields["content_type"])),
        "canva_template": _field_text(fields.get(mapping.topics.fields["canva_template"]))
        or "001",
        "requirements": _field_text(fields.get(mapping.topics.fields["requirements"])),
    }


def _first_material_update(
    result: dict[str, Any], material_record_id: str
) -> dict[str, Any]:
    for update in result.get("material_updates") or []:
        if str(update.get("material_record_id")) == material_record_id:
            return update
    updates = result.get("material_updates") or []
    return updates[0] if updates and isinstance(updates[0], dict) else {}


def _candidate_topic_fields_from_skill(
    mapping: FeishuMapping,
    material_record_id: str,
    candidate: dict[str, Any],
    material_update: dict[str, Any],
    candidate_index: int = 1,
) -> dict[str, Any]:
    title = _truncate(_field_text(candidate.get("topic_title")), 120)
    if not title:
        raise ValueError("Candidate missing topic_title.")
    core_point = _field_text(candidate.get("core_point"))
    description = _field_text(candidate.get("topic_description"))
    recommended_titles = _as_text_list(candidate.get("recommended_titles"))
    result_payload = {
        "status": "candidate_created",
        "agent": "material-topic",
        "source_material_record_ids": candidate.get("source_material_record_ids")
        or [material_record_id],
        "why_this_topic": _field_text(candidate.get("why_this_topic")),
        "risk_notes": _as_text_list(candidate.get("risk_notes")),
        "material_update": material_update,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return {
        mapping.topics.fields["title"]: title,
        mapping.topics.fields["source"]: "AI生成",
        mapping.topics.fields["core_point"]: core_point,
        mapping.topics.fields["description"]: description,
        mapping.topics.fields["materials"]: [material_record_id],
        mapping.topics.fields["recommended_title"]: "\n".join(recommended_titles)
        or title,
        mapping.topics.fields["audience"]: _field_text(candidate.get("target_audience"))
        or "品牌产品团队、消费者研究从业者、品牌营销负责人",
        mapping.topics.fields["content_type"]: _field_text(candidate.get("content_type"))
        or "Aha卡片",
        mapping.topics.fields["canva_template"]: _field_text(
            candidate.get("canva_template")
        )
        or "001",
        mapping.topics.fields["status"]: mapping.topics.status_values["candidate"],
        mapping.topics.fields["result_json"]: json.dumps(
            result_payload, ensure_ascii=False
        ),
        mapping.topics.fields["error"]: "",
        mapping.topics.fields["requirements"]: "",
        mapping.topics.fields["dedupe_key"]: _candidate_dedupe_key(
            material_record_id, title, candidate_index
        ),
    }


def _candidate_dedupe_key(
    material_record_id: str, topic_title: str, candidate_index: int
) -> str:
    normalized = re.sub(r"\s+", "", topic_title.lower())
    normalized = re.sub(r"[^\w\u4e00-\u9fff]+", "", normalized)
    slug = normalized[:40] or f"candidate{candidate_index}"
    return f"material:{material_record_id}:topic:{slug}:v2"


def _topic_fields_for_existing_update(
    mapping: FeishuMapping, topic_fields: dict[str, Any]
) -> dict[str, Any]:
    update = dict(topic_fields)
    # Preserve human workflow state if the existing topic has already moved beyond candidate.
    update.pop(mapping.topics.fields["status"], None)
    return update


def _fixed_canva_values(
    mapping: FeishuMapping, topic_fields: dict[str, Any], canva_headers: list[str]
) -> dict[str, str]:
    values = {}
    reverse = {value: key for key, value in mapping.canva_exports["001"].fields.items()}
    del reverse
    topic_title_field = mapping.canva_exports["001"].fields.get("topic_title")
    template_id_field = mapping.canva_exports["001"].fields.get("template_id")
    if topic_title_field in canva_headers:
        values[topic_title_field] = _field_text(
            topic_fields.get(mapping.topics.fields["title"])
        )
    if template_id_field in canva_headers:
        values[template_id_field] = _field_text(
            topic_fields.get(mapping.topics.fields["canva_template"])
        ) or "001"
    return values


def _normalize_template_001_row(row: dict[str, str]) -> None:
    if "theme_title" in row:
        row["theme_title"] = _compact_theme_title(row["theme_title"])
    if "series_label" in row and "theme_title" in row:
        row["series_label"] = _ensure_english_series_label(
            row.get("series_label", ""), row["theme_title"]
        )
    _remove_product_life_script_residue(row)


def _compact_theme_title(text: str) -> str:
    stripped = _field_text(text).strip()
    if len(stripped) <= 6 and stripped:
        return stripped
    if any(key in stripped for key in ("AI", "智能体", "数字日记", "洞察")):
        return "洞察加速"
    if "品牌" in stripped and "创新" in stripped:
        return "品牌创新"
    if "产品" in stripped and "创新" in stripped:
        return "产品创新"
    if "用户" in stripped or "消费" in stripped or "需求" in stripped:
        return "用户洞察"
    if "趋势" in stripped:
        return "趋势洞察"
    return stripped[:6] if stripped else "洞察主题"


def _theme_title_english(theme_title: str) -> str:
    mapping = {
        "品牌创新": "Brand Innovation",
        "用户洞察": "Consumer Insight",
        "消费洞察": "Consumer Insight",
        "需求洞察": "Demand Insight",
        "产品创新": "Product Innovation",
        "趋势洞察": "Trend Insight",
        "人群洞察": "Audience Insight",
        "洞察加速": "Insight Acceleration",
        "洞察瓶颈": "Insight Bottleneck",
        "真实记录升级": "Authentic Recording Upgrade",
        "知识沉淀": "Knowledge Accumulation",
        "洞察提速": "Insight Acceleration",
        "甜品化创新": "Dessertification Innovation",
        "创新落地": "Innovation Implementation",
        "记录升级": "Recording Upgrade",
        "研究管理": "Research Management",
        "洞察主题": "Insight Theme",
    }
    title = _field_text(theme_title).strip()
    if title in mapping:
        return mapping[title]
    if "品牌" in title and "创新" in title:
        return "Brand Innovation"
    if "用户" in title or "消费" in title or "需求" in title:
        return "Consumer Insight"
    if "产品" in title:
        return "Product Innovation"
    if "趋势" in title:
        return "Trend Insight"
    return "Insight Theme"


def _ensure_english_series_label(series_label: str, theme_title: str) -> str:
    label = _field_text(series_label).strip()
    if label and not re.search(r"[\u4e00-\u9fff]", label) and label != "Insight Theme":
        return label
    return _theme_title_english(theme_title)


def _remove_product_life_script_residue(row: dict[str, str]) -> None:
    product_markers = "工具|中台|引擎|产品|案例|平台|服务|管理|分析|报告|创新|落地|研究|洞察"
    context = " ".join(
        _field_text(row.get(key))
        for key in ("选题名称", "main_headline", "report_title", "intro_text")
    )
    if not re.search(product_markers, context):
        return
    replacements = {
        "随手记录人生": "真实记录入口",
        "多模态表达人生": "多模态采集",
        "全场景记录人生": "全场景覆盖",
        "即时洞察人生": "即时洞察生成",
        "全景对比人生": "跨项目比较",
        "深度分析人生": "深度定性分析",
    }
    for key in ("section1_life_title", "section2_life_title", "section3_life_title"):
        value = _field_text(row.get(key))
        if value in replacements:
            row[key] = replacements[value]
        elif "人生" in value:
            row[key] = value.replace("人生", "").strip() or value


def _as_text_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [_structured_text(item) for item in value if _structured_text(item)]
    text = _field_text(value)
    return [text] if text else []


def _structured_text(value: Any) -> str:
    if isinstance(value, dict):
        point = _field_text(value.get("point"))
        content = _field_text(value.get("content"))
        evidence = _as_text_list(value.get("evidence"))
        type_name = _field_text(value.get("type"))
        page = _field_text(value.get("page") or value.get("pages"))
        main = point or content or _field_text(value)
        parts = []
        if type_name:
            parts.append(f"[{type_name}]")
        parts.append(main)
        if evidence:
            parts.append("证据：" + "；".join(evidence))
        if page:
            parts.append(f"页码：{page}")
        return " ".join(part for part in parts if part)
    return _field_text(value)


def _candidate_topic_fields(
    material_record_id: str,
    material_fields: dict[str, Any],
    mapping: FeishuMapping,
) -> dict[str, Any]:
    material_name = _field_text(material_fields.get(mapping.materials.fields["name"]))
    summary = _field_text(material_fields.get(mapping.materials.fields["summary"]))
    core_points = _field_text(material_fields.get(mapping.materials.fields["core_points"]))
    evidence = _field_text(material_fields.get(mapping.materials.fields["evidence"]))
    temporary_text = _field_text(material_fields.get(mapping.materials.fields["temporary_text"]))
    if not summary:
        summary = _truncate(temporary_text or material_name, 500)
    if not core_points:
        core_points = _truncate(temporary_text or summary, 700)
    if not evidence:
        evidence = _truncate(temporary_text or summary, 700)

    title = _truncate(f"{material_name}：可转化为 Aha 卡片的洞察选题", 120)
    return {
        mapping.topics.fields["title"]: title,
        mapping.topics.fields["source"]: "AI生成",
        mapping.topics.fields["core_point"]: core_points or summary,
        mapping.topics.fields["description"]: summary,
        mapping.topics.fields["materials"]: [material_record_id],
        mapping.topics.fields["recommended_title"]: title,
        mapping.topics.fields["audience"]: "品牌产品团队、消费者研究从业者、品牌营销负责人",
        mapping.topics.fields["content_type"]: "Aha卡片",
        mapping.topics.fields["canva_template"]: "001",
        mapping.topics.fields["status"]: mapping.topics.status_values["candidate"],
        mapping.topics.fields["result_json"]: json.dumps(
            {
                "status": "candidate_created",
                "source_material_record_id": material_record_id,
                "summary": summary,
                "core_points": core_points,
                "evidence": evidence,
                "created_at": datetime.now(timezone.utc).isoformat(),
            },
            ensure_ascii=False,
        ),
        mapping.topics.fields["error"]: "",
        mapping.topics.fields["requirements"]: "",
        mapping.topics.fields["dedupe_key"]: f"material:{material_record_id}:candidate:v1",
    }


def _load_canva_headers(client: FeishuBaseClient, canva_export: TableMapping) -> list[str]:
    fields = client.list_fields(canva_export.table_id)
    headers = [
        field["field_name"]
        for field in fields
        if field.get("field_name") and field.get("ui_type") not in {"AutoNumber"}
    ]
    if not headers:
        raise ValueError("No Canva export headers found.")
    return headers


def _canva_export_for_topic(
    mapping: FeishuMapping, topic_fields: dict[str, Any]
) -> TableMapping:
    template_id = _field_text(topic_fields.get(mapping.topics.fields["canva_template"])) or "001"
    return mapping.canva_export_for_template(template_id)


def _mock_canva_row(
    topic_fields: dict[str, Any],
    mapping: FeishuMapping,
    headers: list[str],
    materials: list[dict[str, Any]],
) -> dict[str, str]:
    title = _field_text(topic_fields.get(mapping.topics.fields["title"])) or "未命名选题"
    core_point = _field_text(topic_fields.get(mapping.topics.fields["core_point"]))
    description = _field_text(topic_fields.get(mapping.topics.fields["description"]))
    requirements = _field_text(topic_fields.get(mapping.topics.fields["requirements"]))
    source_text = _material_source_text(materials)
    existing_content = _existing_content_fields(topic_fields, mapping)

    defaults = {
        "选题名称": title,
        "模板ID": _field_text(topic_fields.get(mapping.topics.fields["canva_template"])) or "001",
        "series_label": "MindSight Aha",
        "theme_title": title,
        "report_title": title,
        "main_headline": core_point or title,
        "intro_text": description or requirements or "这是一版用于验证 Canva Excel 导出的占位内容。",
        "section1_order": "01",
        "section1_tension": "现象",
        "section1_life_title": "一个值得注意的变化",
        "section1_body": core_point or description or "这里会放入第一部分正文。",
        "section1_design_language": "清晰、克制、适合信息卡片",
        "section1_scripts": "后续由写作 agent 生成。",
        "section2_order": "02",
        "section2_tension": "洞察",
        "section2_life_title": "背后的用户动机",
        "section2_body": requirements or "这里会放入第二部分正文。",
        "section2_design_language": "突出关键词和层级关系",
        "section2_scripts": "后续由写作 agent 生成。",
        "section3_order": "03",
        "section3_tension": "启发",
        "section3_life_title": "可以转化成行动的问题",
        "section3_body": "这里会放入第三部分正文。",
        "section3_design_language": "收束到一句可记住的表达",
        "section3_scripts": "后续由写作 agent 生成。",
        "source_text": source_text,
        "page_number": "3",
    }
    row = {header: defaults.get(header, "") for header in headers}
    for header in headers:
        if header in existing_content and existing_content[header] not in (None, ""):
            row[header] = str(existing_content[header])
    return row


def _existing_content_fields(
    topic_fields: dict[str, Any], mapping: FeishuMapping
) -> dict[str, Any]:
    raw = _field_text(topic_fields.get(mapping.topics.fields["result_json"]))
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    content_fields = parsed.get("content_fields")
    return content_fields if isinstance(content_fields, dict) else {}


def _existing_canva_export_record_id(
    mapping: FeishuMapping, topic_fields: dict[str, Any]
) -> str:
    raw = _field_text(topic_fields.get(mapping.topics.fields["result_json"]))
    if not raw:
        return ""
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return ""
    if not isinstance(parsed, dict):
        return ""
    return _field_text(parsed.get("canva_export_record_id"))


def _material_source_text(materials: list[dict[str, Any]]) -> str:
    parts = []
    for material in materials:
        fields = material.get("fields", {})
        for key in ("素材名称", "素材摘要", "核心观点", "关键证据", "临时文本"):
            value = _field_text(fields.get(key))
            if value:
                parts.append(f"{key}: {value}")
    return "\n".join(parts)


def _linked_record_ids(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        ids = []
        for item in value:
            if isinstance(item, str):
                ids.append(item)
            elif isinstance(item, dict):
                record_ids = item.get("record_ids")
                if isinstance(record_ids, list):
                    ids.extend(str(record_id) for record_id in record_ids)
                    continue
                record_id = item.get("record_id") or item.get("id") or item.get("text")
                if record_id:
                    ids.append(str(record_id))
        return ids
    if isinstance(value, dict):
        record_id = value.get("record_id") or value.get("id") or value.get("text")
        return [str(record_id)] if record_id else []
    return []


def _field_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return ", ".join(filter(None, (_field_text(item) for item in value)))
    if isinstance(value, dict):
        for key in ("text", "name", "link", "url"):
            if key in value:
                return _field_text(value[key])
        if "value" in value:
            return _field_text(value["value"])
    return str(value)


def _find_record(
    client: FeishuBaseClient, table_id: str, record_id: str
) -> dict[str, Any]:
    for record in client.list_records(table_id):
        if record.get("record_id") == record_id or record.get("id") == record_id:
            return record
    raise ValueError(f"Record not found: table_id={table_id}, record_id={record_id}")


def _find_topic_by_dedupe_key(
    client: FeishuBaseClient, mapping: FeishuMapping, dedupe_key: str
) -> dict[str, Any] | None:
    for topic in client.list_records(mapping.topics.table_id):
        current = _field_text(topic.get("fields", {}).get(mapping.topics.fields["dedupe_key"]))
        if current == dedupe_key:
            return topic
    return None


def _task_id(topic_record_id: str) -> str:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{timestamp}_{topic_record_id}"


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# Keep these definitions at the end so they override older mojibake-safe helpers.
def _material_is_adopted_for_topics(
    mapping: FeishuMapping, material_fields: dict[str, Any]
) -> bool:
    adoption_field = mapping.materials.fields.get("adoption_status")
    if not adoption_field:
        return True
    adoption = _field_text(material_fields.get(adoption_field))
    # Uploaded/internal materials have no adoption field value and should keep flowing.
    if not adoption:
        return True
    return adoption == "采用"


def _material_needs_topic_generation(
    mapping: FeishuMapping, material_fields: dict[str, Any]
) -> bool:
    field_name = mapping.materials.fields.get("topic_generation_status")
    if not field_name:
        return True
    status = _field_text(material_fields.get(field_name))
    if not status:
        return True
    allowed = {
        mapping.materials.status_values.get("topic_pending", "待生成"),
        mapping.materials.status_values.get("topic_failed", "生成失败"),
    }
    return status in allowed


def _mark_material_topic_generation(
    mapping: FeishuMapping,
    client: FeishuBaseClient,
    material_record_id: str,
    status_key: str,
    generated_at: bool = False,
    error: str = "",
) -> None:
    status_field = mapping.materials.fields.get("topic_generation_status")
    if not status_field:
        return
    fields = {
        status_field: mapping.materials.status_values.get(status_key, status_key),
    }
    if generated_at:
        generated_field = mapping.materials.fields.get("topic_generated_at")
        if generated_field:
            fields[generated_field] = datetime.now().isoformat(timespec="seconds")
    if error:
        fields[mapping.materials.fields["error"]] = error
    elif mapping.materials.fields.get("error"):
        fields[mapping.materials.fields["error"]] = ""
    client.update_record(mapping.materials.table_id, material_record_id, fields)


def _with_topic_generation_status(
    mapping: FeishuMapping,
    fields: dict[str, Any],
    status_key: str,
) -> dict[str, Any]:
    status_field = mapping.materials.fields.get("topic_generation_status")
    if status_field:
        fields[status_field] = mapping.materials.status_values.get(status_key, status_key)
    return fields
