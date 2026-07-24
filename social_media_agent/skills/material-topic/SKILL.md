---
name: material-topic
description: Analyze extracted MindSight material text and generate official-account candidate topics. Use when Codex must read 已解析素材的临时文本, produce 素材摘要/核心观点/关键证据, and create 选题表 candidate records with 选题名称, 核心观点, 选题说明, 推荐标题, 目标受众, 内容类型, Canva模板, risk notes, and dedupe metadata.
---

# Material Topic Skill

## Purpose

Turn one or more extracted materials into structured material insights and multiple focused candidate topics for MindSight official-account content.

Use `references/topic-selection.md` for topic divergence and adversarial selection.

The orchestrator handles Feishu reads/writes and duplicate checks. This skill
only reads parsed material outputs and returns candidate topic JSON.

## Input

Read a JSON object with:

- `materials`: array of material objects with `material_record_id`, `material_name`, `material_type`, and `temporary_text`
- `account`: official account positioning if available
- `default_content_type`
- `default_canva_template`
- `recent_topics`: optional titles or dedupe hints
- `candidate_goal`: optional guidance for how many candidates to return

## Output

Return JSON only:

```json
{
  "candidates": [
    {
      "topic_title": "string",
      "core_point": "string",
      "topic_description": "string",
      "recommended_titles": ["string"],
      "target_audience": "string",
      "content_type": "Aha卡片",
      "canva_template": "001",
      "source_material_record_ids": ["string"],
      "why_this_topic": "string",
      "risk_notes": ["string"]
    }
  ]
  ,
  "material_updates": [
    {
      "material_record_id": "string",
      "summary": "string",
      "core_points": ["string"],
      "evidence": ["string"],
      "risk_notes": ["string"]
    }
  ]
}
```

## Rules

- Analyze `temporary_text`; do not rely on pre-existing summaries unless explicitly provided.
- Produce `material_updates` before candidates so the orchestrator can write back 素材摘要/核心观点/关键证据.
- In `material_updates`, `core_points`, `evidence`, and `risk_notes` must be arrays of plain strings, not arrays of objects.
- Generate candidates that can stand alone without requiring the reader to know the source report.
- Do not treat a material as one topic by default. First split it into content units, then choose focused units as candidates.
- A content unit can be a product in a product matrix, a named trend word, a consumer tension, a method module, a case, a scene, or a behavior mechanism.
- Each candidate should zoom into one content unit and explain it deeply; do not summarize the whole material unless it is truly single-thesis.
- For a product introduction, prefer separate candidates for product modules, use cases, service methods, or proof cases rather than "company/product overview".
- For a trend report, prefer separate candidates for each named trend word or trend mechanism, such as "入戏开关", instead of one report summary.
- Prefer practical insight angles for brand, product, consumer research, or marketing teams.
- Avoid generic report summaries; convert material into a clear tension, insight, or actionable question.
- Each candidate must cite at least one source material record ID.
- Do not generate duplicate angles already present in `recent_topics`.
- Return 3-5 candidates when the material contains enough distinct content units; return fewer only when evidence is thin.
- Default to `Aha卡片` and template `001` unless the input says otherwise.
- Before finalizing candidates, apply the adversarial checks in `references/topic-selection.md`.
