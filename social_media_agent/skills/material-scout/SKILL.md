---
name: material-scout
description: Proactively discover external topic materials for MindSight from recent Chinese internet, social platforms, and RedNote-style consumer discourse. Use when Codex must generate source-backed material candidates, write them into 素材表 as 已解析, and feed downstream material-topic topic generation.
---

# Material Scout Skill

## Purpose

Find external material that can become MindSight official-account topics without waiting for a user to upload files.

Use this skill to turn a scouting brief and source evidence into structured material records for Feishu.

## Source Strategy

Use only `last30days-skill-cn` results as evidence for this project stage.

Do not use Agent-Reach, RedNote-MCP, or MediaCrawler unless the orchestrator explicitly adds them later.
If `last30days_report.items` is empty, return an empty `materials` array.

## Input

Read a JSON object with:

- `brief`: optional temporary direction from the operator
- `company_profile`: MindSight's persistent company positioning, audiences, priority industries, domains, lenses, and exclusions
- `brand_voice`: MindSight positioning and constraints
- `source_preferences`: platforms or source types to prefer
- `scout_queries`: search briefs generated from the company profile and optional temporary direction
- `last30days_report`: structured combined evidence returned by last30days
- `last30days_reports`: optional summary of each search query result
- `recent_topics`: optional existing topic titles to avoid
- `max_materials`: maximum material candidates to return

## Output

Return JSON only:

```json
{
  "materials": [
    {
      "material_name": "string",
      "source_platform": "string",
      "source_url": "string",
      "scout_keyword": "string",
      "heat_metric": "string",
      "collected_at": "YYYY-MM-DD",
      "summary": "string",
      "core_points": ["string"],
      "evidence": ["string"],
      "temporary_text": "string",
      "why_it_fits_mindsight": "string",
      "suitable_column": "AI相关 | 洞察相关 | 快消行业趋势相关",
      "quality_score": "1-10",
      "needs_source_verification": true,
      "risk_notes": ["string"]
    }
  ]
}
```

## Rules

- Prefer source-backed material over generic ideas.
- Use only URLs, dates, source platforms, and evidence present in `last30days_report.items`.
- Treat `company_profile.positioning` as the stable direction: MindSight is an AI consumer-insight product company serving brand, product, research, and marketing teams.
- Prioritize `company_profile.priority_industries` when choosing source items. Current priority industries are food and beverage, apparel, pets, and beauty/skincare.
- Select materials that can help MindSight discuss consumer behavior, user needs, category opportunities, product innovation, brand growth, AI research workflows, digital diary research, or social platform consumer language.
- `brief` can be empty or broad. In that case, use `company_profile.default_scout_themes`, `company_profile.core_domains`, and `scout_queries` as the direction.
- `scout_keyword` must come from the query or evidence item that led to the material.
- `why_it_fits_mindsight` should be a concise review note explaining why the operator should adopt or ignore this material.
- `suitable_column` must be one of: `AI相关`, `洞察相关`, `快消行业趋势相关`.
- `quality_score` must be a stringified integer from `1` to `10`. Score source-backed, recent, industry-relevant materials higher; penalize weak source detail or generic content.
- Prioritize recent signals, named trend words, consumer language, product/category shifts, and brand innovation cases.
- Each material should be a seed for multiple downstream candidate topics, not a finished article.
- Do not fabricate precise metrics, quotes, URLs, dates, or platform data.
- Keep `temporary_text` rich enough for `material-topic` to split into content units: include source summary, observed language, possible angles, evidence, and source notes.
- Avoid sensitive private data, personal information, and unsupported claims.
