# Local Workflow

This is the current local workflow. The preferred path writes Canva-ready rows
back to Feishu. The old Excel export commands remain available for debugging.

## One-Command Pipeline

Run the Feishu workflow once:

```bash
python -m social_media_agent.cli run-pipeline
```

This command performs:

1. parse `素材表` records whose parse status is `待解析`
2. create candidate topics from parsed/adopted materials
3. write `选题表` records whose status is `确认制作` into the matching Canva export table

External material discovery is opt-in so it does not create new scouted rows every
time:

```bash
python -m social_media_agent.cli run-pipeline --with-scout
```

The scout uses the fixed company profile directions:

- AI products, AI tools, AI marketing, AI research
- consumer insight, user research, brand insight
- FMCG/new-consumption/category innovation trends

Priority industries:

- food and beverage
- apparel
- pets
- beauty/skincare

Scouted external materials are written as `已解析 + 待采用`. They will not enter
topic generation until `是否采用` is changed to `采用` in Feishu.

## Daily Material Scout

Run the external material scout once per day as a long-running process:

```bash
python -m social_media_agent.cli schedule-scout --time 09:00 --limit 8
```

Rules:

- `--limit` must be between `5` and `10`; default is `8`
- `--queries` defaults to `3`, matching the three fixed scout directions
- the scheduler uses the machine's local time
- it does not run immediately after startup unless `--run-on-start` is passed
- output materials are written to Feishu as `已解析 + 待采用`

Run once immediately and then keep the daily schedule:

```bash
python -m social_media_agent.cli schedule-scout --time 09:00 --limit 8 --run-on-start
```

Useful conservative test run:

```bash
python -m social_media_agent.cli run-pipeline --parse-limit 1 --candidate-limit 1 --write-limit 1
```

## 1. Prepare Feishu Topic

In `选题表`, set the topic `状态` to:

```text
确认制作
```

Make sure the topic has:

- `选题名称`
- `关联素材`
- `Canva模板`, currently `001`
- `生成结果JSON` if content has already been produced

## Material Parsing

Attachments should be uploaded to `素材表` -> `原始文件`.

Supported attachment types:

- PDF (`.pdf`)
- Word (`.docx`)
- PowerPoint (`.pptx`)

Scan materials waiting for parsing:

```bash
python -m social_media_agent.cli scan-materials --status pending --limit 10
```

Parse all pending materials:

```bash
python -m social_media_agent.cli parse-materials --limit 10
```

Parse one material:

```bash
python -m social_media_agent.cli parse-material --material-record-id <record_id>
```

The parser downloads the Feishu attachment to a temporary directory, extracts
text, writes `临时文本`, clears `错误信息`, and sets `解析状态` to `已解析`.
It does not use an LLM and does not summarize the material.

Runtime status behavior:

- before parsing: `解析中`
- successful parsing: `已解析`
- failed parsing: `解析失败`, with `错误信息` filled

Create candidate topics from parsed materials:

```bash
python -m social_media_agent.cli create-candidates --limit 10
```

Candidate topics are written to `选题表` with `状态` set to `候选`.
The topic agent is responsible for producing `素材摘要`, `核心观点`, and `关键证据`
from `临时文本` before creating candidate topics.

Candidate generation uses `查重标识` to avoid duplicate candidate topics for the
same material:

```text
material:<material_record_id>:candidate:v1
```

## 2. Scan Confirmed Topics

```bash
python -m social_media_agent.cli scan --limit 10
```

To inspect all topic records:

```bash
python -m social_media_agent.cli scan --all --limit 20
```

## 3. Generate One Canva Excel

```bash
python -m social_media_agent.cli run-topic --topic-record-id <record_id>
```

The command writes:

```text
runs/<task_id>/
  input_topic.json
  input_materials.json
  canva_headers.json
  canva_fields.json
  canva_bulk_create.xlsx
  task_summary.json
```

## 4. Generate All Confirmed Topics

```bash
python -m social_media_agent.cli run-scan --limit 10
```

This command generates one run folder per confirmed topic.

## 5. Write One Topic Back To Feishu

Preview first:

```bash
python -m social_media_agent.cli write-topic --topic-record-id <record_id> --dry-run
```

Write to Feishu:

```bash
python -m social_media_agent.cli write-topic --topic-record-id <record_id>
```

This command:

- creates one row in the Canva export table for the selected template
- updates the topic `状态` to `待Canva生成`
- updates `生成结果JSON`
- clears `错误信息`

Runtime status behavior:

- before generation/write-back: `生成中`
- successful write-back: `待Canva生成`
- failed generation/write-back: `生成失败`, with `错误信息` filled

## Multi-Template Rule

`Canva模板` selects the export table by template number.

Examples:

| Canva模板 | Export table mapping key | Feishu table name |
| --- | --- | --- |
| `001` | `canva_export_001` | `Canva导出表_001` |
| `002` | `canva_export_002` | `Canva导出表_002` |

When adding a new template:

1. Add the template row in `模板配置表`.
2. Create the matching Feishu export table, for example `Canva导出表_002`.
3. Add a matching `canva_export_002` block to `config/feishu_mapping.example.json`.

## 6. Write All Confirmed Topics Back To Feishu

Preview first:

```bash
python -m social_media_agent.cli write-scan --limit 10 --dry-run
```

Write to Feishu:

```bash
python -m social_media_agent.cli write-scan --limit 10
```

## Write-Back Fields

- `生成结果JSON`
- `错误信息`
- `状态`

The current Feishu write-back does not create a local Excel file and does not
upload attachments. Canva can use the rows in `Canva导出表_001` as the export
source.
## Status Machine And Local Orchestrator

Print and validate the official-account status machine:

```bash
python -m social_media_agent.cli official-status-machine
```

Current lifecycle:

```text
Materials parse status: 待解析 -> 解析中 -> 已解析
Materials parse status: 解析中 -> 解析失败
Materials topic-generation status: 待生成 -> 生成中 -> 已生成
Materials topic-generation status: 生成中 -> 生成失败
Topics status: 候选 -> 待确认 -> 确认制作
Topics status: 确认制作 -> 生成中 -> 待Canva生成
Topics status: 生成中 -> 生成失败
Topics status: 待Canva生成 -> 待验收 -> 已发布
```

Ask the local orchestrator what one material should do next:

```bash
python -m social_media_agent.cli official-next --material-record-id <record_id>
```

Ask what one topic should do next:

```bash
python -m social_media_agent.cli official-next --topic-record-id <record_id>
```

By default these commands only print the plan. Add `--execute` to run exactly
one next step:

```bash
python -m social_media_agent.cli official-next --material-record-id <record_id> --execute
python -m social_media_agent.cli official-next --topic-record-id <record_id> --execute
```

`official-next` is deliberately narrower than `run-pipeline`: it handles one
record and one next step, which is the shape needed later for webhook-triggered
automation.

For local batch orchestration across official-account and IP workflows, use:

```bash
python -m social_media_agent.cli next-batch --scope all --limit 5
```

This is read-only by default. Add `--execute` to run the planned actions:

```bash
python -m social_media_agent.cli next-batch --scope official --limit 3 --execute
python -m social_media_agent.cli next-batch --scope ip --limit 1 --execute
```

This command is the intended local core for the later FastAPI webhook or
scheduled trigger layer.

Idempotency rule:

- writing a topic to the Canva export table stores `canva_export_record_id` in
  the topic `result_json`
- rerunning `write-topic` or `official-next --topic-record-id ... --execute`
  updates that existing Canva export row instead of creating a duplicate row
