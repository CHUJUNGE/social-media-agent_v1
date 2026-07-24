# Social Media Agent v1 Implementation Plan

## 1. Project Goal

This project builds a local-first agent workflow for MindSight social media production.

The first production workflow is for the official brand account:

1. A Feishu Base topic record changes to `确认制作`.
2. The local workflow reads the topic, related materials, and selected Canva template.
3. A chain of Skill-based agents analyzes materials, writes content, adjusts wording, and structures Canva fields.
4. The system exports an Excel file that can be imported into Canva Bulk Create.
5. The result is written back to Feishu and sent to humans for Canva review.

The second workflow, for the IP account, will reuse the same orchestration and Skill mechanism after the official-account MVP is stable.

The implementation should start without a backend service. The first milestone is a local CLI workflow that can run end to end from real or mocked Feishu data.

## 2. Guiding Decisions

- Start with the official-account workflow before the IP-account workflow.
- Use a local Python CLI first; add FastAPI, queues, and cloud deployment later.
- Use Feishu Base as the source of truth for topics, materials, task state, and output links.
- Store material originals in Feishu Base attachments or links.
- Use Canva Excel import as the first Canva integration path.
- Do not automate Canva browser operations or Canva API creation in v1.
- Implement agents as chainable Skills, not as one large prompt.
- Pass structured JSON artifacts between Skills.
- Keep Feishu, file upload, Excel export, and notification logic in the orchestrator, not inside Skills.

## 3. Phase Roadmap

### Phase 0: Repository and Local Foundations

Goal: create a minimal project structure that can run locally.

Deliverables:

- Python project skeleton.
- `.env.example` for local secrets.
- CLI entrypoint, for example:

```bash
python -m social_media_agent run-topic --topic-record-id <record_id>
python -m social_media_agent scan --status 确认制作
```

- Local `data/` or `runs/` directory for generated JSON artifacts and Excel files.
- Basic logging and task run IDs.

Recommended initial structure:

```text
social-media-agent_v1/
  docs/
    implementation-plan.md
  social_media_agent/
    __init__.py
    cli.py
    config.py
    orchestrator/
    integrations/
    skills/
    schemas/
    excel/
    storage/
  tests/
  pyproject.toml
  .env.example
```

### Phase 1: Local Mock Workflow

Goal: prove the agent chain and Canva Excel output without Feishu API dependency.

Input:

- Mock topic JSON.
- Mock material JSON.
- Mock Canva template schema JSON.

Process:

1. Load a topic marked `确认制作`.
2. Load related materials.
3. Run material digest if needed.
4. Run official writing.
5. Run MindSight wording adjustment.
6. Run Canva Excel structuring.
7. Generate Excel.
8. Save all intermediate JSON artifacts under one task run folder.

Output:

```text
runs/
  <task_id>/
    input_topic.json
    input_materials.json
    material_digest.json
    writing_draft.json
    wording_final.json
    canva_fields.json
    canva_bulk_create.xlsx
    task_summary.json
```

Acceptance criteria:

- The workflow runs from one command.
- Each step produces valid JSON.
- Failed steps stop the chain and write an error summary.
- The generated Excel can be manually imported into Canva Bulk Create.

### Phase 2: Feishu Base API Integration

Goal: run the same local workflow against the real Feishu Base.

Required Feishu setup:

- A Feishu self-built app.
- App credentials stored in local `.env`.
- API permissions for reading and writing Base records.
- Permission to read attachments or links used by the material library.

Core integration modules:

- `FeishuAuthClient`: obtains and refreshes tenant access token.
- `FeishuBaseClient`: reads records, fields, tables, and writes output fields.
- `FeishuAttachmentClient`: downloads or resolves material attachments when needed.
- `FeishuNotifier`: sends review messages to a Feishu group bot.

Local commands:

```bash
python -m social_media_agent inspect-base
python -m social_media_agent scan --status 确认制作
python -m social_media_agent run-topic --topic-record-id <record_id>
```

Acceptance criteria:

- The app can inspect the current Base schema.
- Field mappings can be configured without hardcoding every field name in business logic.
- A real topic record can be processed locally.
- Output Excel link, task status, and error message can be written back to Feishu.

### Phase 3: Official Account MVP

Goal: make the official-account workflow usable by the team.

Trigger:

- Local CLI scan in v1:

```bash
python -m social_media_agent scan --status 确认制作
```

Later deployment trigger:

- Feishu Webhook event when a topic record changes.

Workflow:

1. Read topic record.
2. Confirm the record has not already been processed.
3. Read related materials.
4. Read selected Canva template schema.
5. Run Skill chain.
6. Export Canva Excel.
7. Upload or attach Excel result.
8. Update topic status to `待Canva验收`.
9. Send Feishu group notification.

Recommended topic statuses:

- `待筛选`
- `确认制作`
- `生成中`
- `待Canva验收`
- `已验收`
- `发布完成`
- `生成失败`

Acceptance criteria:

- Duplicate runs do not create duplicate production outputs unless forced.
- Human editors can see the current task status in Feishu.
- The Feishu group message includes topic name, platform, Canva template, Excel output, and required human action.

### Phase 4: Docker and Alibaba Cloud Deployment

Goal: deploy the stable local workflow to the company Alibaba Cloud server.

Services:

- `api`: FastAPI service for Feishu Webhook and health checks.
- `worker`: background task runner.
- `redis`: queue and short-lived locks.
- `postgres`: task state, idempotency keys, and run metadata.
- `nginx` or `caddy`: HTTPS reverse proxy.

Webhook behavior:

1. Receive Feishu event.
2. Verify request signature.
3. Parse record change event.
4. If relevant status changed to `确认制作`, enqueue task.
5. Return quickly.

Worker behavior:

1. Load task by record ID.
2. Acquire idempotency lock.
3. Run the same Skill chain used by the local CLI.
4. Persist artifacts.
5. Write results to Feishu.
6. Notify human reviewers.

Acceptance criteria:

- Webhook returns quickly and does not run long LLM calls inline.
- Worker can retry failed tasks.
- Task logs can be inspected.
- Secrets are provided via environment variables, not committed to Git.

### Phase 5: IP Account Workflow

Goal: build a separate IP-account comic workflow on the same Skill runner and
Feishu orchestration foundations.

IP workflow:

1. Human enters story materials into the IP Base.
2. Story seed Skill turns raw materials into 3-5 candidate story seeds.
3. Human selects one story seed.
4. Comic script Skill writes a readable script for human review.
5. Human confirms the script for comic production.
6. Comic brief Skill converts the script into 9-12 Xiaohongshu pages, with two panels per page.
7. Image generation or human design produces the comic images from panel briefs.
8. XHS packaging Skill outputs title options, recommended title, post body, hashtags, and cover text.
9. Human reviews and publishes.

Additional Skills:

- `ip-story-seed`
- `ip-comic-script`
- `ip-comic-brief`
- `ip-xhs-packaging`

The IP workflow should have its own Feishu mapping and commands. It should not
share the official-account topic/material/Canva tables because the state model,
human checkpoints, and outputs are different.

See `docs/ip-account-workflow.md` for the concrete table design, statuses, and
first local CLI slice.

## 4. Skill-Based Agent Design

### 4.1 Core Rule

Each agent is implemented as one Skill.

A Skill should describe one repeatable production capability, such as material digestion or wording adjustment. It should not contain Feishu API code, Canva upload code, queue code, or deployment logic.

The orchestrator calls Skills in sequence and passes each Skill a structured input object. Each Skill returns a structured output object. The orchestrator validates the output before moving to the next Skill.

### 4.2 Official Account Skills

#### `material-digest-skill`

Purpose:

- Convert raw materials into reusable structured knowledge.

Input:

- Material title.
- Material type.
- Material text or extracted content.
- Source link or attachment metadata.
- Project, brand, category, or campaign tags if available.

Output:

- Summary.
- Tags.
- Core insights.
- Evidence points.
- Quotable sentences.
- Data points.
- Image candidates.
- Risk notes.

#### `topic-generation-skill`

Purpose:

- Generate candidate social topics from the material library.

Input:

- A batch of material digests.
- Account positioning.
- Target platforms.
- Recent production history if available.

Output:

- Candidate topics.
- Recommended platform and content type.
- Suggested angle.
- Related materials.
- Reason for recommendation.

#### `official-writing-skill`

Purpose:

- Write a complete draft for an approved official-account topic.

Input:

- Topic record.
- Related material digests.
- Target platform.
- Content type.
- Human notes.
- Selected Canva template constraints.

Output:

- Content thesis.
- Outline.
- Full draft.
- Evidence map.
- Suggested visual direction.
- Claims requiring human review.

#### `mindsight-wording-skill`

Purpose:

- Rewrite the draft into MindSight official tone.

Input:

- Writing draft.
- Platform.
- Content type.
- Brand voice guide.
- Page or field-level word limits.

Output:

- Final wording.
- Shortened alternatives if needed.
- Per-page or per-field length statistics.
- Wording changes summary.
- Risk notes.

#### `canva-excel-structuring-skill`

Purpose:

- Convert final wording into Canva Bulk Create fields.

Input:

- Final wording.
- Canva template schema.
- Image candidates.
- Platform and content type.

Output:

- Structured Canva field JSON.
- Excel rows.
- Missing field warnings.
- Image mapping.

#### `qa-notification-skill`

Purpose:

- Generate the human review message.

Input:

- Topic record.
- Task summary.
- Excel output link.
- Canva template link.
- Warnings and errors.

Output:

- Feishu group message.
- Human review checklist.

### 4.3 Skill Folder Design

Recommended folder shape:

```text
social_media_agent/
  skills/
    material-digest/
      SKILL.md
      references/
        input.schema.json
        output.schema.json
        examples.md
    official-writing/
      SKILL.md
      references/
        input.schema.json
        output.schema.json
        examples.md
    mindsight-wording/
      SKILL.md
      references/
        input.schema.json
        output.schema.json
        voice-guide.md
        examples.md
    canva-excel-structuring/
      SKILL.md
      references/
        input.schema.json
        output.schema.json
        examples.md
```

`SKILL.md` should stay concise. Long brand rules, platform rules, examples, and schemas should live in `references/`.

### 4.4 Skill Handoff Format

All chain steps should use the same envelope:

```json
{
  "task_id": "string",
  "workflow": "official_account",
  "step": "official-writing",
  "input": {},
  "output": {},
  "sources": [],
  "warnings": [],
  "errors": [],
  "created_at": "ISO-8601"
}
```

Rules:

- Downstream Skills read upstream `output` and `sources`, not free-form logs.
- Every output must pass JSON Schema validation.
- If a Skill cannot produce a safe result, it must return an error instead of fabricating missing details.
- The orchestrator saves every step artifact before starting the next step.

## 5. Feishu Base Design

The existing Feishu Base should be reused if possible. The implementation should first inspect the real field names through the Feishu API and then create a mapping config.

### 5.1 Recommended Tables

#### Material Library

Suggested fields:

- `素材标题`
- `素材类型`
- `附件/链接`
- `项目/品牌`
- `来源`
- `摘要`
- `标签`
- `核心观点`
- `证据`
- `可用图片`
- `处理状态`
- `更新时间`

#### Topic Table

Suggested fields:

- `选题`
- `状态`
- `内容类型`
- `目标平台`
- `Canva模板`
- `关联素材`
- `补充要求`
- `负责人`
- `生成结果`
- `Excel附件`
- `错误信息`
- `最近任务ID`

#### Canva Template Table

Suggested fields:

- `模板名称`
- `平台`
- `内容类型`
- `Canva模板链接`
- `字段Schema`
- `页数`
- `字数限制`
- `示例Excel`

#### Production Task Table

Suggested fields:

- `任务ID`
- `选题记录ID`
- `工作流`
- `阶段`
- `状态`
- `输入快照`
- `输出链接`
- `错误信息`
- `开始时间`
- `结束时间`

### 5.2 Field Mapping

Do not hardcode field IDs directly in agent logic.

Use a config file:

```yaml
feishu:
  base_app_token: "..."
  tables:
    topics:
      table_id: "..."
      fields:
        title: "选题"
        status: "状态"
        content_type: "内容类型"
        platform: "目标平台"
        canva_template: "Canva模板"
        materials: "关联素材"
        requirements: "补充要求"
        excel_output: "Excel附件"
        error: "错误信息"
```

The first real Feishu integration task should generate or validate this mapping from the live Base schema.

## 6. Canva Excel Design

The Canva integration in v1 only generates Excel for Bulk Create.

Each Canva template should have a schema that defines the fields expected by Canva.

Example:

```json
{
  "template_name": "official_xhs_carousel_v1",
  "platform": "xiaohongshu",
  "content_type": "carousel",
  "fields": [
    {
      "name": "cover_title",
      "required": true,
      "max_chars": 24
    },
    {
      "name": "page_1_title",
      "required": true,
      "max_chars": 18
    },
    {
      "name": "page_1_body",
      "required": true,
      "max_chars": 80
    },
    {
      "name": "image_1_url",
      "required": false
    }
  ]
}
```

The Excel exporter should:

- Use the template schema as the source of truth.
- Fail if required fields are missing.
- Warn if fields exceed character limits.
- Keep column names stable and exactly aligned with Canva template field names.

## 7. Local Configuration

`.env.example` should include:

```env
MODEL_API_KEY=
MODEL_BASE_URL=
MODEL_NAME=

FEISHU_APP_ID=
FEISHU_APP_SECRET=
FEISHU_BASE_APP_TOKEN=

FEISHU_GROUP_BOT_WEBHOOK=

RUNS_DIR=./runs
LOG_LEVEL=INFO
```

Local secrets must not be committed.

## 8. Error Handling and Idempotency

Each task run should have:

- `task_id`
- Feishu topic record ID.
- Workflow name.
- Input snapshot.
- Current step.
- Status.
- Error message if failed.

Rules:

- If a topic is already `生成中`, skip unless forced.
- If a topic already has a completed `最近任务ID`, skip unless forced.
- If a Skill output fails schema validation, stop the chain.
- Always write a failure summary to local artifacts.
- When Feishu is connected, write the error back to the topic record.

## 9. Testing Plan

### Unit Tests

- Config loading.
- Feishu field mapping.
- JSON schema validation.
- Skill handoff envelope validation.
- Canva Excel column generation.
- Character limit warnings.

### Integration Tests

- Mock official-account topic run.
- Mock failed Skill output.
- Mock missing Canva required field.
- Mock duplicate topic run.

### Manual Acceptance Tests

- Run one real Feishu topic from local CLI.
- Confirm JSON artifacts are saved.
- Confirm Excel imports into Canva Bulk Create.
- Confirm Feishu topic status and output fields update correctly.
- Confirm Feishu group notification contains the correct review links.

## 10. Immediate Next Tasks

1. Create Python project skeleton.
2. Add `.env.example`.
3. Add mock input fixtures for one official-account topic.
4. Implement JSON artifact envelope and schema validation.
5. Implement local Skill runner abstraction.
6. Implement mock official-account chain.
7. Implement Canva Excel exporter.
8. Test one end-to-end local run.
9. Add Feishu Base schema inspection.
10. Connect real Feishu read/write after credentials are available.
