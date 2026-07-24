---
name: ip-comic-script
description: Turn one approved IP story seed, linked source material, and Feishu character-table records into a readable comic script for human review before image generation.
---

# IP Comic Script Skill

## Purpose

Expand one approved story seed into a readable script for the IP workplace
comic. The script should be easy for a human editor to read, judge, and revise
before creating image prompts.

The orchestrator handles Feishu records and state changes. This skill only
returns structured JSON.

## Input

Read a JSON object with:

- `seed_record_id`
- `seed`
- `source_material`
- `characters`: active character records from Feishu character table
- `world_notes`
- `tone_notes`
- `page_range`, default `9-12`
- `platform`, default `xiaohongshu`
- `review_notes`

## Output

Return JSON only:

```json
{
  "script_title": "string",
  "logline": "string",
  "story_summary": "string",
  "characters": [
    {
      "character_id": "string",
      "name": "string",
      "role": "string",
      "personality": "string",
      "visual_notes": "string"
    }
  ],
  "structure": [
    {
      "beat": "string",
      "purpose": "string",
      "story_event": "string"
    }
  ],
  "full_script": "string",
  "dialogue_draft": [
    {
      "speaker": "string",
      "line": "string",
      "story_function": "string"
    }
  ],
  "recommended_pages": 10,
  "risk_notes": ["string"]
}
```

## Rules

- Follow the loaded series bible, character bible, and story rules.
- Treat `characters` from the payload as the latest source of truth when it
  conflicts with bundled reference notes.
- Use the launch cast unless the input explicitly adds more characters.
- Write for a visual comic, not a prose article.
- Keep the story readable in 9-12 pages.
- Create a clear beginning, turn, climax, and landing.
- Keep dialogue short and image-friendly.
- Preserve the approved seed's core conflict.
- Show the company's AI product insight capability through decisions, tools,
  research framing, consumer language, or problem solving.
- Do not turn the script into a product pitch.
- Keep the first-person protagonist professionally capable; do not use her only
  as a confused newcomer.
- Do not over-explain the theme in narration.
- Do not add new major characters unless necessary.
- Flag any continuity, sensitivity, or copyright risks in `risk_notes`.

