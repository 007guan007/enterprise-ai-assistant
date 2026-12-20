# WorkPilot · 企业智能办公与知识协同平台

基于 **FastAPI + LangChain + LangGraph + PostgreSQL + Milvus + Redis + Vue3** 的企业智能办公与知识协同平台（Enterprise AI Assistant）。

员工可通过统一的自然语言对话入口，同时查询企业制度文档（RAG 知识库问答，带来源引用）与个人实时业务数据（年假余额、请假记录、报销进度），并支持多轮上下文记忆、多工具并行协同与 SSE 逐字流式响应。

---

## 核心特性

- **认证与 RBAC 权限控制**：Argon2id 密码哈希 + JWT 认证，支持系统管理员、知识库管理员、人事专员、普通员工四类角色；Token 解析后查库校验账号状态，被禁用账号即时失效；资源越权与不存在统一返回 `404`。
- **企业知识库与 RAG 全链路**：支持知识库 CRUD，PDF / TXT / Markdown 文档上传校验与快响应（先落库返回 `pending`，后台异步解析入库、支持状态轮询与失败幂等重试），中文友好切分（含 Markdown 标题元数据）、百炼 Embedding 向量化、**Dense + CJK Bigram BM25 混合检索（RRF 融合）+ 百炼 `gte-rerank-v2` 精排与阈值截断**；RAG 问答强制依据检索片段作答并附带精准出处编号。
- **HR 业务与审批域**：支持员工年假余额、请假申请、报销申请查询与提交，人事专员 / 系统管理员审批（防重复审批、年假审批通过自动扣减余额）及用户与角色管理。
- **LangGraph 智能体工作流**：
  - 结合最近多轮对话上下文的意图路由（`knowledge` / `business` / `chat`）；
  - 知识库工具与业务工具按域拆分、单节点聚合，支持一轮并行调用多个工具处理跨数据源综合问答；
  - 通过 `InjectedState` 由后端注入可信 `user_id` 与 `knowledge_base_id`（对模型隐藏），从根源防止越权查询他人数据；
  - 支持对话式受控写操作（提交请假），基于 `AsyncPostgresSaver` 与 `interrupt()` / `Command(resume)` 实现 Human-in-the-Loop 人工确认卡片闭环。
- **多轮会话与 SSE 流式输出**：会话与消息持久化至 PostgreSQL，支持历史列表分页与续聊；基于 LangGraph 双流模式实现逐字 SSE 推送（`intent` → `status` → `token` → `sources` → `done`）。

---

## 系统架构

### 分层架构

```text
Frontend (Vue3 + TypeScript + Element Plus)
        │  HTTP REST API / SSE (Nginx / Vite Proxy)
        ▼
Backend (FastAPI Async)
  ├── api/v1/          接口层：参数校验、JWT 鉴权、角色守卫、SSE 响应
  ├── services/        业务层：领域规则、事务边界、会话持久化
  ├── repositories/    数据访问层：SQLAlchemy 2.0 异步查询
  ├── rag/             RAG 模块：文档加载、切分、Embedding、Milvus 检索
  └── agent/           Agent 模块：LangGraph 状态机、意图路由、受控工具集
        │
        ├──► PostgreSQL (asyncpg)   business schema（业务数据）/ chat schema（会话消息）
        ├──► Milvus                 项目专属 Database 与 Collection（向量检索）
        └──► External LLM APIs      DeepSeek（对话与工具调用）/ 阿里云百炼（Embedding）
```

### Agent 工作流

```mermaid
flowchart LR
    S((START)) --> R["route (意图分类)"]
    R -->|knowledge / business| A["agent (绑定工具的 LLM)"]
    R -->|chat| C["chat (普通对话)"]
    A -->|有 tool_calls| T["tools (并行执行 RAG / 业务工具)"]
    T --> A
    A -->|无 tool_calls| E((END))
    C --> E
```

---

## 技术栈

| 层级 | 技术选型 | 说明 |
| --- | --- | --- |
| Web 框架 | FastAPI + Uvicorn | 全异步接口、依赖注入、SSE 流式响应 |
| 关系数据库 | PostgreSQL + SQLAlchemy 2.0 (async) + asyncpg | 分 `business` / `chat` Schema 管理业务与对话数据 |
| 向量数据库 | Milvus + PyMilvus (`MilvusClient`) | 独立 Database 与 Collection，Cosine 相似度检索 |
| AI 编排 | LangChain + LangGraph | RAG 检索链路、状态图编排、多工具并行调用 |
| 模型服务 | DeepSeek (`deepseek-flash`) + 阿里云百炼 (`text-embedding-v1`) | OpenAI 兼容协议接入 |
| 安全认证 | PyJWT + Argon2id (`argon2-cffi`) | 无明文密码、RBAC 角色权限、越权统一 404 |
| 前端 | Vue3 + TypeScript + Element Plus | 前后端分离 Web 控制台与流式问答界面 |
| 缓存与限流 | Redis 7 (`redis.asyncio`) | Cache-Aside 鉴权/角色缓存、ZSet 滑动窗口限流（异常平滑降级） |
| 部署 | Docker Compose + Nginx | 前端多阶段构建、Nginx 反向代理、Redis 与容器化编排 |
| 测试 | pytest + httpx + anyio | 安全、Agent、切分单测与 Mock SSE 协议回归 |

---

## 关键工程设计

- **模型不可见的身份注入**：业务工具与知识库工具使用 `InjectedState` 读取 `user_id` 和 `knowledge_base_id`，参数不暴露在工具 JSON Schema 中，模型无法通过 Prompt 注入指定查询他人数据或越权切换知识库。
- **并行工具并发安全**：针对模型同轮并行调用多个工具的场景，自定义去重 Reducer（`merge_sources`）合并同一步状态写入；工具内部按次开启独立 `AsyncSession`，避免共享单条 `asyncpg` 连接触发并发冲突。
- **SSE 权限与落库一致性**：采用 `stream_mode=["values", "messages"]` 双流模式并按 `langgraph_node` 过滤非回答节点输出；流式入口在开流前用短生命周期会话完成归属校验（保证越权可正常返回 `404`），图完整结束后再另开会话同事务落库，中途异常不留半截记录。
- **两阶段混合检索与评测闭环**：在 PDF/TXT 切分中引入中文章节小节边界优先切分，并将检索升级为「Dense 向量 + CJK Bigram BM25 并行粗排（`asyncio.gather`）→ RRF 倒数排名融合 → 阿里云百炼 `gte-rerank-v2` 精排与阈值过滤（`>= 0.18`）」，Rerank 异常自动平滑降级回粗排结果；配套 15 题黄金评测集（`backend/scripts/eval_rag.py`）驱动两轮调优，将 Hit@1 从 `75.0%` 提升至 `100.0%`、MRR 从 `0.861` 提升至 `1.000`、负样本噪声拦截率达到 `100.0%`。
- **文档上传与后台异步入库解耦**：针对文档解析与向量化耗时易导致前端上传卡顿或超时的问题，上传接口仅执行校验、落盘与写库（`pending`）即刻返回 `201`，通过 FastAPI `BackgroundTasks` 异步执行解析、切分、向量化与入库；后台任务按 `AsyncSessionFactory()` 独立管理数据库会话（规避请求级会话已关闭问题），同步 Embedding/Milvus 调用通过 `asyncio.to_thread` 移入线程池防阻塞事件循环，配合 `pending → processing → success / failed` 四态流转与删旧+`upsert` 实现前端无阻塞上传、进度轮询与失败幂等重试。
- **异构存储删除一致性**：删除文档遵循「先清 Milvus 向量 → 再删 DB 记录 → 最后删磁盘文件」，防止内容残留被继续召回；删除知识库遵循「先删 DB 记录 → 再清向量 → 最后删目录」，按“删除后是否仍可达”决定操作顺序。
- **资源生命周期与缓存治理**：SQLAlchemy 异步连接池在 FastAPI `lifespan` 关闭阶段统一 `dispose()`；无状态 Agent 图与多温度 `ChatOpenAI` 客户端通过 `lru_cache` 复用，避免重复编译与客户端重建。

---

## 目录结构

```text
enterprise-ai-assistant/
├── backend/                     # FastAPI 后端服务
│   ├── app/
│   │   ├── agent/               # LangGraph 状态定义、图编排、知识库/业务工具
│   │   ├── api/v1/              # REST 与 SSE 接口路由
│   │   ├── core/                # 配置、安全、JWT、角色依赖
│   │   ├── db/                  # SQLAlchemy 异步引擎与会话工厂
│   │   ├── models/              # ORM 数据模型
│   │   ├── rag/                 # 文档解析、切分、Embedding、Milvus 存储
│   │   ├── repositories/        # 数据访问层
│   │   ├── schemas/             # Pydantic 请求与响应契约
│   │   ├── services/            # 业务逻辑层
│   │   └── main.py              # FastAPI 应用入口与生命周期
│   ├── scripts/                 # 初始化 SQL 与分阶段联调验收脚本
│   ├── create_tables.py         # 数据库建表脚本
│   └── requirements.txt         # 后端直接依赖
├── frontend/                    # Vue3 + TypeScript 前端应用
│   ├── src/
│   │   ├── api/                 # 接口契约与 fetch SSE 流式客户端
│   │   ├── layouts/             # 后台主布局与角色菜单
│   │   ├── router/              # 路由表与鉴权/角色守卫
│   │   ├── stores/              # Pinia 用户登录态与权限仓库
│   │   ├── utils/               # Axios 封装与拦截器
│   │   └── views/               # 登录、智能助手、知识库、HR 业务与管理页面
│   └── Dockerfile               # Node 打包 + Nginx 多阶段构建
├── tests/                       # pytest 自动化回归测试套件
├── docker/                      # Nginx 反向代理配置（SPA 兜底 + SSE 防缓冲）
├── docs/                        # 需求规格、系统架构、数据库设计与工程记录
├── docker-compose.yml           # 前后端容器编排
├── pytest.ini                   # pytest 测试配置
└── .env.example                 # 环境变量模板
```

---

## 快速开始

### 环境要求

- Python 3.11+
- PostgreSQL 15+
- Milvus 2.4+（Standalone）
- DeepSeek API Key 与阿里云百炼 API Key

### 1. 克隆项目并配置环境变量

```bash
git clone https://github.com/007guan007/enterprise-ai-assistant.git
cd enterprise-ai-assistant
cp .env.example .env
```

按本机环境编辑 `.env`，填写 PostgreSQL 连接串、JWT 密钥（建议 32 字节以上）、`DEEPSEEK_API_KEY`、`ALIYUN_API_KEY` 及 Milvus 连接信息。

### 方式一：Docker Compose 一键启动（推荐）

确认本机（或宿主机）已运行 PostgreSQL 15+ 与 Milvus 2.4+ 并完成建表初始化后，在项目根目录执行：

```bash
docker compose up -d --build
```

启动后访问：`http://localhost:8088`（Nginx 统一托管前端静态页面，并将 `/api` 反向代理至后端容器）。

### 方式二：本地前后端开发模式

#### 1. 安装并启动后端

```bash
cd backend
pip install -r requirements.txt
python create_tables.py   # 首次初始化建表，可选导入 backend/scripts/init_data.sql
uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```

#### 2. 安装并启动前端

```bash
cd frontend
npm install
npm run dev
```

启动后访问：
- 前端页面：`http://localhost:5173`（Vite 已配置 `/api` 代理转发至本地 `127.0.0.1:8080`）
- Swagger 接口文档：`http://127.0.0.1:8080/docs`

### 运行自动化测试

在项目根目录执行（零外部数据库与大模型费用）：

```bash
pytest -v
```

---

## 核心接口概览

所有业务接口均挂载在 `/api/v1` 前缀下：

| 模块 | 主要接口 | 说明 |
| --- | --- | --- |
| 认证 | `POST /auth/login`、`GET /auth/me` | 登录签发 JWT、获取当前用户信息 |
| 知识库与文档 | `/knowledge-bases`、`/documents`、`/search` | 知识库 CRUD、文档上传解析入库、语义检索 |
| 无状态 RAG | `POST /knowledge-bases/{id}/chat` | 单轮知识库问答（返回答案与来源） |
| HR 业务域 | `/leave-balances`、`/leave-applications`、`/reimbursements`、`/users` | 年假、请假/报销申请与审批、用户角色管理 |
| 智能助手 | `POST /assistant/chat`、`POST /assistant/chat/stream`、`POST /assistant/chat/resume` | 多轮 Agent 对话（非流式 / SSE 流式 / 人工确认恢复） |
| 历史会话 | `GET /conversations`、`GET /conversations/{id}` | 会话列表分页、消息详情查询 |

---

## 项目进度

- [x] 认证鉴权与 RBAC 四级角色权限
- [x] 知识库管理与文档解析 / 切分 / Milvus 向量入库 / RAG 问答
- [x] HR 业务域（年假余额、请假与报销申请审批、用户管理）
- [x] LangGraph 多工具并行 Agent、多轮会话持久化与 SSE 流式输出
- [x] Vue3 + TypeScript + Element Plus 前端应用（登录鉴权、SSE 流式对话、知识库管理、HR 业务与审批、用户管理）
- [x] 自动化测试与 Docker Compose 容器化部署

---

## 项目文档

- [项目背景说明](docs/01-requirements/项目背景说明.md)
- [需求规格说明书](docs/01-requirements/需求规格说明书.md)
- [系统架构设计说明书](docs/02-design/系统架构设计说明书.md)
- [技术选型说明](docs/02-design/技术选型说明.md)
- [数据库设计说明书](docs/03-database/数据库设计说明书.md)
