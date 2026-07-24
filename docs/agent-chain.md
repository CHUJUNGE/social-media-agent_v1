# Agent Chain

The workflow is a state-driven chain. Each agent reads only the previous
structured output plus the minimum source context it needs. Feishu I/O stays in
the orchestrator.

## 1. Material Extractor

Trigger:

```text
素材表.解析状态 = 待解析
```

Input:

- `素材表.原始文件`

Feishu write-back:

- `解析状态`: `解析中` -> `已解析`
- `临时文本`
- `错误信息`

This is deterministic file extraction, not an LLM agent. It downloads PDF,
DOCX, or PPTX attachments, extracts text, and stores the result in `临时文本`.

Failure:

- `解析状态 = 解析失败`
- `错误信息 = error message`

## 2. Material Topic Agent

Skill:

```text
social_media_agent/skills/material-topic
```

Trigger:

```text
素材表.解析状态 = 已解析
```

Input:

- material metadata
- `临时文本` from Material Extractor
- optional recent topic list for duplicate avoidance

Agent output:

- material summary
- core points
- evidence
- candidate topic title
- core point
- topic description
- recommended titles
- target audience
- content type
- Canva template
- source material IDs
- risk notes

Feishu write-back:

- updates `素材摘要`, `核心观点`, `关键证据`
- creates records in `选题表`
- `状态 = 候选`
- `查重标识 = material:<material_record_id>:candidate:v1`

Duplicate rule:

- if the same `查重标识` exists, reuse the existing topic record and do not create a duplicate.

## 3. Official Canva Agent

Skill:

```text
social_media_agent/skills/official-canva
```

Trigger:

```text
选题表.状态 = 确认制作
```

Input:

- confirmed topic record
- linked parsed material fields
- selected Canva template
- selected Canva export table schema

Agent output:

- `content_fields`: keys exactly match the Canva export table columns
- `source_trace`
- `risk_notes`

Feishu write-back:

- `选题表.状态`: `生成中` -> `待Canva生成`
- creates one record in the matching Canva export table
- writes `生成结果JSON`
- clears `错误信息`

Failure:

- `选题表.状态 = 生成失败`
- `错误信息 = error message`

## Multi-Template Rule

The selected `Canva模板` decides the export table:

```text
001 -> Canva导出表_001
002 -> Canva导出表_002
003 -> Canva导出表_003
```

The mapping file must contain a matching block:

```json
"canva_export_002": {
  "table_id": "...",
  "name": "Canva导出表_002",
  "fields": {}
}
```
