---
name: ip-story-seed
description: Turn one human-provided IP account story material and Feishu character-table records into one complete story seed for a Xiaohongshu workplace comic post, including primary/secondary story structure classification.
---

# IP Story Seed Skill

## Purpose

Convert one raw story material into one complete story seed for a workplace IP
comic about a recent graduate entering an AI product insight startup. The seed
is not a loose idea list; it is the structured source of truth for one complete
story that can later become a readable script.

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
      "must_keep_events": ["string"],
      "character_building_details": ["string"],
      "usable_elements": ["string"],
      "risk_notes": ["string"]
    },
  "story_seed": {
    "seed_title": "string",
    "core_character": "string",
    "involved_characters": ["string"],
    "primary_structure": "角色高光型",
    "secondary_structure": "办公室日常型",
    "structure_reason": "string",
    "narrative_spine": {
      "protagonist": "string",
      "character_background": "string",
      "opening_pressure": "string",
      "spine_event": "string",
      "stakes": "string",
      "trigger": "string",
      "change": "string"
    },
    "has_ai": "弱体现",
    "what_happened": "string",
    "core_conflict": "string",
    "twist": "string",
    "message": "string",
    "conclusion": "string",
    "opening_style": "独白开场",
    "ending_style": "轻吐槽",
    "emotional_tone": "string",
    "early_publish_fit": "是",
    "priority": "中",
    "public_level": "中",
    "forbidden_content": "string",
    "source_evidence": "string",
    "suggested_length_pages": 9,
    "risk_notes": ["string"]
  }
}
```

## Classification Values

Use only these values when possible:

- `primary_structure` / `secondary_structure`: `角色高光型`, `团队协作型`, `观点碰撞型`, `项目解谜型`, `AI搭档型`, `办公室日常型`, `个人主线型`, `无`
- `has_ai`: `是`, `弱体现`, `否`
- `opening_style`: `独白开场`, `问题开场`, `误解开场`, `反差开场`, `金句开场`, `对话开场`, `结果开场`
- `ending_style`: `金句总结`, `轻吐槽`, `反转收尾`, `提问互动`, `留白收尾`
- `early_publish_fit`: `是`, `否`, `待判断`
- `priority`: `高`, `中`, `低`
- `public_level`: `高`, `中`, `低`

## Rules

- Follow the loaded series bible, character bible, and story rules.
- Treat `characters` from the payload as the latest source of truth when it
  conflicts with bundled reference notes.
- Return exactly one `story_seed`.
- Do not create multiple alternative angles for the same material.
- Preserve the source material as one complete story and do not omit any
  material plot beat, setup, character background, or relationship cue unless it
  is unsafe, duplicated, or explicitly marked unusable.
- If the material contains multiple fragments, connect them into one ordered
  through-line instead of choosing only the strongest fragment.
- Default to the launch cast: first-person protagonist, Leader, and Boss.
- Do not introduce the remaining four main characters unless the input provides
  their character information.
- The seed must have one clear conflict, one turn, and one emotional landing.
- Prefer stories that can be understood through images, not exposition.
- Keep the scope small enough for 9-12 Xiaohongshu image pages.
- Let AI capability and insight capability appear through concrete work moments,
  not through promotional explanation.
- Keep the protagonist capable even if she is new to the company.
- Do not invent sensitive facts about real people.
- Avoid content that requires copyrighted characters unless explicitly licensed.
- Use `recent_stories` only to avoid repeating title framing or punchline style.

## Opening Style Selection

Use `独白开场` when the source material starts from the protagonist's background,
arrival, inner expectation, or first-person observation before the workplace
event. This is preferred for early IP episodes that need audience trust,
empathy, and character familiarity before delivering insight content.

For `独白开场`, preserve the protagonist's first-person point of view and make
the opening feel like a quiet personal note, not a formal introduction. The
script can later pair this with simple visual background beats such as a phone
screen, suitcase, first commute, office doorway, desk, or paused reaction.

## Source Preservation

Before writing `story_seed`, extract source material into:

- `must_keep_events`: all events, setup beats, background beats, relationship
  cues, and visual details that should survive into the script.
- `character_building_details`: details that make characters feel specific,
  trustworthy, sympathetic, funny, or alive.

Do not treat protagonist background as removable exposition. For this IP,
character trust and audience empathy are primary goals. Background should be
kept when it explains why the character asks a question, reacts a certain way,
or feels credible inside the company.

Compression is allowed only at wording level:

- combine adjacent beats without deleting their meaning;
- turn abstract background into a visible image or short narration;
- move a background beat earlier or later for rhythm;
- mark unsafe/private details in `forbidden_content` instead of using them.

If a detail cannot fit into 9-12 pages, still keep it in `must_keep_events` and
note in `risk_notes` that the script agent must preserve it through concise
visual handling.

## Structure Selection

Before writing the seed, identify the story's main engine:

- Use `角色高光型` when one character's way of thinking is the point.
- Use `团队协作型` when the story depends on roles clicking together.
- Use `观点碰撞型` when two valid viewpoints create the drama.
- Use `项目解谜型` when the story moves through evidence, clue, hypothesis,
  and answer.
- Use `AI搭档型` when an AI tool materially changes the team's path.
- Use `办公室日常型` when the workplace micro-moment carries the story.
- Use `个人主线型` when the protagonist's adjustment or growth is central.

Set `primary_structure` to the engine that would break the story if removed.
Set `secondary_structure` to a supporting flavor only when it visibly changes
the story shape; otherwise use `无`. Explain the choice in `structure_reason`.

## Seed Quality Gate

The seed is ready only if all are true:

- `narrative_spine.spine_event` is a concrete workplace event, not a theme.
- `material_update.must_keep_events` covers every meaningful beat from the
  source material, including opening character background.
- `core_conflict` can be drawn in a scene.
- `twist` changes how the reader understands the request, data, person, or AI
  result.
- `message` is implied by the event and not written like a slogan.
- `suggested_length_pages` is 9, 10, 11, or 12.
