from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from social_media_agent.llm import ModelClient


SKILLS_ROOT = Path(__file__).resolve().parent / "skills"


@dataclass(frozen=True)
class SkillRunner:
    model_client: ModelClient
    skills_root: Path = SKILLS_ROOT

    def run_material_topic(self, payload: dict[str, Any]) -> dict[str, Any]:
        system = self._skill_prompt(
            "material-topic",
            ["references/topic-selection.md"],
        )
        result = self.model_client.complete_json(
            system=system,
            user=_json_payload(payload),
            max_tokens=5000,
        )
        _require_list(result, "material_updates")
        _require_list(result, "candidates")
        return result

    def run_official_canva(self, payload: dict[str, Any]) -> dict[str, Any]:
        references = [
            "references/official-writing.md",
            "references/platform-checks.md",
        ]
        if str(payload.get("canva_template") or "") == "001":
            references.append("references/template-001.md")
        system = self._skill_prompt("official-canva", references)
        result = self.model_client.complete_json(
            system=system,
            user=_json_payload(payload),
            max_tokens=12000,
        )
        _require_dict(result, "content_fields")
        _require_dict(result, "field_notes")
        _require_list(result, "risk_notes")
        _require_list(result, "source_trace")
        return result

    def run_material_scout(self, payload: dict[str, Any]) -> dict[str, Any]:
        system = self._skill_prompt("material-scout", [])
        result = self.model_client.complete_json(
            system=system,
            user=_json_payload(payload),
            max_tokens=5000,
        )
        _require_list(result, "materials")
        return result

    def run_ip_story_seed(self, payload: dict[str, Any]) -> dict[str, Any]:
        system = self._skill_prompt(
            "ip-story-seed",
            [
                "../ip-common/references/series-bible.md",
                "../ip-common/references/character-bible.md",
                "../ip-common/references/story-rules.md",
            ],
        )
        result = self.model_client.complete_json(
            system=system,
            user=_json_payload(payload),
            max_tokens=5000,
        )
        _require_dict(result, "material_update")
        _require_dict(result, "story_seed")
        return result

    def run_ip_comic_script(self, payload: dict[str, Any]) -> dict[str, Any]:
        system = self._skill_prompt(
            "ip-comic-script",
            [
                "../ip-common/references/series-bible.md",
                "../ip-common/references/character-bible.md",
                "../ip-common/references/story-rules.md",
            ],
        )
        result = self.model_client.complete_json(
            system=system,
            user=_json_payload(payload),
            max_tokens=7000,
        )
        _require_list(result, "characters")
        _require_list(result, "structure")
        _require_list(result, "dialogue_draft")
        _require_list(result, "risk_notes")
        return result

    def run_ip_comic_brief(self, payload: dict[str, Any]) -> dict[str, Any]:
        system = self._skill_prompt(
            "ip-comic-brief",
            [
                "../ip-common/references/series-bible.md",
                "../ip-common/references/character-bible.md",
                "../ip-common/references/visual-style.md",
                "../ip-common/references/story-rules.md",
            ],
        )
        result = self.model_client.complete_json(
            system=system,
            user=_json_payload(payload),
            max_tokens=16000,
        )
        _require_list(result, "character_consistency")
        _require_list(result, "pages")
        _require_list(result, "risk_notes")
        return result

    def run_ip_xhs_packaging(self, payload: dict[str, Any]) -> dict[str, Any]:
        system = self._skill_prompt(
            "ip-xhs-packaging",
            [
                "../ip-common/references/series-bible.md",
                "../ip-common/references/character-bible.md",
                "../ip-common/references/story-rules.md",
            ],
        )
        result = self.model_client.complete_json(
            system=system,
            user=_json_payload(payload),
            max_tokens=4000,
        )
        _require_list(result, "title_options")
        _require_list(result, "hashtags")
        _require_list(result, "publishing_notes")
        _require_list(result, "risk_notes")
        return result

    def _skill_prompt(self, skill_name: str, references: list[str]) -> str:
        skill_dir = self.skills_root / skill_name
        parts = [
            "You are running a local Codex skill for a production workflow.",
            "Follow the skill exactly. Return JSON only. Do not wrap JSON in Markdown.",
            "Return strict parseable JSON. Inside string values, never use straight double quote characters; use Chinese corner quotes or book-title brackets instead.",
            "Escape any character that would break JSON.",
            _read_text(skill_dir / "SKILL.md"),
        ]
        for reference in references:
            parts.append(f"\n# Reference: {reference}\n")
            parts.append(_read_text(skill_dir / reference))
        return "\n\n".join(parts)


def _json_payload(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def _require_dict(result: dict[str, Any], key: str) -> None:
    if not isinstance(result.get(key), dict):
        raise ValueError(f"Skill response missing object field: {key}")


def _require_list(result: dict[str, Any], key: str) -> None:
    if not isinstance(result.get(key), list):
        raise ValueError(f"Skill response missing list field: {key}")
