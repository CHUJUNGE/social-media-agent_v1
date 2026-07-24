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

## Output

Return JSON only:

```json
{
  "comic_title": "string",
  "page_count": 10,
  "global_style": "string",
  "character_consistency": ["string"],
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
- Each page must contain exactly two panels.
- Every panel must be drawable as one image region.
- Keep character identity consistent across all pages.
- Default every image prompt to black-and-white simple line art.
- Include each character's key visual marker and behavior cue in prompts.
- Put only short text on images; long copy belongs in Xiaohongshu post body.
- The first page must work as a cover or strong opening hook.
- The final page must give emotional closure or a clear cliffhanger.
- Avoid impossible prompts such as many actions happening in one panel.
- Do not include copyrighted character names or artist names unless the input explicitly allows them.

