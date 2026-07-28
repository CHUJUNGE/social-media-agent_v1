# IP Account Comic Workflow

This workflow is separate from the official-account Canva workflow. It is built
for an IP account that turns human-provided story materials into Xiaohongshu
comic posts.

## Data Flow

The model should not fetch Feishu records by itself. The orchestrator reads
Feishu, builds a clean JSON payload, calls the relevant Skill, validates the
Skill output, and writes records back to Feishu.

```text
Character Table + Story Material Table
  -> ip-story-seed
  -> Story Seeds Table
  -> human chooses seed
  -> ip-comic-script
  -> Scripts Table
  -> human approves script
  -> ip-comic-brief
  -> Comic Panels Table
  -> gpt-image-2 image worker with character reference images and style text
  -> Comic Panels Table image fields
  -> human marks every page in the script ready for publish
  -> ip-xhs-packaging
  -> XHS Publishing Table
```

## Required Feishu Tables

### Character Table

Purpose:

- source of truth for cast behavior, voice, visual identity, and writing restrictions
- supports launching with three characters and adding the remaining four later

Logical fields:

- `character_id`
- `name`
- `company_role`
- `story_role`
- `one_sentence_persona`
- `personality_keywords`
- `speaking_style`
- `common_lines`
- `forbidden_tone`
- `primary_strength`
- `secondary_strength`
- `best_scenes`
- `story_types`
- `gender_presentation`
- `age_feel`
- `do_not_write_as`
- `launch_priority`
- `notes`
- `outfit_style`
- `signature_item`
- `height`
- `common_expressions`
- `full_body_reference_image`

`full_body_reference_image` should be a Feishu attachment field. The image
worker downloads it before calling the image API. Global visual style is provided
as text in configuration or image-worker parameters instead of a separate Feishu
reference table.

### Story Materials Table

Human input starts here.

Logical fields:

- `material_id`
- `material_title`
- `raw_story_material`
- `material_type`
- `target_characters`
- `setting_notes`
- `emotion_keywords`
- `forbidden_content`
- `reference_links`
- `status`
- `seed_result_json`
- `error`

Statuses:

- `pending_seed`
- `seed_generating`
- `pending_seed_selection`
- `seed_failed`

### Story Seeds Table

One material can produce multiple seeds. Humans choose one seed before script
generation.

Logical fields:

- `seed_id`
- `seed_title`
- `source_material`
- `one_sentence_story`
- `core_conflict`
- `character_relationship`
- `emotional_arc`
- `visual_hook`
- `why_it_works_for_xhs`
- `suggested_length_pages`
- `risk_notes`
- `adoption_status`
- `status`
- `seed_json`
- `script_json`
- `error`

Statuses:

- `candidate`
- `confirmed_for_script`
- `script_generating`
- `pending_script_review`
- `script_failed`

Adoption values:

- `pending`
- `adopted`
- `not_adopted`

### Scripts Table

Readable script for human review.

Logical fields:

- `script_id`
- `script_title`
- `source_seed`
- `source_material`
- `logline`
- `story_summary`
- `characters_json`
- `structure_json`
- `full_script`
- `dialogue_json`
- `recommended_pages`
- `review_notes`
- `status`
- `brief_json`
- `error`

Statuses:

- `pending_script_review`
- `confirmed_for_comic`
- `brief_generating`
- `pending_image_generation`
- `brief_failed`

### Comic Panels Table

One record should represent one Xiaohongshu page with two panel specs. This is
easier for human review than one record per panel.

Logical fields:

- `page_id`
- `source_script`
- `page_number`
- `page_purpose`
- `page_text`
- `page_prompt`
- `page_negative_prompt`
- `page_image`
- `page_image_local_path`
- `panel_1_description`
- `panel_1_prompt`
- `panel_1_negative_prompt`
- `panel_2_description`
- `panel_2_prompt`
- `panel_2_negative_prompt`
- `dialogue_or_caption`
- `layout_notes`
- `character_consistency`
- `image_generation_model`
- `image_generation_result_json`
- `status`
- `error`

Statuses:

- `pending_image_generation`
- `image_generating`
- `pending_human_retouch`
- `ready_for_publish`
- `image_failed`

### XHS Publishing Table

Logical fields:

- `publish_id`
- `source_script`
- `source_pages`
- `title_options`
- `recommended_title`
- `post_body`
- `hashtags`
- `publishing_notes`
- `risk_notes`
- `status`

Statuses:

- `pending_packaging`
- `pending_review`
- `ready_to_publish`
- `published`

## Agent Chain

### 1. Story Seed Agent

Trigger:

```text
Story Materials.status = pending_seed
```

Orchestrator input:

- one story material record
- active character records
- recent seed titles for duplicate avoidance

Write-back:

- create one record in Story Seeds
- classify `primary_structure`, `secondary_structure`, and `has_ai`
- update Story Materials.status to `pending_seed_selection`

Human action:

- review the single story seed
- move it to `confirmed_for_script` when it is ready for scripting

### 2. Comic Script Agent

Trigger:

```text
Story Seeds.status = confirmed_for_script
Story Seeds.adoption_status = adopted
```

Orchestrator input:

- adopted seed record
- linked source material
- active character records
- human review notes if any

Write-back:

- create one record in Scripts
- update Story Seeds.status to `pending_script_review`
- store full script JSON in Story Seeds.script_json

Human action:

- read and revise the script if needed
- move Scripts.status to `confirmed_for_comic`

### 3. Comic Brief Agent

Trigger:

```text
Scripts.status = confirmed_for_comic
```

Orchestrator input:

- approved script record
- active character records
- visual reference rules
- image model notes

Write-back:

- create 9-12 page records in Comic Panels
- update Scripts.status to `pending_image_generation`
- store full brief JSON in Scripts.brief_json

Human action:

- review panel plan
- either approve automated image generation or draw manually
- attach final image files back to Comic Panels when manual drawing is used

### 4. Image Generation Worker

Trigger:

```text
Comic Panels.status = pending_image_generation
```

Model:

```text
OPENAI_IMAGE_BASE_URL = https://api.chatanywhere.tech/v1
OPENAI_IMAGE_MODEL = gpt-image-2
```

Worker input:

- one Comic Panels page record
- page prompt and page negative prompt
- panel 1 and panel 2 prompts as fallback/debug context
- character consistency notes
- global observational black-and-white pen sketch / old children's-book line
  drawing style
- character reference attachments from the Character Table
- style text: loose light pen lines, broken contours, natural asymmetry, minimal
  details, small simple eyes, restrained slightly absent-minded expressions,
  lots of white space, anthropomorphic animal characters with human clothing,
  not overly cute
- background rule: use only story-relevant background cues, such as a simple
  computer desk, laptop, whiteboard corner, or screen rectangle; do not draw a
  full office unless the location is important to the plot
- strict character identity rule: match the uploaded full-body reference image
  exactly for animal head structure, face shape, body proportion, signature
  item, and core identity; clothing and non-signature accessories may change
  when the story scene requires it

API behavior:

- prefer the OpenAI-compatible image edit/reference endpoint when reference
  images are available:
  `POST {OPENAI_IMAGE_BASE_URL}/images/edits`
- use the image generation endpoint only as fallback when there are no reference
  images:
  `POST {OPENAI_IMAGE_BASE_URL}/images/generations`
- pass `model = OPENAI_IMAGE_MODEL`
- pass `prompt` from the Comic Panels page-level prompt field
- pass `n = 1`
- request one page image at a time so failed pages can be retried cleanly
- download Feishu character reference attachments to a task-local directory
  before the API call
- store returned image bytes/base64 as local files before Feishu write-back
- use optional output parameters, such as `size` and `quality`, only after the
  provider confirms support for `gpt-image-2`

Write-back:

- generate one complete 3:4 Xiaohongshu page image per Comic Panels record
  with exactly two panels inside the same image
- save raw image files under `IMAGE_OUTPUT_DIR`
- write local image paths to Comic Panels
- upload images to Feishu attachment/image fields when Feishu upload support is enabled
- write `image_generation_model`
- write `image_generation_result_json`
- set Comic Panels.status to `pending_human_retouch`

Retry rule:

- retry per page, not per whole script
- never regenerate pages already marked `ready_for_publish` unless forced
- preserve previous image paths in result JSON for audit

### 5. XHS Packaging Agent

Trigger:

```text
All Comic Panels records for the same script have status = ready_for_publish
```

Orchestrator input:

- script record
- comic page records
- active character records
- recent titles if available

Write-back:

- create or update one XHS Publishing record for the whole script
- never create one publishing record per page
- write title options, recommended title, short human-feeling post body,
  hashtags, publishing notes, risk notes

Body rule:

- the images carry the story
- the post body should add a short human reaction or aftertaste, not retell the
  comic page by page

## Status Machine

```text
Story Materials: 待分析 -> 已生成种子
Story Seeds: 可写脚本 -> 待审核
Scripts: 确认生成漫画 -> 待生成图片
Comic Panels: 待生成图片 -> 图片生成中 -> 待人工修图
Comic Panels: 待人工修图 -> 待发布
XHS Publishing: 待包装 -> 待审核 -> 可发布 -> 已发布
```

Packaging is gated at the script level: when one page becomes `待发布`, the
orchestrator must check every page with the same `关联脚本`. It starts packaging
only after all of them are `待发布`.

## First Implementation Slice

Start with local CLI commands before automating image generation:

```bash
python -m social_media_agent.cli ip-seed --material-record-id <record_id> --mapping config/feishu_mapping_ip.json
python -m social_media_agent.cli ip-script --seed-record-id <record_id> --mapping config/feishu_mapping_ip.json
python -m social_media_agent.cli ip-brief --script-record-id <record_id> --mapping config/feishu_mapping_ip.json
python -m social_media_agent.cli ip-generate-images --script-record-id <record_id> --mapping config/feishu_mapping_ip.json
python -m social_media_agent.cli ip-package --script-record-id <record_id> --mapping config/feishu_mapping_ip.json
```

Use the local orchestrator when you want the system to decide the next step for
one script:

```bash
python -m social_media_agent.cli ip-next --script-record-id <record_id>
```

By default it only prints the plan. Add `--execute` to run exactly one next step:

```bash
python -m social_media_agent.cli ip-next --script-record-id <record_id> --execute
```

For image generation, add `--upload-to-feishu` when the generated page image
should be written back to the Feishu attachment field:

```bash
python -m social_media_agent.cli ip-next --script-record-id <record_id> --execute --upload-to-feishu
```

For local batch orchestration, use:

```bash
python -m social_media_agent.cli next-batch --scope ip --limit 3
```

This only prints the planned actions by default. Add `--execute` to run them:

```bash
python -m social_media_agent.cli next-batch --scope ip --limit 1 --execute
```

If an XHS publishing record already exists for a script, the orchestrator waits
for human review/publish instead of repeatedly packaging the same post.

The first version can write structured JSON and local image paths. The next
version should upload generated images into Feishu attachment/image fields after
the Feishu upload permission and field mapping are confirmed.
