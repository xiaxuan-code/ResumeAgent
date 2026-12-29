# ResumeAgent

面向求职者的对话式简历助手。通过多轮交流了解求职目标和经历，结合用户上传的材料，提供简历修改建议和求职准备计划。

项目处于**开发阶段**，目前适合本地体验和继续开发。

## 功能

- 邮箱注册与登录，按账号保存求职画像和对话。
- 在对话中提取候选画像，用户可以修改、确认或忽略。
- 上传 PDF、DOCX、TXT、MD 附件，随消息发送。后续提问可继续引用同一会话的附件。
- Agent 根据问题选择简历诊断、经历改写或求职计划工具。
- 展示工具调用摘要和耗时，支持 Markdown、流程图及 Markdown 内容块。
- 在个人中心编辑求职画像，恢复历史对话。

## 技术栈

| 部分 | 技术 |
| --- | --- |
| 前端 | React、TypeScript、Vite、Ant Design |
| 后端 | Python、FastAPI、SQLAlchemy |
| Agent | LangChain、DeepSeek API |
| 数据库 | MySQL |
| 文档处理 | pypdf、python-docx |

## 工作流程

```mermaid
flowchart LR
    U[用户] --> F[React 前端]
    F --> A[FastAPI]
    A --> D[(MySQL)]
    A --> C[画像、历史与附件上下文]
    C --> R[LangChain Agent]
    R --> M[DeepSeek]
    M --> T{需要工具?}
    T -->|是| W[执行工具]
    W --> M
    T -->|否| A
```

## 本地运行

准备 Python 3.12、Node.js 20 或更高版本、MySQL 8，以及 DeepSeek API Key。以下命令以 PowerShell 为例。

### 1. 初始化数据库

在 MySQL 或 Navicat 中执行 [docs/mysql_init.sql](docs/mysql_init.sql)。脚本会创建 `resume_agent_app` 数据库和所需表。

已有开发数据库请按需执行尚未执行的迁移脚本，顺序如下。每份迁移只执行一次。

1. [账号迁移](docs/mysql_auth_migration.sql)
2. [工具轨迹迁移](docs/mysql_react_trace_migration.sql)
3. [画像建议迁移](docs/mysql_profile_suggestion_migration.sql)
4. [附件与工具记录迁移](docs/mysql_attachment_execution_migration.sql)

### 2. 启动后端

在项目根目录执行

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

编辑 `backend/.env`，填写实际的 MySQL 连接信息、`DEEPSEEK_API_KEY` 和随机的 `SECRET_KEY`。如果已有自己的 `.env`，保留现有配置即可。

```powershell
uvicorn app.main:app --reload
```

后端接口文档位于 [http://localhost:8000/docs](http://localhost:8000/docs)。也可以在项目根目录运行 `./run-backend.ps1` 启动后端。

### 3. 启动前端

打开另一个终端，在项目根目录执行

```powershell
Set-Location frontend
npm install
npm run dev
```

打开终端显示的地址，通常是 [http://localhost:5173](http://localhost:5173)。注册账号后即可进入对话。

## 项目结构

```text
ResumeAgent/
├── frontend/             React 前端
│   └── src/              页面、聊天渲染和交互组件
├── backend/
│   ├── app/
│   │   ├── main.py       API 路由
│   │   ├── agent.py      对话、工具调用和画像提取
│   │   ├── tools.py      Agent 工具
│   │   ├── attachment_context.py  附件上下文选择
│   │   └── models.py     数据库模型
│   └── .env.example     环境变量示例
├── docs/                 数据库初始化和迁移脚本
└── run-backend.ps1        Windows 后端启动脚本
```

## 当前实现与限制

- Agent 最多执行 4 轮工具决策，每轮请求最多执行 12 次工具调用。
- 附件保存提取后的文本。对话最多使用 3 份附件的片段，合计约 24,000 字符。扫描版 PDF 目前不支持 OCR。
- 画像建议需要用户确认后写入。提取画像会额外调用一次模型，提取失败不会阻断聊天。
- 工具执行记录包含状态、耗时和输入输出摘要。工具结果由模型生成，使用前需要核对事实。
- 当前面向本地开发，尚未实现邮件验证、找回密码和生产部署流程。

## 配置说明

配置示例见 [backend/.env.example](backend/.env.example)。`backend/.env` 包含本地凭据，已加入 `.gitignore`，请勿提交到仓库。DeepSeek API Key 仅由后端读取。

## 主要接口

| 方法与路径 | 用途 |
| --- | --- |
| `POST /api/auth/register`、`POST /api/auth/login` | 注册和登录 |
| `POST /api/chat` | 发送消息和可选附件 |
| `GET /api/conversations` | 获取会话列表 |
| `GET /api/conversations/{id}` | 恢复会话 |
| `GET /api/profile`、`PUT /api/profile` | 读取和更新画像 |
| `POST /api/messages/{id}/profile-suggestion` | 确认或忽略画像建议 |
| `GET /api/messages/{id}/tool-executions` | 查看工具执行记录 |
| `GET /api/conversations/{id}/attachments` | 查看会话附件 |

完整接口以 FastAPI 的 `/docs` 页面为准。

