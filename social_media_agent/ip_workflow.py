from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from social_media_agent.config import Settings
from social_media_agent.integrations.feishu import FeishuApiError, FeishuAuthClient, FeishuBaseClient
from social_media_agent.ip_mapping import IPMapping
from social_media_agent.llm import ModelClient
from social_media_agent.skill_runner import SkillRunner


IP_CACHE_DIR = Path("data/ip_cache")


@dataclass(frozen=True)
class IPSeedResult:
    material_record_id: str
    seed_ids: list[str]
    preview: dict[str, Any] | None = None
    skipped: bool = False


@dataclass(frozen=True)
class IPScriptResult:
    seed_record_id: str
    script_ids: list[str]
    preview: dict[str, Any] | None = None
    skipped: bool = False


@dataclass(frozen=True)
class IPBriefResult:
    script_record_id: str
    page_ids: list[str]
    preview: list[dict[str, Any]] | None = None
    skipped: bool = False


@dataclass(frozen=True)
class IPPackagingResult:
    script_record_id: str
    publish_ids: list[str]
    preview: dict[str, Any] | None = None
    skipped: bool = False


def build_ip_feishu_client(settings: Settings, mapping: IPMapping) -> FeishuBaseClient:
    token = FeishuAuthClient(
        app_id=settings.feishu_app_id,
        app_secret=settings.feishu_app_secret,
        api_base_url=settings.feishu_api_base_url,
    ).get_tenant_access_token()
    return FeishuBaseClient(
        app_token=mapping.app_token,
        tenant_access_token=token,
        api_base_url=settings.feishu_api_base_url,
    )


def scan_ip_story_materials(
    client: FeishuBaseClient, mapping: IPMapping, limit: int = 10
) -> list[dict[str, Any]]:
    records = client.list_records(mapping.story_materials.table_id)
    status_field = mapping.story_materials.fields["status"]
    pending = mapping.story_materials.status_values["pending_seed"]
    matches = [
        record
        for record in records
        if _field_text(record.get("fields", {}).get(status_field)) == pending
    ]
    return matches[:limit]


def scan_ip_story_seeds(
    client: FeishuBaseClient, mapping: IPMapping, limit: int = 10
) -> list[dict[str, Any]]:
    records = client.list_records(mapping.story_seeds.table_id)
    status_field = mapping.story_seeds.fields["status"]
    confirmed = mapping.story_seeds.status_values["confirmed_for_script"]
    matches = [
        record
        for record in records
        if _field_text(record.get("fields", {}).get(status_field)) == confirmed
    ]
    return matches[:limit]


def create_ip_story_seeds(
    client: FeishuBaseClient,
    mapping: IPMapping,
    material_record_id: str,
    skill_runner: SkillRunner,
    dry_run: bool = False,
    update_seed_record_id: str | None = None,
) -> IPSeedResult:
    material = _find_record(client, mapping.story_materials.table_id, material_record_id)
    payload = _ip_seed_payload(client, mapping, material)
    result = skill_runner.run_ip_story_seed(payload)
    seed = result.get("story_seed") or {}
    if not isinstance(seed, dict) or not seed:
        return IPSeedResult(material_record_id=material_record_id, seed_ids=[], skipped=True)

    row = _story_seed_fields(mapping, material, seed, result)
    if dry_run:
        seed_ids = [update_seed_record_id or str(row.get(mapping.story_seeds.fields["seed_id"]))]
        preview = row
    elif update_seed_record_id:
        client.update_record(mapping.story_seeds.table_id, update_seed_record_id, row)
        _write_record_cache(mapping.story_seeds.table_id, update_seed_record_id, row)
        seed_ids = [update_seed_record_id]
        preview = None
    else:
        created = client.create_record(mapping.story_seeds.table_id, row)
        seed_ids = [str(created.get("record_id") or created.get("id") or "")]
        preview = None
        client.update_record(
            mapping.story_materials.table_id,
            material_record_id,
            {
                mapping.story_materials.fields["status"]: mapping.story_materials.status_values[
                    "pending_seed_selection"
                ]
            },
        )

    return IPSeedResult(material_record_id=material_record_id, seed_ids=seed_ids, preview=preview)


def create_ip_comic_script(
    client: FeishuBaseClient,
    mapping: IPMapping,
    seed_record_id: str,
    skill_runner: SkillRunner,
    dry_run: bool = False,
) -> IPScriptResult:
    seed_record = _find_record(client, mapping.story_seeds.table_id, seed_record_id)
    payload = _ip_script_payload(client, mapping, seed_record)
    result = skill_runner.run_ip_comic_script(payload)
    if not result:
        return IPScriptResult(seed_record_id=seed_record_id, script_ids=[], skipped=True)

    row = _script_fields(mapping, seed_record, payload.get("source_material") or {}, result)
    if dry_run:
        script_ids = [str(row.get(mapping.scripts.fields["script_id"]))]
        preview = row
    else:
        created = client.create_record(mapping.scripts.table_id, row)
        script_ids = [str(created.get("record_id") or created.get("id") or "")]
        preview = None
        client.update_record(
            mapping.story_seeds.table_id,
            seed_record_id,
            {
                mapping.story_seeds.fields["status"]: mapping.story_seeds.status_values[
                    "pending_script_review"
                ]
            },
        )

    return IPScriptResult(seed_record_id=seed_record_id, script_ids=script_ids, preview=preview)


def create_ip_comic_brief(
    client: FeishuBaseClient,
    mapping: IPMapping,
    script_record_id: str,
    skill_runner: SkillRunner,
    dry_run: bool = False,
    force: bool = False,
) -> IPBriefResult:
    script_record = _find_record(client, mapping.scripts.table_id, script_record_id)
    synced_dialogue = sync_ip_script_dialogue_from_full_script(
        client,
        mapping,
        script_record_id,
        script_record,
        write=not dry_run,
    )
    if synced_dialogue and dry_run:
        script_record = dict(script_record)
        script_record["fields"] = dict(script_record.get("fields", {}))
        script_record["fields"][mapping.scripts.fields["dialogue_json"]] = json.dumps(
            synced_dialogue, ensure_ascii=False, indent=2
        )
    elif synced_dialogue:
        script_record = _find_record(client, mapping.scripts.table_id, script_record_id)
    script_fields = script_record.get("fields", {})
    parsed_pages = pages_from_full_script(
        _field_text(script_fields.get(mapping.scripts.fields["full_script"]))
    )
    cached_rows = [] if force or synced_dialogue else _read_brief_rows_cache(script_record_id)
    if cached_rows:
        rows = cached_rows
        result = {"pages": []}
    else:
        payload = _ip_brief_payload(client, mapping, script_record)
        result = _generate_ip_comic_brief_result(payload, skill_runner)
        pages = result.get("pages") or []
        if not isinstance(pages, list) or not pages:
            return IPBriefResult(script_record_id=script_record_id, page_ids=[], skipped=True)
        rows = [_comic_page_fields(mapping, script_record_id, page, result) for page in pages]
        _apply_full_script_page_text_overrides(mapping, rows, parsed_pages)
        _write_brief_rows_cache(script_record_id, rows)

    if not rows:
        return IPBriefResult(script_record_id=script_record_id, page_ids=[], skipped=True)

    if dry_run:
        return IPBriefResult(
            script_record_id=script_record_id,
            page_ids=[
                _field_text(row.get(mapping.comic_panels.fields["page_id"])) for row in rows
            ],
            preview=rows,
        )

    page_ids: list[str] = []
    existing = _existing_comic_page_ids(client, mapping, script_record_id)
    for row in rows:
        page_id = _field_text(row.get(mapping.comic_panels.fields["page_id"]))
        if page_id in existing:
            record_id = existing[page_id]
            if force:
                client.update_record(mapping.comic_panels.table_id, record_id, row)
            page_ids.append(record_id)
            continue
        created = client.create_record(mapping.comic_panels.table_id, row)
        page_ids.append(str(created.get("record_id") or created.get("id") or ""))

    script_update = {
        mapping.scripts.fields["status"]: mapping.scripts.status_values["pending_image_generation"],
    }
    if result.get("pages"):
        script_update[mapping.scripts.fields["brief_json"]] = _truncate(
            json.dumps(result, ensure_ascii=False, indent=2), 20000
        )
    client.update_record(mapping.scripts.table_id, script_record_id, script_update)
    return IPBriefResult(script_record_id=script_record_id, page_ids=page_ids)


def create_ip_xhs_packaging(
    client: FeishuBaseClient,
    mapping: IPMapping,
    script_record_id: str,
    skill_runner: SkillRunner,
    dry_run: bool = False,
    require_ready_pages: bool = True,
) -> IPPackagingResult:
    script_record = _find_record(client, mapping.scripts.table_id, script_record_id)
    all_page_records = _comic_page_records_for_script(
        client=client, mapping=mapping, script_record_id=script_record_id
    )
    if require_ready_pages:
        page_records = _ready_comic_page_records(mapping, all_page_records)
        if not page_records:
            raise ValueError(
                "No comic pages are ready for publishing. Mark every page for this "
                "script as ready_for_publish or rerun with --include-unready."
            )
        if len(page_records) != len(all_page_records):
            raise ValueError(
                "Comic packaging waits for the whole post, not individual pages. "
                f"Ready pages: {len(page_records)}/{len(all_page_records)} for script "
                f"{script_record_id}."
            )
    else:
        page_records = all_page_records

    if not page_records and require_ready_pages:
        raise ValueError(
            "No comic pages are ready for publishing. Mark pages ready_for_publish "
            "or rerun with --include-unready."
        )
    if not page_records:
        return IPPackagingResult(script_record_id=script_record_id, publish_ids=[], skipped=True)

    payload = _ip_packaging_payload(client, mapping, script_record, page_records)
    result = skill_runner.run_ip_xhs_packaging(payload)
    row = _xhs_publishing_fields(mapping, script_record, page_records, result)

    if dry_run:
        return IPPackagingResult(
            script_record_id=script_record_id,
            publish_ids=[_field_text(row.get(mapping.xhs_publishing.fields["publish_id"]))],
            preview=row,
        )

    existing = _existing_xhs_publish_ids(client, mapping, script_record_id)
    if existing:
        publish_id = existing[0]
        client.update_record(mapping.xhs_publishing.table_id, publish_id, row)
        return IPPackagingResult(script_record_id=script_record_id, publish_ids=[publish_id])

    created = client.create_record(mapping.xhs_publishing.table_id, row)
    publish_id = str(created.get("record_id") or created.get("id") or "")
    return IPPackagingResult(script_record_id=script_record_id, publish_ids=[publish_id])


def _generate_ip_comic_brief_result(
    payload: dict[str, Any], skill_runner: SkillRunner
) -> dict[str, Any]:
    page_count = _coerce_int(payload.get("page_count"), 10)
    page_batches = _page_batches(page_count, batch_size=3)
    result: dict[str, Any] = {}
    pages: list[dict[str, Any]] = []
    risk_notes: list[str] = []
    for batch in page_batches:
        batch_payload = dict(payload)
        batch_payload["page_numbers"] = batch
        batch_result = skill_runner.run_ip_comic_brief(batch_payload)
        if not result:
            result = {key: value for key, value in batch_result.items() if key != "pages"}
        batch_pages = batch_result.get("pages") or []
        if isinstance(batch_pages, list):
            pages.extend(page for page in batch_pages if isinstance(page, dict))
        risk_notes.extend(_as_text_list(batch_result.get("risk_notes")))

    result["pages"] = sorted(pages, key=lambda page: _coerce_int(page.get("page_number"), 0))
    result["risk_notes"] = _clean_brief_risk_notes(risk_notes)
    return result


def make_ip_skill_runner(settings: Settings) -> SkillRunner:
    return SkillRunner(model_client=ModelClient.from_settings(settings))


def sync_ip_script_dialogue_from_full_script(
    client: FeishuBaseClient,
    mapping: IPMapping,
    script_record_id: str,
    script_record: dict[str, Any] | None = None,
    write: bool = True,
) -> list[dict[str, str]]:
    record = script_record or _find_record(client, mapping.scripts.table_id, script_record_id)
    fields = record.get("fields", {})
    full_script = _field_text(fields.get(mapping.scripts.fields["full_script"]))
    dialogue = dialogue_from_full_script(full_script)
    if not dialogue:
        return []
    if not write:
        return dialogue
    client.update_record(
        mapping.scripts.table_id,
        script_record_id,
        {
            mapping.scripts.fields["dialogue_json"]: json.dumps(
                dialogue, ensure_ascii=False, indent=2
            )
        },
    )
    return dialogue


def dialogue_from_full_script(full_script: str) -> list[dict[str, str]]:
    dialogue: list[dict[str, str]] = []
    page_label = ""
    line_pattern = re.compile(r"^(?P<label>[^：:]{1,30})[：:](?P<line>.+)$")
    for raw_line in full_script.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("第") and "页" in line:
            page_label = line.split("｜", 1)[0].strip()
            continue
        match = line_pattern.match(line)
        if not match:
            continue
        label = match.group("label").strip()
        text = match.group("line").strip()
        if not text or label in {"场景", "画面", "标题"}:
            continue
        speaker = label
        note = ""
        note_match = re.match(r"^(?P<prefix>[^（）()]+)[（(](?P<note>[^）)]+)[）)]$", label)
        if note_match:
            prefix = note_match.group("prefix").strip()
            note = note_match.group("note").strip()
            speaker = note if prefix in {"独白", "旁白"} and note else prefix
            if prefix in {"独白", "旁白"}:
                note = prefix
        if not speaker or len(text) > 300:
            continue
        story_function = "从完整脚本同步的对白"
        if page_label:
            story_function = f"{page_label}从完整脚本同步的对白"
        if note:
            story_function += f"；原标注：{note}"
        dialogue.append(
            {
                "speaker": speaker,
                "line": text,
                "story_function": story_function,
            }
        )
    return dialogue


def pages_from_full_script(full_script: str) -> list[dict[str, Any]]:
    pages: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    body_lines: list[str] = []
    page_pattern = re.compile(r"^第(?P<number>\d+)页(?:[｜|](?P<title>.+))?$")
    for raw_line in full_script.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        header_line = line
        if header_line.startswith("\u3010") and header_line.endswith("\u3011"):
            header_line = header_line[1:-1].strip()
        match = page_pattern.match(header_line)
        if match:
            if current is not None:
                current["body"] = "\n".join(body_lines).strip()
                pages.append(current)
            current = {
                "page_number": int(match.group("number")),
                "page_role": (match.group("title") or "").strip(),
                "story_event": "",
                "visible_action": "",
                "main_text": "",
            }
            body_lines = []
            continue
        if current is None:
            continue
        body_lines.append(line)
        if line.startswith("画面：") or line.startswith("画面:"):
            current["visible_action"] = _after_label(line)
        elif line.startswith("场景：") or line.startswith("场景:"):
            scene = _after_label(line)
            current["story_event"] = scene
        else:
            dialogue_match = re.match(r"^[^：:]{1,30}[：:].+$", line)
            if dialogue_match:
                current["main_text"] = (
                    f"{current['main_text']}\n{line}".strip()
                    if current.get("main_text")
                    else line
                )
    if current is not None:
        current["body"] = "\n".join(body_lines).strip()
        pages.append(current)
    return pages


def _current_script_structure(raw_structure: Any, parsed_pages: list[dict[str, Any]]) -> dict[str, Any]:
    structure = _json_field(raw_structure, {})
    if not isinstance(structure, dict):
        structure = {}
    if parsed_pages:
        structure = dict(structure)
        structure["page_plan"] = parsed_pages
        structure["page_plan_source"] = "full_script"
    return structure


def _after_label(line: str) -> str:
    for separator in ("：", ":"):
        if separator in line:
            return line.split(separator, 1)[1].strip()
    return line.strip()


def _ip_seed_payload(
    client: FeishuBaseClient, mapping: IPMapping, material: dict[str, Any]
) -> dict[str, Any]:
    fields = material.get("fields", {})
    material_record_id = str(material.get("record_id") or material.get("id") or "")
    recent_stories = _recent_ip_story_titles(client, mapping)
    return {
        "material_record_id": material_record_id,
        "material_title": _material_display_id(mapping, material),
        "raw_story_material": _field_text(
            fields.get(mapping.story_materials.fields["raw_story_material"])
        ),
        "material_type": "complete_story_seed",
        "target_characters": _field_text(
            fields.get(mapping.story_materials.fields["target_characters"])
        ),
        "setting_notes": _field_text(fields.get(mapping.story_materials.fields["setting_notes"])),
        "emotion_keywords": "",
        "forbidden_content": "",
        "reference_links": "",
        "characters": _ip_character_payloads(client, mapping),
        "recent_stories": [story for story in recent_stories if story],
        "seed_goal": "Return exactly one complete story seed and classify the primary/secondary story structure.",
    }


def _ip_character_payloads(client: FeishuBaseClient, mapping: IPMapping) -> list[dict[str, Any]]:
    cache_path = IP_CACHE_DIR / "characters.json"
    try:
        characters = [
            payload
            for payload in (
                _character_payload(mapping, character)
                for character in client.list_records(mapping.characters.table_id)
            )
            if _field_text(payload.get("name")) or _field_text(payload.get("character_id"))
        ]
    except (TimeoutError, OSError, FeishuApiError):
        if cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))
        raise

    IP_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(characters, ensure_ascii=False, indent=2), encoding="utf-8")
    return characters


def _write_record_cache(table_id: str, record_id: str, fields: dict[str, Any]) -> None:
    cache_path = _record_cache_path(table_id, record_id)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(
        json.dumps({"record_id": record_id, "fields": fields}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _read_record_cache(table_id: str, record_id: str) -> dict[str, Any]:
    cache_path = _record_cache_path(table_id, record_id)
    if not cache_path.exists():
        return {}
    cached = json.loads(cache_path.read_text(encoding="utf-8"))
    return cached if isinstance(cached, dict) else {}


def _record_cache_path(table_id: str, record_id: str) -> Path:
    return IP_CACHE_DIR / "records" / table_id / f"{record_id}.json"


def _brief_rows_cache_path(script_record_id: str) -> Path:
    return IP_CACHE_DIR / "brief_rows" / f"{script_record_id}.json"


def _read_brief_rows_cache(script_record_id: str) -> list[dict[str, Any]]:
    cache_path = _brief_rows_cache_path(script_record_id)
    if not cache_path.exists():
        return []
    cached = json.loads(cache_path.read_text(encoding="utf-8"))
    return cached if isinstance(cached, list) else []


def _write_brief_rows_cache(script_record_id: str, rows: list[dict[str, Any]]) -> None:
    cache_path = _brief_rows_cache_path(script_record_id)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def _existing_comic_page_ids(
    client: FeishuBaseClient, mapping: IPMapping, script_record_id: str
) -> dict[str, str]:
    existing: dict[str, str] = {}
    try:
        records = client.list_records(mapping.comic_panels.table_id)
    except (TimeoutError, OSError, FeishuApiError):
        return existing
    for record in records:
        fields = record.get("fields", {})
        if _field_text(fields.get(mapping.comic_panels.fields["source_script"])) != script_record_id:
            continue
        page_id = _field_text(fields.get(mapping.comic_panels.fields["page_id"]))
        record_id = str(record.get("record_id") or record.get("id") or "")
        if page_id and record_id:
            existing[page_id] = record_id
    return existing


def _recent_ip_story_titles(client: FeishuBaseClient, mapping: IPMapping) -> list[str]:
    try:
        seeds = client.list_records(mapping.story_seeds.table_id)
    except (TimeoutError, OSError, FeishuApiError):
        return []
    return [
        title
        for title in (
            _field_text(seed.get("fields", {}).get(mapping.story_seeds.fields["seed_title"]))
            for seed in seeds[-30:]
        )
        if title
    ]


def _ip_script_payload(
    client: FeishuBaseClient, mapping: IPMapping, seed_record: dict[str, Any]
) -> dict[str, Any]:
    fields = seed_record.get("fields", {})
    seed_record_id = str(seed_record.get("record_id") or seed_record.get("id") or "")
    seed = _seed_payload_from_record(mapping, seed_record)
    material_record_id = _field_text(seed.get("source_material_record_id"))
    if not material_record_id:
        material_record_id = _extract_source_material_record_id(mapping, seed_record)
    source_material = {}
    if material_record_id:
        try:
            source_material = _material_payload(
                mapping, _find_record(client, mapping.story_materials.table_id, material_record_id)
            )
        except (FeishuApiError, TimeoutError, OSError):
            source_material = {}

    return {
        "seed_record_id": seed_record_id,
        "seed": seed or {key: _field_value(value) for key, value in fields.items()},
        "source_material": source_material,
        "characters": _ip_character_payloads(client, mapping),
        "world_notes": "IP workplace comic from a recent graduate entering an AI product insight startup.",
        "tone_notes": "Preserve every meaningful source beat and character-building detail; warm, specific, restrained, lightly humorous.",
        "page_range": "9-12",
        "platform": "xiaohongshu",
        "review_notes": _field_text(fields.get(mapping.story_seeds.fields["notes"])),
    }


def _ip_brief_payload(
    client: FeishuBaseClient, mapping: IPMapping, script_record: dict[str, Any]
) -> dict[str, Any]:
    fields = script_record.get("fields", {})
    script_record_id = str(script_record.get("record_id") or script_record.get("id") or "")
    full_script = _field_text(fields.get(mapping.scripts.fields["full_script"]))
    parsed_pages = pages_from_full_script(full_script)
    script = {
        "script_id": _field_text(fields.get(mapping.scripts.fields["script_id"])),
        "script_title": _field_text(fields.get(mapping.scripts.fields["script_title"])),
        "logline": _field_text(fields.get(mapping.scripts.fields["logline"])),
        "story_summary": _field_text(fields.get(mapping.scripts.fields["story_summary"])),
        "characters": _json_field(fields.get(mapping.scripts.fields["characters_json"]), []),
        "structure": _current_script_structure(
            fields.get(mapping.scripts.fields["structure_json"]), parsed_pages
        ),
        "full_script": full_script,
        "dialogue": _json_field(fields.get(mapping.scripts.fields["dialogue_json"]), []),
        "recommended_pages": _field_text(fields.get(mapping.scripts.fields["recommended_pages"])),
        "review_notes": _field_text(fields.get(mapping.scripts.fields["review_notes"])),
        "current_page_plan": parsed_pages,
    }
    return {
        "script_record_id": script_record_id,
        "script": script,
        "characters": _ip_character_payloads(client, mapping),
        "style_reference": (
            "黑白钢笔随手线描，线条松弛轻盈、略有断续；自然主义角色草图，"
            "简约童书线稿，留白很多。动物拟人化但不萌化过度；表情安静克制。"
        ),
        "image_model_notes": (
            "Downstream image model is gpt-image-2 through an OpenAI-compatible API. "
            "Use Feishu full-body character attachments as direct identity references. "
            "The uploaded full-body reference for each visible character is the identity source of truth. "
            "Render only short provided Chinese comic text directly in the image when requested."
        ),
        "page_count": _field_text(fields.get(mapping.scripts.fields["recommended_pages"])) or "10",
        "panel_count_per_page": 2,
        "format": "xiaohongshu_image_post",
    }


def _ip_packaging_payload(
    client: FeishuBaseClient,
    mapping: IPMapping,
    script_record: dict[str, Any],
    page_records: list[dict[str, Any]],
) -> dict[str, Any]:
    fields = script_record.get("fields", {})
    return {
        "script": {
            "record_id": str(script_record.get("record_id") or script_record.get("id") or ""),
            "script_id": _field_text(fields.get(mapping.scripts.fields["script_id"])),
            "script_title": _field_text(fields.get(mapping.scripts.fields["script_title"])),
            "logline": _field_text(fields.get(mapping.scripts.fields["logline"])),
            "story_summary": _field_text(fields.get(mapping.scripts.fields["story_summary"])),
            "characters": _json_field(fields.get(mapping.scripts.fields["characters_json"]), []),
            "structure": _json_field(fields.get(mapping.scripts.fields["structure_json"]), {}),
            "full_script": _field_text(fields.get(mapping.scripts.fields["full_script"])),
            "dialogue": _json_field(fields.get(mapping.scripts.fields["dialogue_json"]), []),
            "recommended_pages": _field_text(
                fields.get(mapping.scripts.fields["recommended_pages"])
            ),
            "review_notes": _field_text(fields.get(mapping.scripts.fields["review_notes"])),
        },
        "comic_pages": [_comic_page_payload(mapping, record) for record in page_records],
        "characters": _ip_character_payloads(client, mapping),
        "target_audience": "Xiaohongshu readers who like soft workplace comics, AI/product startup stories, and character-driven daily moments.",
        "publishing_goal": "Help a human editor publish one complete IP comic post with clear title options, concise human-feeling post body, hashtags, and review notes.",
        "forbidden_words": [],
        "recent_titles": _recent_xhs_titles(client, mapping),
    }


def _seed_payload_from_record(mapping: IPMapping, seed_record: dict[str, Any]) -> dict[str, Any]:
    fields = seed_record.get("fields", {})
    notes = _field_text(fields.get(mapping.story_seeds.fields["notes"]))
    embedded = _extract_seed_json(notes)
    if embedded:
        seed = embedded.get("seed") if isinstance(embedded.get("seed"), dict) else {}
        material_update = embedded.get("material_update") if isinstance(embedded.get("material_update"), dict) else {}
        if material_update:
            seed["material_update"] = material_update
            seed["source_material_record_id"] = _field_text(embedded.get("source_material_record_id"))
        return seed
    return {
        "seed_title": _field_text(fields.get(mapping.story_seeds.fields["seed_title"])),
        "core_character": _field_text(fields.get(mapping.story_seeds.fields["core_character"])),
        "involved_characters": _as_text_list(fields.get(mapping.story_seeds.fields["characters"])),
        "primary_structure": _field_text(fields.get(mapping.story_seeds.fields["primary_structure"])),
        "secondary_structure": _field_text(fields.get(mapping.story_seeds.fields["secondary_structure"])),
        "has_ai": _field_text(fields.get(mapping.story_seeds.fields["has_ai"])),
        "what_happened": _field_text(fields.get(mapping.story_seeds.fields["what_happened"])),
        "core_conflict": _field_text(fields.get(mapping.story_seeds.fields["core_conflict"])),
        "twist": _field_text(fields.get(mapping.story_seeds.fields["twist"])),
        "message": _field_text(fields.get(mapping.story_seeds.fields["message"])),
        "conclusion": _field_text(fields.get(mapping.story_seeds.fields["conclusion"])),
        "opening_style": _field_text(fields.get(mapping.story_seeds.fields["opening_style"])),
        "ending_style": _field_text(fields.get(mapping.story_seeds.fields["ending_style"])),
        "emotional_tone": _field_text(fields.get(mapping.story_seeds.fields["emotional_tone"])),
        "source_evidence": _field_text(fields.get(mapping.story_seeds.fields["source_evidence"])),
    }


def _extract_seed_json(notes: str) -> dict[str, Any]:
    marker = "seed_json:"
    if marker not in notes:
        return {}
    raw = notes.split(marker, 1)[1].strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return {}
    try:
        parsed = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _extract_source_material_record_id(mapping: IPMapping, seed_record: dict[str, Any]) -> str:
    embedded = _extract_seed_json(_field_text(seed_record.get("fields", {}).get(mapping.story_seeds.fields["notes"])))
    return _field_text(embedded.get("source_material_record_id"))


def _material_payload(mapping: IPMapping, material: dict[str, Any]) -> dict[str, Any]:
    fields = material.get("fields", {})
    return {
        "record_id": str(material.get("record_id") or material.get("id") or ""),
        "material_id": _field_text(fields.get(mapping.story_materials.fields["material_id"])),
        "raw_story_material": _field_text(
            fields.get(mapping.story_materials.fields["raw_story_material"])
        ),
        "target_characters": _field_text(
            fields.get(mapping.story_materials.fields["target_characters"])
        ),
        "setting_notes": _field_text(fields.get(mapping.story_materials.fields["setting_notes"])),
        "status": _field_text(fields.get(mapping.story_materials.fields["status"])),
    }


def _script_fields(
    mapping: IPMapping,
    seed_record: dict[str, Any],
    source_material: dict[str, Any],
    script: dict[str, Any],
) -> dict[str, Any]:
    seed_record_id = str(seed_record.get("record_id") or seed_record.get("id") or "")
    source_material_id = _field_text(source_material.get("record_id"))
    script_id = f"{_field_text(seed_record.get('fields', {}).get(mapping.story_seeds.fields['seed_id'])) or seed_record_id}-S"
    fields: dict[str, Any] = {
        mapping.scripts.fields["script_id"]: script_id,
        mapping.scripts.fields["script_title"]: _truncate(
            _clean_model_text(_field_text(script.get("script_title"))) or "脚本", 120
        ),
        mapping.scripts.fields["source_seed"]: seed_record_id,
        mapping.scripts.fields["source_material"]: source_material_id,
        mapping.scripts.fields["logline"]: _clean_model_text(_field_text(script.get("logline"))),
        mapping.scripts.fields["story_summary"]: _clean_model_text(
            _field_text(script.get("story_summary"))
        ),
        mapping.scripts.fields["characters_json"]: _truncate(
            json.dumps(script.get("characters") or [], ensure_ascii=False, indent=2),
            12000,
        ),
        mapping.scripts.fields["structure_json"]: _truncate(
            json.dumps(
                {
                    "structure": script.get("structure") or [],
                    "dramatic_plan": script.get("dramatic_plan") or {},
                    "page_plan": script.get("page_plan") or [],
                    "source_coverage": script.get("source_coverage") or [],
                },
                ensure_ascii=False,
                indent=2,
            ),
            12000,
        ),
        mapping.scripts.fields["full_script"]: _truncate(
            _clean_model_text(_field_text(script.get("full_script"))), 20000
        ),
        mapping.scripts.fields["dialogue_json"]: _truncate(
            json.dumps(script.get("dialogue_draft") or [], ensure_ascii=False, indent=2),
            12000,
        ),
        mapping.scripts.fields["recommended_pages"]: _field_text(script.get("recommended_pages")),
        mapping.scripts.fields["status"]: mapping.scripts.status_values["pending_script_review"],
        mapping.scripts.fields["error"]: "\n".join(_as_text_list(script.get("risk_notes"))),
    }
    return {key: value for key, value in fields.items() if value not in ("", None)}


def _comic_page_fields(
    mapping: IPMapping,
    script_record_id: str,
    page: dict[str, Any],
    brief: dict[str, Any],
) -> dict[str, Any]:
    panels = page.get("panels") if isinstance(page.get("panels"), list) else []
    panel_1 = panels[0] if len(panels) >= 1 and isinstance(panels[0], dict) else {}
    panel_2 = panels[1] if len(panels) >= 2 and isinstance(panels[1], dict) else {}
    page_number = _field_text(page.get("page_number"))
    page_suffix = page_number.zfill(2) if page_number.isdigit() else page_number
    page_id = f"{script_record_id}-P{page_suffix}"
    fields: dict[str, Any] = {
        mapping.comic_panels.fields["page_id"]: page_id,
        mapping.comic_panels.fields["source_script"]: script_record_id,
        mapping.comic_panels.fields["page_number"]: page_number,
        mapping.comic_panels.fields["page_purpose"]: _field_text(page.get("page_purpose")),
        mapping.comic_panels.fields["page_text"]: _field_text(page.get("page_text")),
        mapping.comic_panels.fields["panel_1_description"]: _panel_description(panel_1),
        mapping.comic_panels.fields["panel_1_prompt"]: _field_text(panel_1.get("image_prompt")),
        mapping.comic_panels.fields["panel_1_negative_prompt"]: _field_text(
            panel_1.get("negative_prompt")
        ),
        mapping.comic_panels.fields["panel_2_description"]: _panel_description(panel_2),
        mapping.comic_panels.fields["panel_2_prompt"]: _field_text(panel_2.get("image_prompt")),
        mapping.comic_panels.fields["panel_2_negative_prompt"]: _field_text(
            panel_2.get("negative_prompt")
        ),
        mapping.comic_panels.fields["dialogue_or_caption"]: _truncate(
            "\n".join(
                text
                for text in [
                    _field_text(panel_1.get("dialogue_or_caption")),
                    _field_text(panel_2.get("dialogue_or_caption")),
                ]
                if text
            ),
            4000,
        ),
        mapping.comic_panels.fields["layout_notes"]: _field_text(page.get("layout_notes")),
        mapping.comic_panels.fields["character_consistency"]: _truncate(
            "\n".join(_as_text_list(brief.get("character_consistency"))), 4000
        ),
        mapping.comic_panels.fields["image_generation_model"]: "gpt-image-2",
        mapping.comic_panels.fields["status"]: mapping.comic_panels.status_values[
            "pending_image_generation"
        ],
        mapping.comic_panels.fields["error"]: "\n".join(_as_text_list(brief.get("risk_notes"))),
    }
    if page_prompt_field := mapping.comic_panels.fields.get("page_prompt"):
        fields[page_prompt_field] = _page_generation_prompt(page, panel_1, panel_2)
    if page_negative_prompt_field := mapping.comic_panels.fields.get("page_negative_prompt"):
        fields[page_negative_prompt_field] = _page_negative_prompt(panel_1, panel_2)
    return {key: value for key, value in fields.items() if value not in ("", None)}


def _apply_full_script_page_text_overrides(
    mapping: IPMapping,
    rows: list[dict[str, Any]],
    parsed_pages: list[dict[str, Any]],
) -> None:
    if not parsed_pages:
        return
    text_by_page = {
        str(page.get("page_number")): _renderable_dialogue_text(page.get("main_text"))
        for page in parsed_pages
    }
    page_number_field = mapping.comic_panels.fields["page_number"]
    page_text_field = mapping.comic_panels.fields["page_text"]
    dialogue_field = mapping.comic_panels.fields["dialogue_or_caption"]
    for row in rows:
        page_number = _field_text(row.get(page_number_field))
        if page_number not in text_by_page:
            continue
        text = text_by_page[page_number]
        if text:
            row[page_text_field] = text
            row[dialogue_field] = text
        else:
            row.pop(page_text_field, None)
            row.pop(dialogue_field, None)


def _renderable_dialogue_text(value: Any) -> str:
    lines: list[str] = []
    for raw_line in _field_text(value).splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = re.match(r"^(?P<label>[^：:]{1,30})[：:](?P<text>.+)$", line)
        if match:
            label = match.group("label").strip()
            text = match.group("text").strip()
            if label not in {"场景", "画面", "标题"}:
                line = text
        lines.append(line)
    return "\n".join(lines)


def _xhs_publishing_fields(
    mapping: IPMapping,
    script_record: dict[str, Any],
    page_records: list[dict[str, Any]],
    packaging: dict[str, Any],
) -> dict[str, Any]:
    script_record_id = str(script_record.get("record_id") or script_record.get("id") or "")
    script_fields = script_record.get("fields", {})
    script_id = _field_text(script_fields.get(mapping.scripts.fields["script_id"]))
    publish_id = f"{script_id or script_record_id}-XHS"
    page_ids = [
        _field_text(record.get("fields", {}).get(mapping.comic_panels.fields["page_id"]))
        or str(record.get("record_id") or record.get("id") or "")
        for record in page_records
    ]
    fields: dict[str, Any] = {
        mapping.xhs_publishing.fields["publish_id"]: publish_id,
        mapping.xhs_publishing.fields["source_script"]: script_record_id,
        mapping.xhs_publishing.fields["source_pages"]: "\n".join(page_id for page_id in page_ids if page_id),
        mapping.xhs_publishing.fields["title_options"]: "\n".join(
            _as_text_list(packaging.get("title_options"))
        ),
        mapping.xhs_publishing.fields["recommended_title"]: _field_text(
            packaging.get("recommended_title")
        ),
        mapping.xhs_publishing.fields["post_body"]: _field_text(packaging.get("post_body")),
        mapping.xhs_publishing.fields["hashtags"]: " ".join(
            _as_text_list(packaging.get("hashtags"))
        ),
        mapping.xhs_publishing.fields["publishing_notes"]: "\n".join(
            _as_text_list(packaging.get("publishing_notes"))
        ),
        mapping.xhs_publishing.fields["risk_notes"]: "\n".join(
            _as_text_list(packaging.get("risk_notes"))
        ),
        mapping.xhs_publishing.fields["status"]: mapping.xhs_publishing.status_values[
            "pending_review"
        ],
    }
    return {key: value for key, value in fields.items() if value not in ("", None)}


def _comic_page_records_for_script(
    client: FeishuBaseClient,
    mapping: IPMapping,
    script_record_id: str,
) -> list[dict[str, Any]]:
    records = client.list_records(mapping.comic_panels.table_id)
    source_field = mapping.comic_panels.fields["source_script"]
    matches = []
    for record in records:
        fields = record.get("fields", {})
        if _field_text(fields.get(source_field)) != script_record_id:
            continue
        matches.append(record)
    return sorted(
        matches,
        key=lambda record: _coerce_int(
            record.get("fields", {}).get(mapping.comic_panels.fields["page_number"]),
            999,
        ),
    )


def _ready_comic_page_records(
    mapping: IPMapping, records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    status_field = mapping.comic_panels.fields["status"]
    ready_status = mapping.comic_panels.status_values["ready_for_publish"]
    return [
        record
        for record in records
        if _field_text(record.get("fields", {}).get(status_field)) == ready_status
    ]


def _comic_page_payload(mapping: IPMapping, record: dict[str, Any]) -> dict[str, Any]:
    fields = record.get("fields", {})
    return {
        "record_id": str(record.get("record_id") or record.get("id") or ""),
        "page_id": _field_text(fields.get(mapping.comic_panels.fields["page_id"])),
        "page_number": _field_text(fields.get(mapping.comic_panels.fields["page_number"])),
        "page_purpose": _field_text(fields.get(mapping.comic_panels.fields["page_purpose"])),
        "page_text": _field_text(fields.get(mapping.comic_panels.fields["page_text"])),
        "page_image": _field_value(fields.get(mapping.comic_panels.fields["page_image"])),
        "page_image_local_path": _field_text(
            fields.get(mapping.comic_panels.fields["page_image_local_path"])
        ),
        "panel_1_description": _field_text(
            fields.get(mapping.comic_panels.fields["panel_1_description"])
        ),
        "panel_1_image_local_path": _field_text(
            fields.get(mapping.comic_panels.fields["panel_1_image_local_path"])
        ),
        "panel_2_description": _field_text(
            fields.get(mapping.comic_panels.fields["panel_2_description"])
        ),
        "panel_2_image_local_path": _field_text(
            fields.get(mapping.comic_panels.fields["panel_2_image_local_path"])
        ),
        "dialogue_or_caption": _field_text(
            fields.get(mapping.comic_panels.fields["dialogue_or_caption"])
        ),
        "layout_notes": _field_text(fields.get(mapping.comic_panels.fields["layout_notes"])),
        "status": _field_text(fields.get(mapping.comic_panels.fields["status"])),
    }


def _existing_xhs_publish_ids(
    client: FeishuBaseClient, mapping: IPMapping, script_record_id: str
) -> list[str]:
    ids: list[str] = []
    for record in client.list_records(mapping.xhs_publishing.table_id):
        fields = record.get("fields", {})
        if _field_text(fields.get(mapping.xhs_publishing.fields["source_script"])) != script_record_id:
            continue
        record_id = str(record.get("record_id") or record.get("id") or "")
        if record_id:
            ids.append(record_id)
    return ids


def _recent_xhs_titles(client: FeishuBaseClient, mapping: IPMapping) -> list[str]:
    try:
        records = client.list_records(mapping.xhs_publishing.table_id)
    except (TimeoutError, OSError, FeishuApiError):
        return []
    return [
        title
        for title in (
            _field_text(record.get("fields", {}).get(mapping.xhs_publishing.fields["recommended_title"]))
            for record in records[-30:]
        )
        if title
    ]


def _panel_description(panel: dict[str, Any]) -> str:
    parts = [
        _field_text(panel.get("shot")),
        _field_text(panel.get("visual_description")),
        _field_text(panel.get("character_action")),
        _field_text(panel.get("lettering_safe_zone")),
    ]
    return "\n".join(part for part in parts if part)


def _page_generation_prompt(
    page: dict[str, Any], panel_1: dict[str, Any], panel_2: dict[str, Any]
) -> str:
    parts = [
        f"Page purpose: {_field_text(page.get('page_purpose'))}",
        f"Page text to render in the artwork when useful: {_field_text(page.get('page_text'))}",
        f"Top panel: {_field_text(panel_1.get('image_prompt'))}",
        f"Bottom panel: {_field_text(panel_2.get('image_prompt'))}",
        "Render short readable Chinese dialogue, captions, sound effects, speech bubbles, and comic emphasis marks directly in the final page image.",
        f"Layout notes: {_field_text(page.get('layout_notes'))}",
    ]
    return "\n".join(part for part in parts if not part.endswith(": "))


def _page_negative_prompt(panel_1: dict[str, Any], panel_2: dict[str, Any]) -> str:
    prompts = [
        _field_text(panel_1.get("negative_prompt")),
        _field_text(panel_2.get("negative_prompt")),
    ]
    seen: set[str] = set()
    cleaned: list[str] = []
    for prompt in prompts:
        if not prompt or prompt in seen:
            continue
        seen.add(prompt)
        cleaned.append(prompt)
    return "\n".join(cleaned)


def _clean_brief_risk_notes(notes: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for note in notes:
        text = _field_text(note)
        if not text or "page_numbers" in text:
            continue
        if text in seen:
            continue
        seen.add(text)
        cleaned.append(text)
    return cleaned


def _story_seed_fields(
    mapping: IPMapping,
    material: dict[str, Any],
    seed: dict[str, Any],
    full_result: dict[str, Any],
) -> dict[str, Any]:
    material_record_id = str(material.get("record_id") or material.get("id") or "")
    material_fields = material.get("fields", {})
    seed_id = (
        _field_text(material_fields.get(mapping.story_materials.fields["material_id"]))
        or material_record_id
    )
    notes_payload = {
        "agent": "ip-story-seed",
        "source_material_record_id": material_record_id,
        "seed": seed,
        "material_update": full_result.get("material_update") or {},
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    fields: dict[str, Any] = {
        mapping.story_seeds.fields["seed_id"]: seed_id,
        mapping.story_seeds.fields["seed_title"]: _truncate(
            _field_text(seed.get("seed_title")) or "故事种子", 120
        ),
        mapping.story_seeds.fields["status"]: mapping.story_seeds.status_values["candidate"],
        mapping.story_seeds.fields["core_character"]: _field_text(seed.get("core_character")),
        mapping.story_seeds.fields["characters"]: "、".join(
            _as_text_list(seed.get("involved_characters"))
        ),
        mapping.story_seeds.fields["primary_structure"]: _field_text(seed.get("primary_structure")),
        mapping.story_seeds.fields["secondary_structure"]: _field_text(
            seed.get("secondary_structure")
        ),
        mapping.story_seeds.fields["has_ai"]: _field_text(seed.get("has_ai")),
        mapping.story_seeds.fields["what_happened"]: _field_text(seed.get("what_happened")),
        mapping.story_seeds.fields["core_conflict"]: _field_text(seed.get("core_conflict")),
        mapping.story_seeds.fields["twist"]: _field_text(seed.get("twist")),
        mapping.story_seeds.fields["message"]: _field_text(seed.get("message")),
        mapping.story_seeds.fields["conclusion"]: _field_text(seed.get("conclusion")),
        mapping.story_seeds.fields["opening_style"]: _field_text(seed.get("opening_style")),
        mapping.story_seeds.fields["ending_style"]: _field_text(seed.get("ending_style")),
        mapping.story_seeds.fields["emotional_tone"]: _field_text(seed.get("emotional_tone")),
        mapping.story_seeds.fields["early_publish_fit"]: _field_text(
            seed.get("early_publish_fit")
        ),
        mapping.story_seeds.fields["priority"]: _field_text(seed.get("priority")),
        mapping.story_seeds.fields["public_level"]: _field_text(seed.get("public_level")),
        mapping.story_seeds.fields["forbidden_content"]: _field_text(
            seed.get("forbidden_content")
        ),
        mapping.story_seeds.fields["source_evidence"]: _truncate(
            _field_text(seed.get("source_evidence"))
            or _field_text(material_fields.get(mapping.story_materials.fields["raw_story_material"])),
            4000,
        ),
        mapping.story_seeds.fields["notes"]: _truncate(
            "risk_notes:\n"
            + "\n".join(_as_text_list(seed.get("risk_notes")))
            + "\n\nseed_json:\n"
            + json.dumps(notes_payload, ensure_ascii=False, indent=2),
            12000,
        ),
    }
    return {key: value for key, value in fields.items() if value not in ("", None)}


def _character_payload(mapping: IPMapping, record: dict[str, Any]) -> dict[str, Any]:
    fields = record.get("fields", {})
    payload = {"record_id": str(record.get("record_id") or record.get("id") or "")}
    for logical_name, field_name in mapping.characters.fields.items():
        payload[logical_name] = _field_value(fields.get(field_name))
    payload["visual_identity_lock"] = _visual_identity_lock(payload)
    return payload


def _visual_identity_lock(character: dict[str, Any]) -> str:
    character_id = _field_text(character.get("character_id"))
    name = _field_text(character.get("name"))
    if character_id == "R001" or name == "小斗":
        return (
            "小斗/R001 is a dog/canine character, not a cat. Match the uploaded "
            "小斗 full-body reference exactly: floppy dog ears, dog muzzle/nose, "
            "dog paws, dog tail, gentle dog head silhouette, 170cm body "
            "proportion, cleanfit outfit, black backpack. Never describe or draw "
            "小斗 as 猫科/cat/cat ears/cat paws."
        )
    if character_id == "R002" or name == "喵总监":
        return (
            "喵总监/R002 is a cat character. Match the uploaded 喵总监 full-body "
            "reference exactly: cat head, cat ears, cat paws, glasses, 160cm body "
            "proportion, cleanfit white-collar outfit."
        )
    if character_id == "R003" or name == "熊总":
        return (
            "熊总/R003 is a bear character. Match the uploaded 熊总 full-body "
            "reference exactly: bear head, broad bear paws, glasses, 180cm body "
            "proportion, formal-casual outfit."
        )
    return "Match the uploaded full-body reference exactly; do not change species, head shape, face, body proportion, limbs, tail, outfit feel, or signature item."


def _find_record(
    client: FeishuBaseClient, table_id: str, record_id: str
) -> dict[str, Any]:
    try:
        record = client.get_record(table_id, record_id)
    except (TimeoutError, OSError, FeishuApiError):
        cached = _read_record_cache(table_id, record_id)
        if cached:
            return cached
        raise
    _write_record_cache(table_id, record_id, record.get("fields", {}))
    return record


def _material_display_id(mapping: IPMapping, material: dict[str, Any]) -> str:
    fields = material.get("fields", {})
    return _field_text(fields.get(mapping.story_materials.fields["material_id"])) or str(
        material.get("record_id") or material.get("id") or ""
    )


def _field_value(value: Any) -> Any:
    if isinstance(value, list):
        if value and all(isinstance(item, dict) for item in value):
            if any("file_token" in item or "url" in item or "tmp_url" in item for item in value):
                return value
        return [_field_text(item) for item in value]
    return _field_text(value)


def _field_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "、".join(_field_text(item) for item in value if _field_text(item))
    if isinstance(value, dict):
        for key in ("text", "name", "value"):
            if key in value:
                return _field_text(value[key])
        return json.dumps(value, ensure_ascii=False)
    return str(value).strip()


def _as_text_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [_field_text(item) for item in value if _field_text(item)]
    text = _field_text(value)
    return [text] if text else []


def _json_field(value: Any, default: Any) -> Any:
    text = _field_text(value)
    if not text:
        return default
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return default


def _clean_model_text(text: str) -> str:
    replacements = {
        "монолог开场": "独白开场",
        "монолог": "独白",
    }
    cleaned = text
    for source, target in replacements.items():
        cleaned = cleaned.replace(source, target)
    return cleaned


def _coerce_int(value: Any, default: int) -> int:
    try:
        return int(float(_field_text(value)))
    except (TypeError, ValueError):
        return default


def _page_batches(page_count: int, batch_size: int) -> list[list[int]]:
    pages = list(range(1, page_count + 1))
    return [pages[index : index + batch_size] for index in range(0, len(pages), batch_size)]


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"
