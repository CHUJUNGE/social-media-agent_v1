from __future__ import annotations

import base64
import http.client
import io
import json
import mimetypes
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from social_media_agent.site_packages import ensure_user_site

ensure_user_site()

from PIL import Image

from social_media_agent.config import Settings
from social_media_agent.integrations.feishu import FeishuApiError, FeishuBaseClient
from social_media_agent.ip_mapping import IPMapping


class ImageGenerationError(RuntimeError):
    pass


RUNTIME_CHARACTER_IDENTITY_RULE = (
    "Runtime character anatomy rule: for every visible anthropomorphic animal "
    "character, the uploaded full-body reference image is the only source of "
    "truth for the character's identity. Copy the reference character's animal "
    "species, head silhouette, ear shape, muzzle/nose shape, face outline, body "
    "proportion, limb endings, tail, outfit feel, and signature item exactly. "
    "Do not reinterpret, hybridize, simplify into another species, or replace a "
    "character with a similar-looking animal. R001/Xiaodou/小斗 is a dog/canine "
    "character with floppy dog ears, dog muzzle, dog paws, and dog tail; never "
    "draw 小斗 as a cat or with cat ears. R002/喵总监 is a cat character with "
    "glasses. R003/熊总 is a bear character with glasses. Hands/feet must follow "
    "the species shown in the reference. A simplified opposable animal thumb or "
    "grasping paw is allowed for holding objects, but do not draw open human "
    "palms, ordinary human five-finger hands, human fingernails, human shoes, "
    "or human feet unless the reference explicitly shows that design."
)


@dataclass(frozen=True)
class GeneratedImage:
    kind: str
    output_path: Path
    response_summary: dict[str, Any]
    panel_number: int | None = None


@dataclass(frozen=True)
class GeneratedPage:
    record_id: str
    page_id: str
    generated: list[GeneratedImage]
    skipped: bool = False


def generate_ip_page_images(
    client: FeishuBaseClient,
    mapping: IPMapping,
    settings: Settings,
    page_record_id: str,
    panel: int | None = None,
    dry_run: bool = False,
    force: bool = False,
    upload_to_feishu: bool = False,
) -> GeneratedPage:
    settings.require_image_generation()
    if upload_to_feishu:
        _require_attachment_fields(client, mapping, panel)
    page_record = client.get_record(mapping.comic_panels.table_id, page_record_id)
    fields = page_record.get("fields", {})
    page_id = _field_text(fields.get(mapping.comic_panels.fields["page_id"])) or page_record_id
    characters = _character_records(client, mapping)
    generated: list[GeneratedImage] = []
    if panel is None:
        existing_results = _json_field(
            fields.get(mapping.comic_panels.fields["image_generation_result_json"]), {}
        )
        existing_page_path = ""
        if isinstance(existing_results, dict):
            existing_page_path = _field_text(
                (existing_results.get("page") or {}).get("local_path")
                if isinstance(existing_results.get("page"), dict)
                else ""
            )
        if existing_page_path and not force:
            generated.append(
                GeneratedImage(
                    kind="page",
                    output_path=Path(existing_page_path),
                    response_summary={"skipped_existing": True},
                )
            )
        else:
            base_prompt = _page_base_prompt(mapping, fields)
            prompt = _page_prompt(mapping, fields)
            if not prompt:
                raise ImageGenerationError("Page has no prompt.")
            reference_paths = _download_character_references(
                client=client,
                mapping=mapping,
                characters=characters,
                output_dir=settings.runs_dir / "ip_references" / page_id,
                prompt=_reference_selection_prompt(mapping, fields),
            )
            output_path = (
                settings.image_output_dir
                / page_id
                / f"{page_id}_page_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            )
            if dry_run:
                generated.append(
                    GeneratedImage(
                        kind="page",
                        output_path=output_path,
                        response_summary={
                            "dry_run": True,
                            "prompt": prompt,
                            "reference_count": len(reference_paths),
                        },
                    )
                )
            else:
                response = _call_image_api(
                    settings=settings,
                    prompt=prompt,
                    output_path=output_path,
                    reference_paths=reference_paths,
                    normalize_page=True,
                )
                generated.append(
                    GeneratedImage(kind="page", output_path=output_path, response_summary=response)
                )
    else:
        panels = [panel]
        generated.extend(
            _generate_panel_images(
                client=client,
                mapping=mapping,
                settings=settings,
                fields=fields,
                page_id=page_id,
                characters=characters,
                panels=panels,
                dry_run=dry_run,
                force=force,
            )
        )

    if not dry_run:
        update_fields = _image_update_fields(
            client=client,
            mapping=mapping,
            current_fields=fields,
            generated=generated,
            model=settings.openai_image_model,
            upload_to_feishu=upload_to_feishu,
        )
        client.update_record(mapping.comic_panels.table_id, page_record_id, update_fields)

    return GeneratedPage(record_id=page_record_id, page_id=page_id, generated=generated)


def _generate_panel_images(
    client: FeishuBaseClient,
    mapping: IPMapping,
    settings: Settings,
    fields: dict[str, Any],
    page_id: str,
    characters: list[dict[str, Any]],
    panels: list[int],
    dry_run: bool,
    force: bool,
) -> list[GeneratedImage]:
    generated: list[GeneratedImage] = []
    for panel_number in panels:
        path_field = mapping.comic_panels.fields[f"panel_{panel_number}_image_local_path"]
        existing_path = _field_text(fields.get(path_field))
        if existing_path and not force:
            generated.append(
                GeneratedImage(
                    kind="panel",
                    output_path=Path(existing_path),
                    response_summary={"skipped_existing": True},
                    panel_number=panel_number,
                )
            )
            continue

        base_prompt = _panel_base_prompt(mapping, fields, panel_number)
        prompt = _panel_prompt(mapping, fields, panel_number)
        if not base_prompt or not prompt:
            raise ImageGenerationError(f"Panel {panel_number} has no prompt.")
        reference_paths = _download_character_references(
            client=client,
            mapping=mapping,
            characters=characters,
            output_dir=settings.runs_dir / "ip_references" / page_id,
            prompt=_reference_selection_prompt(mapping, fields, panel_number),
        )
        output_path = (
            settings.image_output_dir
            / page_id
            / f"{page_id}_panel_{panel_number}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        )
        if dry_run:
            generated.append(
                GeneratedImage(
                    kind="panel",
                    output_path=output_path,
                    response_summary={
                        "dry_run": True,
                        "prompt": prompt,
                        "reference_count": len(reference_paths),
                    },
                    panel_number=panel_number,
                )
            )
            continue

        response = _call_image_api(
            settings=settings,
            prompt=prompt,
            output_path=output_path,
            reference_paths=reference_paths,
        )
        generated.append(
            GeneratedImage(
                kind="panel",
                output_path=output_path,
                response_summary=response,
                panel_number=panel_number,
            )
        )
    return generated


def _page_prompt(mapping: IPMapping, fields: dict[str, Any]) -> str:
    base = _page_base_prompt(mapping, fields)
    negative = _field_text(
        fields.get(mapping.comic_panels.fields.get("page_negative_prompt", ""))
    )
    negative_1 = _field_text(fields.get(mapping.comic_panels.fields["panel_1_negative_prompt"]))
    negative_2 = _field_text(fields.get(mapping.comic_panels.fields["panel_2_negative_prompt"]))
    character_consistency = _field_text(
        fields.get(mapping.comic_panels.fields["character_consistency"])
    )
    parts = [
        base,
        "Character consistency rules: " + character_consistency if character_consistency else "",
        "Negative prompt: "
        + "; ".join(text for text in [negative, negative_1, negative_2] if text)
        if negative or negative_1 or negative_2
        else "",
    ]
    return "\n\n".join(part for part in parts if part)


def _page_base_prompt(mapping: IPMapping, fields: dict[str, Any]) -> str:
    page_prompt_field = mapping.comic_panels.fields.get("page_prompt")
    page_prompt = _field_text(fields.get(page_prompt_field)) if page_prompt_field else ""
    page_text = _field_text(fields.get(mapping.comic_panels.fields["page_text"]))
    dialogue = _field_text(fields.get(mapping.comic_panels.fields["dialogue_or_caption"]))
    layout = _field_text(fields.get(mapping.comic_panels.fields["layout_notes"]))
    if page_prompt:
        return (
            "Create ONE complete Xiaohongshu comic page, not separate images. "
            "Canvas ratio must be vertical 3:4. The page contains exactly two scenes/panels arranged top and bottom inside the same image, sharing one unified warm off-white paper background color RGB(245,242,236). "
            "The two panels must be visibly separated: draw two hand-drawn rectangular panel frames, one top frame and one bottom frame, with a clean horizontal gutter between them. "
            "Draw only one frame line per panel. Do not make it a single full-page scene. Do not omit the panel frames. Do not make more than two panels. "
            "Do not make it look like two screenshots pasted together; keep one continuous sketchbook page with consistent paper texture, margin, line weight, and lighting. "
            "Use black-and-white loose pen sketch style, lots of whitespace, restrained expressions, minimal functional backgrounds. "
            f"{RUNTIME_CHARACTER_IDENTITY_RULE} "
            "Render the required short Chinese dialogue, captions, sound effects, speech bubbles, and comic emphasis marks directly inside the artwork. "
            "Text must be handwritten-looking, black, readable, and integrated with the sketch style. Use speech bubbles, caption strips, small burst marks, motion lines, and short sound-effect lettering where appropriate. "
            "Speaker labels and narration labels such as 独白（小斗）, 小斗（内心）, 小斗, 熊总, 喵总监 are metadata only; never render those labels or the colon in the image. Render only the spoken or caption text after the colon. "
            "Do not add any extra words beyond the provided text. Do not add page numbers, panel labels, signatures, watermarks, or tiny footer marks.\n\n"
            f"{page_prompt}\n"
            f"Exact page text to render if useful: {page_text}\n"
            f"Exact dialogue/caption/sound effects to render: {dialogue}\n"
            f"Text placement and comic-effect notes: {layout}\n"
            "Final output: one vertical 3:4 page image with exactly two clearly framed story panels stacked vertically. Bottom edge must be blank paper only, with no page number or digits."
        )

    panel_1 = _field_text(fields.get(mapping.comic_panels.fields["panel_1_prompt"]))
    panel_2 = _field_text(fields.get(mapping.comic_panels.fields["panel_2_prompt"]))
    return (
        "Create ONE complete Xiaohongshu comic page, not separate images. "
        "Canvas ratio must be vertical 3:4. The page contains exactly two scenes/panels arranged top and bottom inside the same image, sharing one unified warm off-white paper background color RGB(245,242,236). "
        "The two panels must be visibly separated: draw two hand-drawn rectangular panel frames, one top frame and one bottom frame, with a clean horizontal gutter between them. "
        "Draw only one frame line per panel. Do not make it a single full-page scene. Do not omit the panel frames. Do not make more than two panels. "
        "Do not make it look like two screenshots pasted together; keep one continuous sketchbook page with consistent paper texture, margin, line weight, and lighting. "
        "Use black-and-white loose pen sketch style, lots of whitespace, restrained expressions, minimal functional backgrounds. "
        f"{RUNTIME_CHARACTER_IDENTITY_RULE} "
        "Render the required short Chinese dialogue, captions, sound effects, speech bubbles, and comic emphasis marks directly inside the artwork. "
        "Text must be handwritten-looking, black, readable, and integrated with the sketch style. Use speech bubbles, caption strips, small burst marks, motion lines, and short sound-effect lettering where appropriate. "
        "Speaker labels and narration labels such as 独白（小斗）, 小斗（内心）, 小斗, 熊总, 喵总监 are metadata only; never render those labels or the colon in the image. Render only the spoken or caption text after the colon. "
        "Do not add any extra words beyond the provided text. Do not add page numbers, panel labels, signatures, watermarks, or tiny footer marks.\n\n"
        f"Exact page text to render if useful: {page_text}\n"
        f"Top scene / panel 1: {panel_1}\n"
        f"Bottom scene / panel 2: {panel_2}\n"
        f"Exact dialogue/caption/sound effects to render: {dialogue}\n"
        f"Layout notes: {layout}\n"
        "Final output: one vertical 3:4 page image with exactly two clearly framed story panels stacked vertically. Bottom edge must be blank paper only, with no page number or digits."
    )


def _panel_prompt(mapping: IPMapping, fields: dict[str, Any], panel_number: int) -> str:
    prompt = _panel_base_prompt(mapping, fields, panel_number)
    negative = _field_text(
        fields.get(mapping.comic_panels.fields[f"panel_{panel_number}_negative_prompt"])
    )
    character_consistency = _field_text(
        fields.get(mapping.comic_panels.fields["character_consistency"])
    )
    parts = [
        prompt,
        "Character consistency rules: " + character_consistency if character_consistency else "",
        RUNTIME_CHARACTER_IDENTITY_RULE,
        "Negative prompt: " + negative if negative else "",
    ]
    return "\n\n".join(part for part in parts if part)


def _panel_base_prompt(mapping: IPMapping, fields: dict[str, Any], panel_number: int) -> str:
    return _field_text(fields.get(mapping.comic_panels.fields[f"panel_{panel_number}_prompt"]))


def _call_image_api(
    settings: Settings,
    prompt: str,
    output_path: Path,
    reference_paths: list[Path],
    normalize_page: bool = False,
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    endpoint = "edits" if reference_paths else "generations"
    url = f"{settings.openai_image_base_url}/images/{endpoint}"
    if reference_paths:
        raw = _multipart_image_request(
            url=url,
            api_key=settings.openai_api_key,
            fields={
                "model": settings.openai_image_model,
                "prompt": prompt,
                "n": "1",
            },
            image_paths=reference_paths,
        )
    else:
        raw = _json_image_request(
            url=url,
            api_key=settings.openai_api_key,
            payload={
                "model": settings.openai_image_model,
                "prompt": prompt,
                "n": 1,
            },
        )

    image_bytes, summary = _extract_image_bytes(raw)
    if normalize_page:
        image_bytes, normalize_summary = _normalize_page_image_bytes(image_bytes)
        summary.update(normalize_summary)
    output_path.write_bytes(image_bytes)
    summary.update(
        {
            "endpoint": endpoint,
            "model": settings.openai_image_model,
            "saved_at": str(output_path),
            "reference_count": len(reference_paths),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    return summary


def _normalize_page_image_bytes(
    image_bytes: bytes,
    target_size: tuple[int, int] = (1086, 1448),
    background_rgb: tuple[int, int, int] = (245, 242, 236),
) -> tuple[bytes, dict[str, Any]]:
    with Image.open(io.BytesIO(image_bytes)) as image:
        source = image.convert("RGB")
        source_size = source.size
        target_width, target_height = target_size
        scale = min(target_width / source.width, target_height / source.height)
        resized_size = (
            max(1, round(source.width * scale)),
            max(1, round(source.height * scale)),
        )
        resized = source.resize(resized_size, Image.Resampling.LANCZOS)
        page = Image.new("RGB", target_size, background_rgb)
        offset = (
            (target_width - resized.width) // 2,
            (target_height - resized.height) // 2,
        )
        page.paste(resized, offset)

    buffer = io.BytesIO()
    page.save(buffer, format="PNG", compress_level=6)
    return buffer.getvalue(), {
        "normalized_page": True,
        "source_size": list(source_size),
        "normalized_size": list(target_size),
    }


def _json_image_request(url: str, api_key: str, payload: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json; charset=utf-8",
        },
    )
    return _send_request(request, timeout=300)


def _multipart_image_request(
    url: str,
    api_key: str,
    fields: dict[str, str],
    image_paths: list[Path],
) -> dict[str, Any]:
    boundary = "----codex-image-boundary"
    chunks: list[bytes] = []
    for key, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode("utf-8")
        )
    for index, image_path in enumerate(image_paths):
        mime_type = mimetypes.guess_type(str(image_path))[0] or "application/octet-stream"
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            (
                f'Content-Disposition: form-data; name="image"; '
                f'filename="{image_path.name}"\r\n'
                f"Content-Type: {mime_type}\r\n\r\n"
            ).encode("utf-8")
        )
        chunks.append(image_path.read_bytes())
        chunks.append(b"\r\n")
        if index >= 2:
            break
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    request = urllib.request.Request(
        url,
        data=b"".join(chunks),
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    return _send_request(request, timeout=300)


def _send_request(request: urllib.request.Request, timeout: int) -> dict[str, Any]:
    last_error: Exception | None = None
    for attempt in range(1, 4):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8")
            break
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            if exc.code < 500 and exc.code != 429:
                raise ImageGenerationError(f"Image API HTTP {exc.code}: {body}") from exc
            last_error = ImageGenerationError(f"Image API HTTP {exc.code}: {body}")
        except (urllib.error.URLError, TimeoutError, http.client.RemoteDisconnected) as exc:
            last_error = exc
        if attempt < 3:
            time.sleep(2 * attempt)
    else:
        raise ImageGenerationError(f"Could not reach image API after retries: {last_error}") from last_error

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ImageGenerationError(f"Image API returned non-JSON response: {raw[:500]}") from exc
    return parsed


def _extract_image_bytes(response: dict[str, Any]) -> tuple[bytes, dict[str, Any]]:
    data = response.get("data")
    if not isinstance(data, list) or not data:
        raise ImageGenerationError(f"Image API response missing data: {response}")
    first = data[0]
    if not isinstance(first, dict):
        raise ImageGenerationError(f"Image API data item is not an object: {first}")
    if first.get("b64_json"):
        return base64.b64decode(str(first["b64_json"])), {"response_type": "b64_json"}
    if first.get("url"):
        image_url = str(first["url"])
        with urllib.request.urlopen(image_url, timeout=300) as response_url:
            return response_url.read(), {"response_type": "url", "url": image_url}
    raise ImageGenerationError(f"Image API data item has neither b64_json nor url: {first}")


def _image_update_fields(
    client: FeishuBaseClient,
    mapping: IPMapping,
    current_fields: dict[str, Any],
    generated: list[GeneratedImage],
    model: str,
    upload_to_feishu: bool,
) -> dict[str, Any]:
    existing_results = _json_field(
        current_fields.get(mapping.comic_panels.fields["image_generation_result_json"]), {}
    )
    if not isinstance(existing_results, dict):
        existing_results = {}
    for item in generated:
        key = "page" if item.kind == "page" else f"panel_{item.panel_number}"
        existing_results[key] = {**item.response_summary, "local_path": str(item.output_path)}
    update: dict[str, Any] = {
        mapping.comic_panels.fields["image_generation_model"]: model,
        mapping.comic_panels.fields["image_generation_result_json"]: json.dumps(
            existing_results, ensure_ascii=False, indent=2
        ),
        mapping.comic_panels.fields["status"]: mapping.comic_panels.status_values[
            "pending_human_retouch"
        ],
    }
    for item in generated:
        if item.kind == "panel" and item.panel_number in (1, 2):
            update[
                mapping.comic_panels.fields[f"panel_{item.panel_number}_image_local_path"]
            ] = str(item.output_path)
            if upload_to_feishu:
                image_field = mapping.comic_panels.fields[f"panel_{item.panel_number}_image"]
                token = client.upload_bitable_file(item.output_path)
                update[image_field] = [{"file_token": token}]
        elif item.kind == "page":
            update[mapping.comic_panels.fields["page_image_local_path"]] = str(item.output_path)
            if upload_to_feishu:
                token = client.upload_bitable_file(item.output_path)
                update[mapping.comic_panels.fields["page_image"]] = [{"file_token": token}]
    return update


def _require_attachment_fields(
    client: FeishuBaseClient, mapping: IPMapping, panel: int | None
) -> None:
    if panel is None:
        wanted = {mapping.comic_panels.fields["page_image"]}
    else:
        wanted = {mapping.comic_panels.fields[f"panel_{panel}_image"]}
    fields = {
        str(field.get("field_name")): field
        for field in client.list_fields(mapping.comic_panels.table_id)
        if field.get("field_name") in wanted
    }
    invalid = [
        name
        for name in sorted(wanted)
        if fields.get(name, {}).get("type") != 17
    ]
    if invalid:
        raise ImageGenerationError(
            "Feishu image upload requires Attachment fields. "
            f"These fields are not Attachment type: {', '.join(invalid)}. "
            "Run scripts/setup_ip_image_fields.py or update config/feishu_mapping_ip.json "
            "to point image mappings at Attachment fields."
        )


def _character_records(client: FeishuBaseClient, mapping: IPMapping) -> list[dict[str, Any]]:
    try:
        return client.list_records(mapping.characters.table_id)
    except (TimeoutError, OSError, FeishuApiError):
        cache_path = Path("data/ip_cache/characters.json")
        if cache_path.exists():
            return [
                {"fields": _character_payload_to_fields(mapping, character)}
                for character in json.loads(cache_path.read_text(encoding="utf-8"))
            ]
        raise


def _character_payload_to_fields(mapping: IPMapping, payload: dict[str, Any]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for logical_name, field_name in mapping.characters.fields.items():
        if logical_name in payload:
            fields[field_name] = payload[logical_name]
    return fields


def _reference_selection_prompt(
    mapping: IPMapping, fields: dict[str, Any], panel_number: int | None = None
) -> str:
    source_keys = [
        "page_text",
        "dialogue_or_caption",
        "page_prompt",
        "panel_1_prompt",
        "panel_2_prompt",
    ]
    if panel_number in (1, 2):
        source_keys = [
            "page_text",
            "dialogue_or_caption",
            f"panel_{panel_number}_prompt",
        ]
    text_parts = [
        _field_text(fields.get(mapping.comic_panels.fields[key]))
        for key in source_keys
        if key in mapping.comic_panels.fields
    ]
    return "\n".join(text_parts)


def _download_character_references(
    client: FeishuBaseClient,
    mapping: IPMapping,
    characters: list[dict[str, Any]],
    output_dir: Path,
    prompt: str,
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for character in characters:
        fields = character.get("fields", {})
        character_id = _field_text(fields.get(mapping.characters.fields["character_id"]))
        name = _field_text(fields.get(mapping.characters.fields["name"]))
        aliases = [name] if name else [character_id]
        if aliases and not any(_has_positive_alias(prompt, alias) for alias in aliases):
            continue
        attachments = _attachments(fields.get(mapping.characters.fields["full_body_reference_image"]))
        for index, attachment in enumerate(attachments, start=1):
            url = attachment.get("url") or attachment.get("tmp_url")
            if not url:
                continue
            name = _safe_filename(f"{character_id or 'character'}_reference_{index}.png")
            path = output_dir / name
            if not path.exists():
                client.download_url(str(url), path)
            paths.append(path)
            break
    return paths


def _has_positive_alias(text: str, alias: str) -> bool:
    start = 0
    while True:
        index = text.find(alias, start)
        if index < 0:
            return False
        context = text[max(0, index - 16) : min(len(text), index + len(alias) + 16)].lower()
        negative_markers = (
            "no ",
            "not ",
            "never ",
            "不要",
            "不是",
            "绝对不要",
            "不能",
            "禁止",
            "排除",
            "非",
        )
        if not any(marker in context for marker in negative_markers):
            return True
        start = index + len(alias)


def _attachments(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _safe_filename(name: str) -> str:
    return "".join(char if char.isalnum() or char in "._-" else "_" for char in name)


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


def _json_field(value: Any, default: Any) -> Any:
    text = _field_text(value)
    if not text:
        return default
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return default
