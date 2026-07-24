---
name: official-canva
description: Produce polished MindSight official-account wording and strict Canva Bulk Create field JSON for confirmed topics. Use when Codex must read a 确认制作 topic, parsed source materials, and a Canva export table schema, then return field values matching Canva导出表_001/002 columns exactly.
---

# Official Canva Skill

## Purpose

Convert one confirmed topic and its parsed materials into Canva-ready fields.

The orchestrator handles Feishu records, template lookup, status updates, and
writing to the Canva export table. This skill only returns structured field JSON.

Use `references/official-writing.md` for writing and polishing checks.
Use `references/platform-checks.md` for public-account, carousel, and brand-fit checks.
When `canva_template` is `001`, also use `references/template-001.md`.

## Input

Read a JSON object with:

- `topic`
- `materials`
- `canva_template`
- `canva_fields`: ordered list of required output field names
- `char_limits`: optional mapping of field name to max characters
- `brand_voice`: optional MindSight wording rules

## Output

Return JSON only:

```json
{
  "content_fields": {
    "field_name": "value"
  },
  "field_notes": {
    "field_name": "optional note"
  },
  "risk_notes": ["string"],
  "source_trace": [
    {
      "field": "field_name",
      "material_record_ids": ["string"],
      "evidence": ["string"]
    }
  ]
}
```

## Rules

- `content_fields` keys must exactly match `canva_fields`.
- Fill every required field. Use an empty string only for optional fields.
- Respect `char_limits` when provided; if a limit cannot be met, include a risk note.
- Use MindSight voice: clear, restrained, insight-led, practical, not clickbait.
- Do not invent numbers, cases, or claims absent from source materials.
- Make page sections coherent as a sequence: opening tension, insight, implication.
- Keep language suitable for public official-account publishing.
- Run the checks in `references/official-writing.md` before returning.
- Run the checks in `references/platform-checks.md` before returning.
- For template `001`, follow the section pattern in `references/template-001.md`.
