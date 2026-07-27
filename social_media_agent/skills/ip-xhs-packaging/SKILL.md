---
name: ip-xhs-packaging
description: Create Xiaohongshu title options, post copy, hashtags, and cover text from an approved IP comic script and generated comic page records.
---

# IP XHS Packaging Skill

## Purpose

Package an approved IP workplace comic into Xiaohongshu publishing copy. The
output should support a human editor preparing the post, not replace final
editorial judgment.

One script corresponds to one Xiaohongshu image post. All `comic_pages` in the
input are pages inside the same post, ordered by page number; they are not
separate posts.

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
- Treat all `comic_pages` as one complete multi-image Xiaohongshu post. Do not
  create separate titles, cover copy, or post bodies for individual pages.
- Base the title, cover text, and post body on the whole story arc across all
  ready pages: opening hook, middle explanation or turn, and ending beat.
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

## XHS Title Strategy

Generate titles by matching the whole comic story to several Xiaohongshu
attention mechanisms. Do not generate eight variants of the same question.
Cover at least three of these mechanisms when the story supports them:

- Identity entry: make the audience recognize their own situation, such as
  newcomers, workplace people, interns, first-job anxiety, or "I just joined".
- Curiosity gap: reveal that something is odd or unresolved, but do not give the
  full answer in the title.
- Cognitive contrast: use the story's central contradiction or analogy, such as
  "high-end custom" versus "mass production", only if it appears in the comic.
- Scene condition: anchor the title in a concrete moment, such as first day,
  first meeting, first question, first time understanding the business.
- Reversal aftertaste: use "I thought I understood, but..." when the ending
  leaves half-understanding, embarrassment, or quiet humor.
- Character hook: use a recurring character's behavior only when it is a real
  story beat, such as a silent CEO, a sharp director, or a narrator's awkward
  reaction.

Title quality rules:

- Prefer short titles. Aim for about 12-20 Chinese characters when possible; a
  slightly longer title is acceptable only when the story detail is necessary.
- The title should create a reason to open the post, not summarize the answer.
- Avoid generic viral words: 爆款, 必看, 震惊, 狠狠, 天花板, 封神, 绝了,
  普通人必学.
- Avoid corporate slogans and product claims. The title should feel like a
  person sharing a workplace comic, not a company press release.
- Do not invent numbers, outcomes, credentials, or audience identities that are
  not supported by the comic.
- Pick `recommended_title` from the options because it best matches the story,
  not because it sounds the loudest.

## Cover And Body

`cover_text`, `recommended_title`, and `post_body` must work together:

- Do not repeat the title as cover text. The cover text should be shorter and
  more visual, usually a question, a quoted line, or the central confusion.
- The cover text should match the first page or the strongest visual page. If a
  later page has the clearest visual metaphor, mention that in `publishing_notes`.
- The first paragraph of `post_body` must stand alone. Do not assume the reader
  has carefully read the title.
- Do not open by explaining the brand, the company, or the product. Open from the
  character's situation or confusion.

Use this default body structure unless the comic clearly needs another rhythm:

1. One human reaction after reading the comic: confused, amused, awkward,
   suddenly understood a little, or still half-understanding.
2. One short reflection that connects the comic to a real workplace feeling.
3. Optional light tail beat: a small character aftertaste, callback, or quiet
   joke.

Body style rules:

- Keep the post body compact, usually 60-140 Chinese characters.
- Preserve the comic's soft, observational voice. It can be lightly funny, but
  should not become a marketing account or motivational account.
- One post should have one core mechanism. If the comic contains several ideas,
  compress the secondary ones so they support the main beat.
- Prefer concrete story words from the pages over abstract summary words.
- Do not add a long lesson at the end. Let the comic breathe.
- Avoid overexplaining AI, consulting, insight, or business concepts. Explain
  only enough for the reader to understand the story beat.
- Do not retell the comic page by page. The reader should understand the story
  by swiping through the images; `post_body` should only add an aftertaste,
  feeling, or small personal aside.
- Do not summarize the full plot in the body. If a line already appears clearly
  in the comic, avoid repeating it unless it is used as a short emotional echo.
- Avoid introducing background facts that are not visible in the comic pages or
  script dialogue. Extra context can make the post feel written by an account
  operator rather than by a living narrator.

## Publishing Notes And Risks

- `publishing_notes` should tell the editor which page works best as the cover,
  which title mechanism is recommended, and whether any visual page must be
  checked before publishing.
- `risk_notes` should flag unsupported claims, over-marketing tone, title/body
  mismatch, sensitive wording, or a title that gives away the entire joke.
- If `comic_pages` is empty or clearly incomplete, return a risk note instead of
  pretending the post is ready.
