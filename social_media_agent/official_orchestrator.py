from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from social_media_agent.config import Settings
from social_media_agent.integrations.feishu import FeishuBaseClient
from social_media_agent.llm import ModelClient
from social_media_agent.mapping import FeishuMapping
from social_media_agent.skill_runner import SkillRunner
from social_media_agent.workflow import (
    FeishuWriteResult,
    MaterialParseResult,
    TopicCandidateBatchResult,
    create_candidate_topic_from_material,
    parse_material_to_feishu,
    write_topic_to_feishu,
)


@dataclass(frozen=True)
class OfficialPipelinePlan:
    target_kind: str
    record_id: str
    action: str
    reason: str
    result_ids: tuple[str, ...] = ()
    executed: bool = False


def plan_official_material_next(
    client: FeishuBaseClient,
    mapping: FeishuMapping,
    material_record_id: str,
) -> OfficialPipelinePlan:
    material = client.get_record(mapping.materials.table_id, material_record_id)
    fields = material.get("fields", {})
    parse_status = _field_text(fields.get(mapping.materials.fields["parse_status"]))
    status_values = mapping.materials.status_values

    if parse_status in {status_values["pending"], status_values["failed"]}:
        return OfficialPipelinePlan(
            target_kind="material",
            record_id=material_record_id,
            action="parse-material",
            reason="Material is waiting for text extraction or retry.",
        )

    if parse_status != status_values["parsed"]:
        return OfficialPipelinePlan(
            target_kind="material",
            record_id=material_record_id,
            action="wait",
            reason=f"Material parse status is {parse_status or '<empty>'}.",
        )

    if not _material_is_adopted(mapping, fields):
        return OfficialPipelinePlan(
            target_kind="material",
            record_id=material_record_id,
            action="wait",
            reason="Material is parsed but not adopted for topic generation.",
        )

    if _material_needs_topic_generation(mapping, fields):
        return OfficialPipelinePlan(
            target_kind="material",
            record_id=material_record_id,
            action="create-candidates",
            reason="Material is parsed/adopted and needs candidate topics.",
        )

    return OfficialPipelinePlan(
        target_kind="material",
        record_id=material_record_id,
        action="wait",
        reason="Material has already generated candidate topics or is not ready.",
    )


def plan_official_topic_next(
    client: FeishuBaseClient,
    mapping: FeishuMapping,
    topic_record_id: str,
) -> OfficialPipelinePlan:
    topic = client.get_record(mapping.topics.table_id, topic_record_id)
    status = _field_text(topic.get("fields", {}).get(mapping.topics.fields["status"]))
    status_values = mapping.topics.status_values
    if status in {status_values["confirmed"], status_values["failed"]}:
        return OfficialPipelinePlan(
            target_kind="topic",
            record_id=topic_record_id,
            action="write-topic",
            reason="Topic is confirmed for Canva export or retry.",
        )
    return OfficialPipelinePlan(
        target_kind="topic",
        record_id=topic_record_id,
        action="wait",
        reason=f"Topic status is {status or '<empty>'}.",
    )


def run_official_material_next(
    client: FeishuBaseClient,
    mapping: FeishuMapping,
    settings: Settings,
    material_record_id: str,
    *,
    dry_run: bool = False,
) -> OfficialPipelinePlan:
    plan = plan_official_material_next(client, mapping, material_record_id)
    if dry_run or plan.action == "wait":
        return plan
    if plan.action == "parse-material":
        result: MaterialParseResult = parse_material_to_feishu(
            client, mapping, material_record_id
        )
        return _executed(plan, (result.material_record_id,))
    if plan.action == "create-candidates":
        result: TopicCandidateBatchResult = create_candidate_topic_from_material(
            client=client,
            mapping=mapping,
            material_record_id=material_record_id,
            skill_runner=SkillRunner(ModelClient.from_settings(settings)),
        )
        return _executed(
            plan,
            tuple(candidate.topic_record_id for candidate in result.candidates),
        )
    return plan


def run_official_topic_next(
    client: FeishuBaseClient,
    mapping: FeishuMapping,
    settings: Settings,
    topic_record_id: str,
    *,
    dry_run: bool = False,
) -> OfficialPipelinePlan:
    plan = plan_official_topic_next(client, mapping, topic_record_id)
    if dry_run or plan.action == "wait":
        return plan
    if plan.action == "write-topic":
        result: FeishuWriteResult = write_topic_to_feishu(
            client=client,
            mapping=mapping,
            topic_record_id=topic_record_id,
            skill_runner=SkillRunner(ModelClient.from_settings(settings)),
        )
        return _executed(plan, (result.export_record_id,))
    return plan


def _executed(
    plan: OfficialPipelinePlan, result_ids: tuple[str, ...]
) -> OfficialPipelinePlan:
    return OfficialPipelinePlan(
        target_kind=plan.target_kind,
        record_id=plan.record_id,
        action=plan.action,
        reason=plan.reason,
        result_ids=result_ids,
        executed=True,
    )


def _material_is_adopted(mapping: FeishuMapping, fields: dict[str, Any]) -> bool:
    adoption_field = mapping.materials.fields.get("adoption_status")
    if not adoption_field:
        return True
    adoption = _field_text(fields.get(adoption_field))
    return not adoption or adoption == "采用"


def _material_needs_topic_generation(
    mapping: FeishuMapping, fields: dict[str, Any]
) -> bool:
    field_name = mapping.materials.fields.get("topic_generation_status")
    if not field_name:
        return True
    status = _field_text(fields.get(field_name))
    if not status:
        return True
    return status in {
        mapping.materials.status_values.get("topic_pending", "待生成"),
        mapping.materials.status_values.get("topic_failed", "生成失败"),
    }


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
