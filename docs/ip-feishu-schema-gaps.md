# IP Feishu Schema Gaps

Inspected Base:

- title: IP content operations base
- app token: `N5EhbEk2FaOfYis5L3kcAhbmn3g`
- wiki node token: `OU9iwF2Zqir1KhkAcLycV64enNh`

Existing tables:

- `characters`: mapped to the existing character table.
- `story_materials`: mapped to the existing story material table.
- `story_seeds`: mapped to the existing story seed table.

Missing tables for the planned workflow:

- `scripts`
- `comic_panels`
- `xhs_publishing`

Recommended additions to `story_materials`:

- `material_title`: optional readable title for the material.
- `emotion_keywords`: optional tone guide.
- `forbidden_content`: content that must not appear.
- `reference_links`: optional links or references.
- `seed_result_json`: full seed agent response.
- `error`: workflow error write-back.

Recommended additions to `story_seeds`:

- `source_material`: link to the source material record.
- `adoption_status`: selection status, with values like pending/adopted/not adopted.
- `seed_json`: full story seed JSON.
- `script_json`: full script JSON after script generation.
- `error`: workflow error write-back.

Recommended `scripts` fields:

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

Recommended `comic_panels` fields:

- `page_id`
- `source_script`
- `page_number`
- `page_purpose`
- `page_text`
- `panel_1_description`
- `panel_1_prompt`
- `panel_1_negative_prompt`
- `panel_1_image`
- `panel_1_image_local_path`
- `panel_2_description`
- `panel_2_prompt`
- `panel_2_negative_prompt`
- `panel_2_image`
- `panel_2_image_local_path`
- `dialogue_or_caption`
- `layout_notes`
- `character_consistency`
- `image_generation_model`
- `image_generation_result_json`
- `status`
- `error`

Recommended `xhs_publishing` fields:

- `publish_id`
- `source_script`
- `source_pages`
- `title_options`
- `recommended_title`
- `cover_text`
- `post_body`
- `hashtags`
- `publishing_notes`
- `risk_notes`
- `status`

