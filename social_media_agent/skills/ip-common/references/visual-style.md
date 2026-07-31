# Visual Style

## Core Style

Use a casual observational black-and-white pen sketch style with an old
children's book line-drawing feeling.

Preferred style label:

- naturalistic character sketch
- simple hand-drawn line art
- black-and-white observational pen sketch
- quiet independent picture-book character draft

## Chinese Style Source

整体画风是随手观察式的黑白钢笔速写 / 童书线描风，也可以理解为
自然主义角色草图 + 简约手绘线稿。

画面气质应当朴素、安静、天然、略笨拙，带一点旧童书感和独立绘本感。

关键描述：

- 黑白钢笔随手线描。
- 线条松弛轻盈，略有断续。
- 轮廓不完全封闭，有停顿、断开和轻微重复，像边观察边画。
- 保留观察式速写的不准确感，左右不完全对称。
- 细节克制，毛发主要靠轮廓边缘的小折线和少量短线表现。
- 不使用大面积排线，不追求写实质感。
- 五官偏童真，但不是卡通夸张；眼睛小，鼻子简单，嘴角轻微向下。
- 表情安静、克制、略微呆滞、无辜或若有所思。
- 动物拟人化，但不萌化过度；有人的肩膀、衣领和神态，同时保留动物头部的真实结构。
- 主体偏小，留白很多，像私人手账、旅行笔记或旧童话书草图。

## Prompt Style Text

Use or adapt this in image prompts:

```text
black-and-white casual pen sketch, loose and light hand-drawn line art,
slightly broken and repeated contour lines, observational sketchbook feeling,
natural asymmetry, simple children's book line drawing, quiet independent
picture-book mood, minimal details, no heavy hatching, lots of white space,
small simple eyes, simple nose, subtly downturned mouth, restrained and
slightly absent-minded expression, anthropomorphic animal character with human
shoulders and clothing, preserving realistic animal head structure and species-
appropriate animal hands, paws, claws, hooves, feet, and limb endings, not human
hands or human feet, not overly cute, not polished, like a private travel
notebook character draft on white paper
```

## Format

- Xiaohongshu image post.
- 9-12 pages per story.
- Exactly two panels per page.
- Page 1 should work as a cover or immediate hook.
- Each panel should be simple enough for image generation or human drawing.
- Prefer large blank space around the subject.

## Background Rule

Backgrounds should serve the story beat, not show off the company space. Default
to minimal background cues:

- If a character is sitting at a workstation, show the character plus a simple
  computer desk, not the whole office.
- If a meeting matters, show a small table edge, laptop, whiteboard corner, or
  one speech bubble cue, not a full conference room.
- If an AI tool matters, show a simplified screen rectangle or small interface
  hint, not a detailed UI mockup.
- If the scene is about emotion or thinking, use blank space rather than
  decorative background.

Only expand the background when the location itself is important to the plot or
the user explicitly asks for a richer environment.

## Panel Prompt Requirements

Every image prompt should include:

- the prompt style text above, shortened if needed
- character name and defining visual cues
- species-specific limb wording whenever hands, feet, gestures, holding,
  typing, pointing, drawing, or notebooks are visible; do not use generic
  `hand`, `finger`, or `palm` without saying cat paw, dog paw, bear paw, claw,
  hoof, or the reference-specific limb shape
- only the necessary office or scene cue
- character action
- facial expression
- camera distance or composition
- short text overlay if needed
- no color unless explicitly requested

## Negative Prompt Defaults

Use or adapt these negative constraints:

- no photorealistic rendering
- no colorful anime rendering
- no glossy digital illustration
- no polished vector art
- no complex painterly shading
- no heavy cross-hatching
- no exaggerated cartoon cuteness
- no big shiny eyes
- no crowded background
- no detailed full office background unless the scene requires it
- no extra fingers
- no distorted face
- no unreadable text
- no copyrighted character

## Character Consistency

The character full-body reference image is authoritative. Generated characters
must match the uploaded full-body reference as closely as possible.

For every page, carry forward:

- character role
- age feel
- outfit style
- height or body proportion
- signature item
- common expression
- speaking style
- emotional state in this scene
- full-body reference image when available

Do not change:

- animal species or head shape
- face outline
- eye placement and eye style
- nose and mouth placement
- ear shape
- species-appropriate hands, paws, claws, hooves, feet, and limb endings
- hairstyle, fur outline, or head silhouette
- body proportion and height impression
- signature item

Clothing and non-signature accessories may change when the plot, scene, weather,
or office activity requires it. Even when clothing changes, keep the character's
body proportion, animal head structure, animal hand/foot anatomy, expression
temperament, and signature item consistent. Use species-specific limb endings:
cat characters should have rounded cat paw/mitten shapes with subtle paw or claw
cues; dog characters should have dog paw/mitten shapes; bear characters should
have broad bear paw shapes. A simplified opposable animal thumb or grasping paw
is allowed for holding objects, but do not replace animal paws, claws, hooves, or
feet with ordinary human five-finger hands, open human palms, human fingernails,
human shoes, or human feet unless the character reference itself clearly shows
that design.

Only change pose, gesture, gaze direction, expression intensity, clothing, and
non-signature accessories as required by the panel.

When prompt space is limited, still preserve this rule:

```text
match the uploaded full-body character reference exactly: same animal head
structure, same face shape, same body proportion, same species-appropriate
hands/paws/claws/hooves/feet, same signature item and core identity; clothing may
change only if the scene requires it
```

## Reference Image Usage

Use Feishu `角色表.全身参考图` attachments as the primary character identity
references. A downstream image worker may store or pass them under stable names
such as `R001_我_全身参考图`, but the file's role remains
`full_body_character_reference`.

For every generated panel with recurring characters:

- Pass the relevant character full-body reference images directly when the image
  API supports image references or image edits.
- If the image API only supports text generation, explicitly state the full-body
  reference match rule in the prompt and flag lower consistency confidence.
- Do not use style references, scene references, or previous generated pages as
  substitutes for the character full-body reference.
- Do not let a previous generated page overwrite the canonical appearance from
  the Feishu attachment.

When a panel has multiple characters, use only the references for characters
visible in that panel. Avoid sending all seven character references by default;
too many references can dilute identity and confuse composition.

## Text On Image

- Keep text short.
- Prefer one line of caption or one dialogue beat per panel.
- Long explanation belongs in post copy, not inside the image.
- The image model should render short readable Chinese text directly in the
  final comic page when the beat needs dialogue, a caption, or a sound effect.
- Separate top-panel and bottom-panel text with a newline or semicolon in
  `dialogue_or_caption`.
- Use `（拟声：啪）`, `（拟声：咚）`, `（拟声：叮）`, or another very short cue when the
  page needs a comic sound effect. Render it as expressive hand-lettering in
  the panel, near the action that caused the sound.
- Reserve text-safe composition space: upper-left or upper-right for speech
  bubbles, lower margin for captions, and side whitespace for sound effects or
  emphasis marks.
- Do not render page numbers, panel labels, UI text, long paragraphs, random
  tiny characters, signatures, or watermarks.

## Visual QA Checklist

Before accepting a panel prompt or generated image, check:

- The character matches the Feishu full-body reference in species/head shape,
  face outline, body proportion, species-appropriate hands/paws/claws/hooves/feet,
  and signature item.
- Clothing changes are justified by the scene and do not change identity.
- The expression stays quiet and restrained.
- The panel has one clear action and can be understood without long text.
- Background is minimal and serves the beat.
- No readable accidental text appears on screens, signs, or paper.
- Faces, hands, laptops, and signature items have room around them for later
  lettering.
