# Feishu Base API Setup

This project uses the Feishu Base API through a self-built app.

## Required Local Secrets

Copy `.env.example` to `.env` and fill:

```env
FEISHU_APP_ID=
FEISHU_APP_SECRET=
FEISHU_BASE_APP_TOKEN=
```

Do not commit `.env`.

## Required Feishu Setup

1. Create a self-built app in the Feishu developer console.
2. Add Base read permissions to the app. Add write permissions later when the workflow needs to update records.
3. Publish or enable the app in the tenant as required by Feishu.
4. Add the app as a collaborator of the target Base, or otherwise grant it access to the Base.
5. Get the Base `app_token` from the Base URL or Feishu developer tooling and put it in `FEISHU_BASE_APP_TOKEN`.

## Inspect Schema

Run:

```bash
python -m social_media_agent.cli inspect-base
```

The command writes:

```text
data/feishu_schema/latest.json
```

That snapshot is the source for the first field mapping config. Business logic should depend on stable logical names, not raw Feishu field names or IDs scattered through the code.

## Current Base Fit

The inspected Base already has the core v1 tables:

| Logical role | Feishu table | Table ID |
| --- | --- | --- |
| Materials | 素材表 | `tblAnxV16zjomJ25` |
| Topics | 选题表 | `tblyjaoIC9Yszsig` |
| Canva templates | 模板配置表 | `tblS3U7tWaIFLO0h` |
| Canva export schema | Canva导出表_001 | `tblly0ZEErrBUm66` |

The current mapping example is stored at:

```text
config/feishu_mapping.example.json
```

Recommended next integration order:

1. Read topic records from `选题表` where `状态` is `确认制作`.
2. Resolve `关联素材` into records from `素材表`.
3. Resolve `Canva模板` into the enabled row in `模板配置表`.
4. Use `Canva导出表_001` fields as the column source for template `001`.
5. Generate local Canva Bulk Create Excel.
6. Later write `生成结果JSON`, `Excel链接`, `错误信息`, and `状态` back to `选题表`.
