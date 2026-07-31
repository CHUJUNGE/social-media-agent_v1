---
name: ip-comic-brief
description: Convert an approved IP comic script record and Feishu character-table records into 9-12 Xiaohongshu image pages, with two comic panels per page and image generation prompts.
---

# IP Comic Brief Skill

## Purpose

Turn an approved script into a production brief for black-and-white simple-line
comic image generation. The output is page-level and panel-level JSON. Each
Xiaohongshu page contains exactly two panels.

The orchestrator handles Feishu reads, image generation, and Feishu writes. This
skill only returns structured JSON prompts and review notes.

## Input

Read a JSON object with:

- `script_record_id`
- `script`: approved script record from the Scripts table
- `characters`: active character records from Feishu character table
- `style_reference`
- `image_model_notes`
- `page_count`, default between `9` and `12`
- `panel_count_per_page`, default `2`
- `format`, default `xiaohongshu_image_post`
- Optional `page_numbers`: when present, generate only these page numbers while
  preserving continuity with the full script.

## Output

Return JSON only:

```json
{
  "comic_title": "string",
  "page_count": 10,
  "global_style": "string",
  "character_consistency": ["string"],
  "reference_manifest": [
    {
      "character_id": "string",
      "character_name": "string",
      "reference_type": "full_body_character_reference",
      "reference_name": "string",
      "feishu_attachment_field": "全身参考图",
      "usage": "direct_character_identity"
    }
  ],
  "pages": [
    {
      "page_number": 1,
      "page_purpose": "string",
      "page_text": "string",
      "panels": [
        {
          "panel_number": 1,
          "shot": "string",
          "visual_description": "string",
          "character_action": "string",
          "dialogue_or_caption": "string",
          "visible_characters": ["string"],
          "reference_images": ["string"],
          "lettering_safe_zone": "string",
          "image_prompt": "string",
          "negative_prompt": "string"
        },
        {
          "panel_number": 2,
          "shot": "string",
          "visual_description": "string",
          "character_action": "string",
          "dialogue_or_caption": "string",
          "image_prompt": "string",
          "negative_prompt": "string"
        }
      ],
      "layout_notes": "string"
    }
  ],
  "risk_notes": ["string"]
}
```

## Rules

- Follow the loaded series bible, character bible, visual style, and story rules.
- Treat `characters` from the payload as the latest source of truth when it
  conflicts with bundled reference notes.
- Produce 9-12 pages.
- If `page_numbers` is provided, return only those requested pages in `pages`;
  keep `page_count` as the full comic page count.
- Each page must contain exactly two panels.
- Every panel must be drawable as one image region.
- Every panel must have one job: `establishing`, `action`, `reaction`, `turn`,
  `insert`, `transition`, or `payoff`. Put the job in `visual_description` or
  `page_purpose`.
- Keep character identity consistent across all pages.
- Default every image prompt to the observational black-and-white pen sketch
  style from the visual-style reference.
- Include each character's key visual marker and behavior cue in prompts.
- Treat each character's `visual_identity_lock` as mandatory for every visible
  character. Do not infer species, facial structure, body shape, clothing, or
  signature items from the character name or story role. The uploaded full-body
  reference for that exact character is the identity source of truth. In
  particular, 小斗/R001 is a dog/canine character matching the uploaded 小斗
  reference, never a cat; 喵总监/R002 is the cat character; 熊总/R003 is the bear
  character.
- Treat uploaded full-body reference images as authoritative. The prompt must
  state that character appearance should match the reference exactly: same animal
  head structure, face shape, body proportion, species-appropriate animal hands,
  paws, claws, hooves, feet, signature item, and core identity. Clothing and
  non-signature accessories may change only when the scene requires it. Do not
  replace animal hands or feet with ordinary human five-finger hands, open human
  palms, human fingernails, human shoes, or human feet unless the reference image
  clearly uses that design. A simplified opposable animal thumb or grasping paw
  structure is allowed when needed to hold objects.
- Every `image_prompt` that shows a visible hand, gesture, phone-holding,
  typing, pointing, drawing, or notebook action must name the correct animal
  limb ending explicitly. Do not write generic `hand`, `finger`, or `palm`
  without species context. Use phrases such as `cat paw/mitten shape`,
  `dog paw/mitten shape`, or `broad bear paw`, depending on the visible
  character.
- Keep expressions quiet and restrained, not exaggerated or overly cute.
- Make character action and expression varied across pages. Do not repeat the
  same standing pose, hands-in-pockets pose, or neutral speaking pose for the
  same character across many panels.
- For recurring speaking characters, especially `喵总监`, choose a small
  story-relevant action in each appearance: adjusting glasses, lightly pointing
  at a laptop or notebook with a cat paw, holding a marker, turning halfway
  toward another character, pausing with one paw near the desk edge, leaning
  slightly to listen, tapping a screen, opening a notebook, or giving a small
  restrained reaction. Avoid making her repeatedly stand still with hands in
  pockets.
- For `熊总`, keep movement sparse and restrained. He can stay near the edge of
  the frame or slightly behind others, but vary the small prop/action when useful:
  holding a water cup, peeling an orange, twirling a pen, chewing gum, adjusting
  glasses, half-smiling, or watching quietly. Do not make him overly active or
  expressive.
- Give every visible character a micro-expression or body direction that serves
  the story beat, such as calm interest, slight curiosity, patient explanation,
  quiet hesitation, dazed listening, or tired amusement. Keep it subtle rather
  than theatrical.
- Preserve large white space and a sketchbook-like composition.
- Keep backgrounds minimal and functional. Include only props or setting cues
  needed for the story beat; do not draw the whole company office unless the
  location itself matters.
- Ask the image model to render only short Chinese text that belongs inside the
  comic: dialogue, caption strips, sound effects, and small expressive marks.
  Do not ask it to render long paragraphs, detailed UI text, page numbers, panel
  labels, signatures, or watermarks.
- Put only short text in `dialogue_or_caption`; long copy belongs in
  Xiaohongshu post body.
- Write `dialogue_or_caption` as exact on-image text. Use one line per panel,
  or separate the top and bottom panel text with a semicolon. Keep each panel to
  one dialogue/caption beat and no more than 14 Chinese characters when possible.
- When a panel needs a sound effect or comic energy mark, include it inline as
  `（拟声：啪）`, `（拟声：咚）`, or another very short Chinese sound cue. Use sound
  effects sparingly and only when the action clearly supports them. These sound
  effects should be rendered directly in the image as expressive hand-lettering.
- Mention desired text placement in `lettering_safe_zone` and
  `layout_notes`, such as `top-right speech bubble`, `bottom-left caption`, or
  `leave upper-left blank for sound effect`. Avoid placing text over faces,
  paws/hands, laptops, or signature items.
- The first page must work as a cover or strong opening hook.
- The final page must give emotional closure or a clear cliffhanger.
- Avoid impossible prompts such as many actions happening in one panel.
- Do not include copyrighted character names or artist names unless the input explicitly allows them.

## Reference Manifest

Build `reference_manifest` from the Feishu character records before page
prompts:

- `reference_type` is the role the file plays in generation. For character
  consistency, use `full_body_character_reference`.
- `reference_name` is a human-readable stable label, for example
  `R001_我_全身参考图`.
- `usage` should be `direct_character_identity` when the image should be passed
  directly to the image API as a reference image.

Only include characters who appear in this comic. If a character has no
`全身参考图`, still write a risk note and strengthen the text prompt with the
character table fields.

## Panel Contract

For every panel:

- Include one concrete pose, gesture, prop interaction, gaze direction, or
  micro-expression per visible character. Prefer small occupational actions and
  reactions over generic standing.
- Track action variety across the requested pages. If a character appeared in a
  previous page standing and speaking, use a different pose, prop, gaze, or
  interaction next time unless the script specifically requires repetition.

- Use exactly the characters present in this panel; do not list the whole cast.
- Include one visible action verb such as 坐下, 推电脑, 圈出一句话, 停住,
  递笔记本, 看向屏幕, 合上电脑, or 低头笑.
- Include camera distance: 远景, 中景, 近景, 特写, 插入镜头, or 过肩.
- Include continuity when useful: same scene push-in, next action beat,
  reaction shot, cause-effect, match cut, or scene transition.
- Keep dialogue/caption short enough to render clearly. Prefer one line
  per panel and no more than two short lines.
- Reserve `lettering_safe_zone` so rendered text does not cover faces, hands,
  laptops, or signature items.

If a panel cannot be drawn as a single still image, split or simplify it before
returning JSON.

## Prompt Assembly

Each `image_prompt` should be reproducible and ready for a gpt-image-2 style
image worker:

1. Start with the global visual style.
2. State the page/panel number and story beat.
3. List only visible characters and say to match their attached full-body
   reference exactly, including animal head, body proportion, and animal
   hands/paws/claws/hooves/feet.
4. State the action, expression, camera, and minimal setting.
5. State the required blank space or speech balloon area if text will be added
   later.
6. State the exact short Chinese text to render in speech bubbles, caption
   strips, or sound effects. If the panel is intentionally text-free, say so.

When a character appears, `reference_images` must include the matching
`reference_name` from `reference_manifest`.

## Output Length Budget

Keep the JSON compact enough to avoid truncation:

- `global_style` carries the full visual style. In each `image_prompt`, refer to
  it briefly as `black-and-white loose pen sketch, sketchbook whitespace`.
- Keep each `image_prompt` under 420 Chinese characters or 260 English words.
- Keep each `negative_prompt` under 180 Chinese characters or 120 English words.
- Keep `visual_description`, `character_action`, `lettering_safe_zone`, and
  `layout_notes` concise.
- Do not repeat the full character bible in every panel. Put identity rules in
  `character_consistency`, and in panel prompts only say which reference image to
  match exactly plus the scene action.
- Do not include explanatory prose outside JSON.

## Image Worker Expectations

The downstream image worker should:

- Save each final prompt as a prompt artifact or Feishu field before generation.
- Pass available `全身参考图` attachments as direct reference images to the image
  API when the provider supports image references or edits.
- Use pure generation only as a fallback when no reference image is available.
- Return generated image files or Feishu attachments to the comic table.
- Retry only failed pages/panels; do not regenerate accepted pages unless the
  script or visual contract changes.
