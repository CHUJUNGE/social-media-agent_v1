---
name: ip-xhs-packaging
description: Create Xiaohongshu title options, post copy, hashtags, and cover text from an approved IP comic script and generated comic page records.
---

# IP XHS Packaging Skill

## Purpose

Package an approved IP workplace comic into Xiaohongshu publishing copy. The
output should support a human editor preparing the post, not replace final
editorial judgment.

## Input

Read a JSON object with:

- `script`: script record from the Scripts table
- `comic_pages`: page records from the Comic Panels table
- `characters`: active character records from Feishu character table
- `target_audience`
- `publishing_goal`
- `forbidden_words`
- `recent_titles`

## Output

Return JSON only:

```json
{
  "title_options": ["string"],
  "recommended_title": "string",
  "cover_text": "string",
  "post_body": "string",
  "hashtags": ["string"],
  "publishing_notes": ["string"],
  "risk_notes": ["string"]
}
```

## Rules

- Follow the loaded series bible, character bible, and story rules.
- Treat `characters` from the payload as the latest source of truth when it
  conflicts with bundled reference notes.
- Return 5-8 title options.
- Titles should fit Xiaohongshu browsing behavior without becoming clickbait.
- The recommended title must match the actual comic content.
- Keep `cover_text` short enough for image cover use.
- Use hashtags that describe content, character, mood, or genre.
- Mention AI, insight, startup, or workplace only when the comic actually
  foregrounds those elements.
- Preserve the soft workplace-comic tone; do not write like a corporate account.
- Do not overpromise life advice, medical effects, money outcomes, or certainty.
- Avoid repeating `recent_titles` if provided.

