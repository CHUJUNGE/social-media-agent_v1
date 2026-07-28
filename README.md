# social-media-agent_v1

MindSight 社媒内容生产的本地优先 Agent 工作流。当前阶段以 Python CLI 为主，飞书多维表格作为业务数据源和任务状态中心，LLM Skill 负责内容生成，编排层负责读写飞书、状态流转、文件解析、Excel/图片产物落地。

## 项目定位

这个项目不是一个聊天机器人，而是一套“内容生产流水线”：

1. 人在飞书里维护素材、选题、脚本、分镜、审核状态。
2. 本地 CLI 扫描符合状态的记录。
3. 编排层把飞书记录整理成结构化 JSON，调用对应 Skill。
4. Skill 只产出结构化内容，不直接访问飞书。
5. 编排层把结果写回飞书，必要时生成本地 Excel、图片或缓存文件。

核心原则：飞书 I/O、状态机、文件处理、模型调用、产物保存都留在代码里；Skill 只管某个明确生产环节的内容判断和写作。

## 当前业务线

### 官方账号内容链路

目标：把素材库内容转成 MindSight 官方账号选题和 Canva 可用内容。

当前链路：

```text
素材表
  -> 附件文本解析
  -> material-topic Skill 生成候选选题
  -> 人工确认选题
  -> official-canva Skill 生成 Canva 字段
  -> 直接写入飞书 Canva 导出表
```

已实现的主要命令：

```bash
python -m social_media_agent.cli run-pipeline
python -m social_media_agent.cli parse-materials
python -m social_media_agent.cli create-candidates
python -m social_media_agent.cli write-topic --topic-record-id <record_id>
python -m social_media_agent.cli run-topic --topic-record-id <record_id>
```

当前状态：本地 CLI 和飞书读写已打通，官方账号链路已经直接把 Canva 字段写回飞书 Canva 导出表；从飞书导出该表格就是 Canva Bulk Create 需要的 Excel。本地 Excel 生成命令仍保留，主要用于调试和备份。

### IP 漫画账号链路

目标：把人提供的故事素材转成小红书漫画内容，包括故事种子、脚本、分镜、图片生成提示词和后续发布包装。

目标链路：

```text
角色表 + 故事素材表
  -> ip-story-seed Skill
  -> 故事种子表
  -> 人工确认
  -> ip-comic-script Skill
  -> 脚本表
  -> 人工确认
  -> ip-comic-brief Skill
  -> 漫画分镜表
  -> gpt-image-2 图片生成
  -> 人工修图/确认
  -> ip-xhs-packaging Skill
  -> 小红书发布表
```

已实现的主要命令：

```bash
python -m social_media_agent.cli ip-scan-materials
python -m social_media_agent.cli ip-seed --material-record-id <record_id>
python -m social_media_agent.cli ip-scan-seeds
python -m social_media_agent.cli ip-script --seed-record-id <record_id>
python -m social_media_agent.cli ip-brief --script-record-id <record_id>
python -m social_media_agent.cli ip-generate-images --page-record-id <record_id>
python -m social_media_agent.cli ip-generate-images --page-record-id <record_id> --upload-to-feishu
python -m social_media_agent.cli ip-package --script-record-id <record_id>
```

当前状态：已经推进到故事种子、脚本、分镜、本地整页图片生成、飞书附件回写和小红书发布包装；`ip-generate-images --upload-to-feishu` 默认生成一张完整小红书页面图，页面内包含上下两个画面，并上传到漫画分镜表的 `页面图片附件` 字段。`--panel 1/2` 只保留为单格调试路径，不作为正式产物路径。`ip-package` 会调用 `ip-xhs-packaging` Skill，并把标题、正文、话题和发布注意事项写入小红书发布表。默认只使用 `ready_for_publish` 页面；调试时可以加 `--include-unready` 使用未完成图片的页面并生成风险提示。

## 代码框架

```text
social_media_agent/
  cli.py                    # 所有本地命令入口
  config.py                 # 环境变量与运行配置
  llm.py                    # OpenAI-compatible 文本模型客户端
  skill_runner.py           # Skill 调用封装
  workflow.py               # 官方账号链路编排
  ip_workflow.py            # IP 漫画链路编排
  image_generation.py       # gpt-image-2 图片生成与本地保存
  comic_page.py             # 两格漫画页面合成工具
  extraction.py             # PDF/DOCX/PPTX 文本抽取
  scout.py                  # 外部素材发现编排
  last30days_adapter.py     # last30days 外部素材源适配
  task_log.py               # 飞书任务日志表
  integrations/
    feishu.py               # 飞书鉴权、多维表格读写、附件下载
  excel/
    xlsx.py                 # Canva Bulk Create Excel 生成
  skills/
    official-canva/
    material-topic/
    material-scout/
    ip-story-seed/
    ip-comic-script/
    ip-comic-brief/
    ip-xhs-packaging/
    ip-common/

config/
  feishu_mapping.example.json  # 官方账号飞书字段映射
  feishu_mapping_ip.json       # IP 漫画账号飞书字段映射
  company_profile.json         # 外部素材发现方向

docs/
  local-workflow.md            # 当前官方账号本地流程
  ip-account-workflow.md       # IP 漫画链路细节
  ip-feishu-schema-gaps.md     # IP 飞书表结构缺口

runs/                          # 本地运行产物，Excel/图片/模型错误
data/                          # 本地缓存和飞书记录快照
```

## 技术栈

### 当前已使用

- Python 3.11+
- 本地 CLI：`argparse`
- LLM：OpenAI Python SDK，兼容 OpenAI API 的文本模型服务
- 图片生成：OpenAI-compatible Images API，默认 `gpt-image-2`
- 飞书：自建应用 + 多维表格 API
- 文档解析：`pypdf`、`python-docx`、`python-pptx`
- Excel：项目内轻量 XLSX 生成器，用于 Canva Bulk Create
- 图片处理：Pillow，用于漫画图片合成和背景采样
- 外部素材发现：`last30days-skill-cn` 作为当前素材源适配
- 本地产物：`runs/` 保存 Excel、图片、模型错误；`data/` 保存缓存

### 后续计划

必须补的服务层：

- FastAPI：飞书 Webhook 入口、健康检查、手动触发接口、异步任务提交入口
- 后台任务执行器：从 FastAPI 接收触发后执行现有编排逻辑，先保持单机 Python worker
- asyncio.Semaphore：限制同一进程内的飞书、LLM、图片生成并发
- tenacity：处理飞书 API、LLM、图片 API、附件下载的超时和 5xx/429 重试
- Docker / Docker Compose：本地和服务器部署
- 阿里云服务器：长期运行 API 和 worker
- Feishu Bot / 群机器人：生成完成、失败、待审核提醒
- 飞书附件上传：IP 漫画整页图片已支持回写飞书 `页面图片附件` 字段；Excel 附件回写后续按需要补
- 测试体系：单元测试覆盖配置、映射、状态流转、Skill 输出校验、Excel 字段校验

暂缓引入：

- Redis：暂不需要独立队列和分布式锁；单机阶段先用飞书状态字段 + asyncio 并发控制
- Postgres：暂不需要独立任务数据库；业务状态、任务状态、幂等字段优先记录在飞书表格

后续只有在多机器 worker、可靠持久化队列、复杂任务查询、运行指标聚合或飞书表格性能不足时，再引入 Redis/Postgres。

## 数据和状态设计

飞书是当前的业务状态中心。代码不直接依赖散落的中文字段名，而是通过 mapping 文件把“逻辑字段名”映射到飞书字段。

官方账号主要表：

- 素材表
- 选题表
- 模板配置表
- Canva 导出表
- Agent 任务日志表

IP 漫画账号主要表：

- 角色表
- 故事素材表
- 故事种子表
- 脚本表
- 漫画分镜表
- 小红书发布表

## 运行配置

复制 `.env.example` 为 `.env`，填写必要配置：

```env
MODEL_API_KEY=
MODEL_BASE_URL=
MODEL_NAME=

FEISHU_APP_ID=
FEISHU_APP_SECRET=
FEISHU_BASE_APP_TOKEN=
FEISHU_IP_BASE_APP_TOKEN=

OPENAI_IMAGE_BASE_URL=
OPENAI_IMAGE_MODEL=gpt-image-2
IMAGE_OUTPUT_DIR=./runs/images
```

飞书侧需要：

- 创建飞书自建应用，配置多维表格读写权限。
- 发布或启用应用，并把应用加入目标多维表格协作者。
- 官方账号和 IP 账号可以使用不同 Base token，通过 mapping 文件区分字段和表。
- 业务代码只依赖 mapping 里的逻辑字段名，不在编排逻辑里散落硬编码中文字段名。

测试模型连接：

```bash
python -m social_media_agent.cli test-model
```

检查飞书 Base：

```bash
python -m social_media_agent.cli inspect-base
```

运行本地自动化测试：

```bash
python -m unittest discover -s tests
```

## 当前优先级

1. 先把官方账号和 IP 账号现有链路做稳：状态机、幂等写回、重复触发保护、最小自动化测试。
2. 继续优化 IP 漫画 prompt 和小红书包装 skill，但每次改动都要能被本地测试和 `next-batch` 计划模式兜住。
3. 整理并提交当前未提交改动。
4. FastAPI、后台任务执行器和云部署阶段暂缓；等前面链路稳定后再进入。Redis/Postgres 继续暂缓。

## 文档整理建议

README 作为唯一入口，说明项目框架、技术栈和当前进度。`docs/` 里保留细节文档，但后续可以逐步收敛：

- `local-workflow.md` 保留官方账号操作手册。
- `ip-account-workflow.md` 保留 IP 漫画操作手册。
- `ip-feishu-schema-gaps.md` 保留 IP 飞书表结构缺口和后续补表参考。
