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
  "source_coverage": [
    {
      "source_beat": "string",
      "where_preserved": "string"
    }
  ],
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
      "story_event": "string",
      "visual_action": "string",
      "emotional_shift": "string"
    }
  ],
  "dramatic_plan": {
    "hook": "string",
    "setup": "string",
    "complication": "string",
    "turn": "string",
    "payoff": "string",
    "landing": "string"
  },
  "page_plan": [
    {
      "page_number": 1,
      "page_role": "monologue_opening",
      "story_event": "string",
      "visible_action": "string",
      "main_text": "string"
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
- Use a short-drama rhythm adapted for static comics: hook, setup,
  complication, turn, payoff, landing. Do not force melodrama; use small office
  pressure and restrained reactions.
- Keep dialogue short and image-friendly.
- Preserve the approved seed's core conflict.
- Preserve every source beat and character-building detail carried by the seed,
  especially protagonist background and relationship setup. Do not remove these
  because they look like exposition; convert them into concise visual or
  dialogue beats.
- Show the company's AI product insight capability through decisions, tools,
  research framing, consumer language, or problem solving.
- Do not turn the script into a product pitch.
- Keep the first-person protagonist professionally capable; do not use her only
  as a confused newcomer.
- Do not over-explain the theme in narration.
- Do not add new major characters unless necessary.
- Flag any continuity, sensitivity, or copyright risks in `risk_notes`.
- If `seed.opening_style` is `独白开场`, open with protagonist monologue plus
  concrete background visuals before the first workplace question. Do not
  convert it back into a dialogue-first opening.

## Page Planning Rules

Create a `page_plan` with 9-12 items. Each page should be one Xiaohongshu image
page that later becomes exactly two panels.

Recommended 10-page rhythm, when the source material allows:

1. Character entry / monologue opening: who the protagonist is and why this
   moment matters.
2. Hook: one concrete line, result, or misunderstanding.
3. Setup: what the team initially thinks the problem is.
4. Pressure: why the request is not straightforward.
5. First read: protagonist notices a mismatch or asks the key question.
6. Reframe: another character changes the frame.
7. Experiment or metaphor: AI/research/product method or analogy makes it
   visible.
8. Reveal: evidence or analogy exposes the hidden assumption.
9. Payoff: comic or emotional reaction.
10. Landing: one quiet aftertaste, not a lecture.

For `独白开场`, page 1 should normally use first-person narration from the
protagonist and a visual beat from the source background. Keep it short and
specific; avoid a resume-like self-introduction.

Use 9 pages for simple stories. Use 11-12 only when a real extra turn or
character beat is needed. Prefer 11-12 over deleting important source beats.
Never stretch thin material with filler.

## Source Coverage

Build `source_coverage` before finalizing the script. Each important source
beat from `seed.material_update.must_keep_events`, `seed.narrative_spine`, and
`source_material` must map to a page, scene, dialogue line, visual object, or
narration beat.

If a source beat is compressed, `where_preserved` should say how its meaning is
kept. If a source beat is unsafe or private, put that reason in `risk_notes`
instead of silently omitting it.

## Beat Requirements

Each `structure` beat must include:

- `story_event`: what changes in the story.
- `visual_action`: what the reader can see on the page.
- `emotional_shift`: how the moment changes the character state.

Avoid beats that are only "explains", "realizes", "thinks", or "summarizes".
If a character realizes something, pair it with a visible action such as
pausing over a quote, deleting a slide title, circling a phrase, turning a
laptop toward someone, or looking away from the screen.

## Dialogue Rules

- Keep most lines under 18 Chinese characters.
- Let each character's voice follow the character table.
- Use no more than one memorable line per story.
- Leave room for silent panels; not every page needs dialogue.
- Do not put long insight explanations into character speech.
