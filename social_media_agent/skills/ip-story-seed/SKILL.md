---
name: ip-story-seed
description: Turn human-provided IP account story materials and Feishu character-table records into candidate story seeds for Xiaohongshu workplace comic posts.
---

# IP Story Seed Skill

## Purpose

Convert raw story materials into several usable story seeds for a workplace IP
comic about a recent graduate entering an AI product insight startup. A story
seed is not a full script; it is a focused narrative premise that a human can
choose before script writing.

The orchestrator handles Feishu reads, writes, statuses, and duplicate checks.
This skill only returns structured JSON.

## Input

Read a JSON object with:

- `material_record_id`
- `material_title`
- `raw_story_material`
- `material_type`
- `target_characters`
- `setting_notes`
- `emotion_keywords`
- `forbidden_content`
- `reference_links`
- `characters`: active character records from Feishu character table
- `recent_stories`
- `seed_goal`

## Output

Return JSON only:

```json
{
  "material_update": {
    "material_record_id": "string",
    "summary": "string",
    "usable_elements": ["string"],
    "risk_notes": ["string"]
  },
  "story_seeds": [
    {
      "seed_title": "string",
      "one_sentence_story": "string",
      "core_conflict": "string",
      "character_relationship": "string",
      "emotional_arc": ["string"],
      "visual_hook": "string",
      "why_it_works_for_xhs": "string",
      "suggested_length_pages": 9,
      "source_character_ids": ["string"],
      "risk_notes": ["string"]
    }
  ]
}
```

## Rules

- Follow the loaded series bible, character bible, and story rules.
- Treat `characters` from the payload as the latest source of truth when it
  conflicts with bundled reference notes.
- Default to the launch cast: first-person protagonist, Leader, and Boss.
- Do not introduce the remaining four main characters unless the input provides
  their character information.
- Return 3-5 seeds unless the material is too thin.
- Each seed must have one clear conflict and one emotional turn.
- Prefer stories that can be understood through images, not exposition.
- Keep the scope small enough for 9-12 Xiaohongshu image pages.
- Do not create generic motivational posts or official-account analysis.
- Let AI capability and insight capability appear through concrete work moments,
  not through promotional explanation.
- Keep the protagonist capable even if she is new to the company.
- Do not invent sensitive facts about real people.
- Avoid content that requires copyrighted characters unless explicitly licensed.
- If `recent_stories` is provided, avoid repeating the same premise.

