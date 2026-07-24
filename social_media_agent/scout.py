from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from social_media_agent.config import CompanyProfile
from social_media_agent.integrations.feishu import FeishuBaseClient
from social_media_agent.last30days_adapter import compact_evidence, run_last30days
from social_media_agent.mapping import FeishuMapping
from social_media_agent.skill_runner import SkillRunner


@dataclass(frozen=True)
class ScoutResult:
    material_record_ids: list[str]
    scout_queries: list[str]
    skipped_duplicates: int = 0


def scout_materials_to_feishu(
    client: FeishuBaseClient,
    mapping: FeishuMapping,
    skill_runner: SkillRunner,
    brief: str | None = None,
    max_materials: int = 3,
    source: str = "last30days",
    company_profile: CompanyProfile | None = None,
    max_queries: int = 4,
) -> ScoutResult:
    if source != "last30days":
        raise ValueError("Only last30days source is currently enabled.")
    profile = company_profile or CompanyProfile.load()
    queries = build_scout_queries(profile, brief=brief, max_queries=max_queries)
    if not queries:
        raise ValueError("No scout queries were generated from company profile.")

    reports = []
    evidence_items = []
    for query in queries:
        last30days = run_last30days(query)
        reports.append(
            {
                "query": query,
                "topic": last30days.report.get("topic"),
                "range": last30days.report.get("range"),
                "generated_at": last30days.report.get("generated_at"),
                "item_count": len(last30days.items),
            }
        )
        for item in compact_evidence(last30days.items):
            item["scout_keyword"] = query
            evidence_items.append(item)

    evidence_items = _dedupe_evidence(evidence_items)
    if not evidence_items:
        raise ValueError("last30days returned no source items; no material was created.")

    payload = {
        "brief": brief or "自动发现与MindSight业务相关的近期消费者洞察素材",
        "company_profile": profile.to_payload(),
        "brand_voice": {
            "name": profile.company_name,
            "positioning": profile.positioning,
            "preferred_angles": profile.scout_lenses,
        },
        "source_preferences": ["last30days-skill-cn"],
        "scout_queries": queries,
        "last30days_reports": reports,
        "last30days_report": {
            "topic": brief or profile.positioning,
            "range": "last30days",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "items": evidence_items,
        },
        "recent_topics": _recent_topic_titles(client, mapping),
        "max_materials": max_materials,
    }
    result = skill_runner.run_material_scout(payload)
    existing_keys = _existing_material_keys(client, mapping)
    records = []
    skipped_duplicates = 0
    for material in result.get("materials") or []:
        if len(records) >= max_materials:
            break
        material = _sanitize_unverified_material(material)
        key = _material_key(material)
        if key and key in existing_keys:
            skipped_duplicates += 1
            continue
        fields = _material_fields(mapping, material)
        created = client.create_record(mapping.materials.table_id, fields)
        records.append(str(created.get("record_id") or created.get("id")))
        if key:
            existing_keys.add(key)
    return ScoutResult(
        material_record_ids=records,
        scout_queries=queries,
        skipped_duplicates=skipped_duplicates,
    )


def build_scout_queries(
    profile: CompanyProfile,
    brief: str | None = None,
    max_queries: int = 4,
) -> list[str]:
    seeds = []
    if brief and brief.strip():
        seeds.append(brief.strip())
    seeds.extend(profile.default_scout_themes)

    queries = []
    for seed in seeds:
        queries.append(seed)
        if len(queries) >= max_queries:
            return _unique_texts(queries)

    if queries:
        return _unique_texts(queries)

    fallback_pairs = [
        ("消费者洞察", "AI调研"),
        ("品牌创新", "消费者需求"),
        ("产品创新", "品类趋势"),
        ("小红书", "消费趋势"),
        ("年轻人", "消费场景"),
        ("用户研究", "数字日记"),
    ]
    for left, right in fallback_pairs:
        query = f"{left} {right}"
        if query not in queries:
            queries.append(query)
        if len(queries) >= max_queries:
            break
    return _unique_texts(queries)


def _recent_topic_titles(
    client: FeishuBaseClient, mapping: FeishuMapping, limit: int = 30
) -> list[str]:
    rows = client.list_records(mapping.topics.table_id)
    titles = [
        _field_text(row.get("fields", {}).get(mapping.topics.fields["title"]))
        for row in rows
    ]
    return [title for title in titles if title][-limit:]


def _existing_material_keys(client: FeishuBaseClient, mapping: FeishuMapping) -> set[str]:
    source_url_field = mapping.materials.fields.get("source_url")
    source_platform_field = mapping.materials.fields.get("source_platform")
    name_field = mapping.materials.fields["name"]
    keys = set()
    for row in client.list_records(mapping.materials.table_id):
        fields = row.get("fields", {})
        url = _field_text(fields.get(source_url_field)) if source_url_field else ""
        if url:
            keys.add(f"url:{url.strip().lower()}")
            continue
        platform = (
            _field_text(fields.get(source_platform_field)) if source_platform_field else ""
        )
        name = _field_text(fields.get(name_field))
        if platform and name:
            keys.add(f"title:{platform.strip().lower()}:{_normalize_title(name)}")
    return keys


def _material_fields(mapping: FeishuMapping, material: dict[str, Any]) -> dict[str, Any]:
    fields = {
        mapping.materials.fields["name"]: _field_text(material.get("material_name")),
        mapping.materials.fields["type"]: "AI搜索素材",
        mapping.materials.fields["parse_status"]: mapping.materials.status_values["parsed"],
        mapping.materials.fields["summary"]: _field_text(material.get("summary")),
        mapping.materials.fields["core_points"]: "\n".join(
            _as_text_list(material.get("core_points"))
        ),
        mapping.materials.fields["evidence"]: "\n".join(
            _as_text_list(material.get("evidence"))
        ),
        mapping.materials.fields["temporary_text"]: _temporary_text(material),
        mapping.materials.fields["error"]: "",
    }
    discovery_map = {
        "source_platform": "source_platform",
        "source_url": "source_url",
        "scout_keyword": "scout_keyword",
        "heat_metric": "heat_metric",
        "collected_at": "collected_at",
        "adoption_status": "adoption_status",
        "recommendation_reason": "why_it_fits_mindsight",
        "suitable_column": "suitable_column",
        "risk_notes": "risk_notes",
        "quality_score": "quality_score",
    }
    for key, material_key in discovery_map.items():
        field_name = mapping.materials.fields.get(key)
        if field_name:
            if key == "risk_notes":
                fields[field_name] = "\n".join(_as_text_list(material.get(material_key)))
            else:
                fields[field_name] = _field_text(material.get(material_key))
    if mapping.materials.fields.get("adoption_status"):
        fields[mapping.materials.fields["adoption_status"]] = "待采用"
    return fields


def _sanitize_unverified_material(material: dict[str, Any]) -> dict[str, Any]:
    sanitized = dict(material)
    has_source = all(
        _field_text(sanitized.get(key))
        for key in ("source_platform", "source_url", "collected_at")
    )
    if sanitized.get("needs_source_verification") is False and has_source:
        return sanitized
    sanitized["needs_source_verification"] = True
    if not has_source:
        sanitized["source_url"] = ""
    if not _field_text(sanitized.get("heat_metric")):
        sanitized["heat_metric"] = "待核验"
    if not _field_text(sanitized.get("collected_at")):
        sanitized["collected_at"] = datetime.now(timezone.utc).date().isoformat()
    evidence = _as_text_list(sanitized.get("evidence"))
    sanitized["evidence"] = [
        item for item in evidence if not _looks_like_unverified_metric(item)
    ] or ["来源信息不足，需要人工核验原始链接、发布时间与热度。"]
    risk_notes = _as_text_list(sanitized.get("risk_notes"))
    if not has_source:
        risk_notes.append("缺少完整来源链接、平台或日期，进入选题前需要人工核验。")
    sanitized["risk_notes"] = risk_notes
    return sanitized


def _looks_like_unverified_metric(text: str) -> bool:
    markers = ("万", "亿", "热度", "笔记量", "阅读", "点赞", "互动")
    return any(marker in text for marker in markers)


def _temporary_text(material: dict[str, Any]) -> str:
    payload = {
        "material_name": material.get("material_name"),
        "source_platform": material.get("source_platform"),
        "source_url": material.get("source_url"),
        "scout_keyword": material.get("scout_keyword"),
        "heat_metric": material.get("heat_metric"),
        "collected_at": material.get("collected_at")
        or datetime.now().date().isoformat(),
        "summary": material.get("summary"),
        "core_points": material.get("core_points"),
        "evidence": material.get("evidence"),
        "why_it_fits_mindsight": material.get("why_it_fits_mindsight"),
        "suitable_column": material.get("suitable_column"),
        "quality_score": material.get("quality_score"),
        "needs_source_verification": material.get("needs_source_verification"),
        "risk_notes": material.get("risk_notes"),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _dedupe_evidence(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = set()
    deduped = []
    for item in items:
        key = _evidence_key(item)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def _evidence_key(item: dict[str, Any]) -> str:
    url = _field_text(item.get("url")).strip().lower()
    if url:
        return f"url:{url}"
    platform = _field_text(item.get("source_platform")).strip().lower()
    title = _normalize_title(_field_text(item.get("title")))
    return f"title:{platform}:{title}"


def _material_key(material: dict[str, Any]) -> str:
    url = _field_text(material.get("source_url")).strip().lower()
    if url:
        return f"url:{url}"
    platform = _field_text(material.get("source_platform")).strip().lower()
    title = _normalize_title(_field_text(material.get("material_name")))
    if platform and title:
        return f"title:{platform}:{title}"
    return ""


def _normalize_title(text: str) -> str:
    return "".join(text.lower().split())


def _unique_texts(values: list[str]) -> list[str]:
    seen = set()
    result = []
    for value in values:
        text = value.strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
    return result


def _as_text_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [_field_text(item) for item in value if _field_text(item)]
    text = _field_text(value)
    return [text] if text else []


def _field_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    return json.dumps(value, ensure_ascii=False)
