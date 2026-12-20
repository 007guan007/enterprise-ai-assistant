# WorkPilot · 企业智能办公与知识协同平台

基于 **FastAPI + LangChain + LangGraph + PostgreSQL + Milvus + Redis + Vue 3** 的企业智能办公与知识协同平台（Enterprise AI Assistant）。

员工可通过统一的自然语言对话入口，同时查询企业制度文档（两阶段混合检索 RAG，带精确出处引用）与个人实时业务数据（年假余额、请假记录、报销进度），支持对话式发起请假的人工确认（HITL）闭环、多轮上下文记忆、多工具并行协同、POST SSE 逐字流式响应与 Redis 缓存限流防护。

---

## 核心特性

- **认证、RBAC 与 Redis 缓存**：Argon2id 密码哈希 + JWT 认证，支持系统管理员、知识库管理员、人事专员、普通员工四类角色；基于 Redis `Cache-Aside` 缓存用户状态与角色（TTL 15 分钟），管理员禁用账号或变更角色后主动删缓存即时生效；资源越权与不存在统一返回 `404`。
- **企业知识库与两阶段 RAG 全链路**：支持知识库 CRUD，PDF / TXT / Markdown 文档上传与手动重试均走后台异步处理（先落库返回 `pending`，支持 3 秒静默轮询、`error_message` 失败原因悬浮提示与幂等重试）；PDF 章节小节边界感知与 Markdown 标题切分，百炼 Embedding 向量化，**Dense 向量 + CJK Bigram BM25 并行粗排 → RRF 融合 → 阿里云百炼 `gte-rerank-v2` 精排与阈值截断（含异常平滑降级）**，问答强制附带精准出处编号。
- **HR 业务与审批域**：支持员工年假余额、请假申请、报销申请查询与提交，人事专员 / 系统管理员审批（`pending` 状态机防重复审批、年假审批通过与扣减余额同事务提交）及用户与角色管理。
- **LangGraph 智能体工作流与人工确认（HITL）**：
  - 结合最近多轮对话上下文的滑窗意图路由（`knowledge` / `business` / `chat`）；
  - 知识库工具与业务工具按域拆分、单节点聚合，支持一轮并行调用多个工具处理跨数据源综合问答；
  - 通过 `InjectedState` 由后端隐式注入可信 `user_id` 与 `knowledge_base_id`（对模型隐藏），从协议层防止越权查询或替他人提交；
  - 支持对话式受控写操作（提交请假申请），基于 `AsyncPostgresSaver` 与 `interrupt()` / `Command(resume)` 实现挂起确认卡片与续流闭环。
- **多轮会话、SSE 流式与接口限流**：会话与消息持久化至 PostgreSQL，支持历史列表分页与续聊；基于 LangGraph 双流模式实现逐字 POST SSE 推送（`intent` → `status` → `token` / `interrupt` → `sources` → `done`）；使用 Redis `ZSet` 滑动窗口对 AI 接口按用户限流（`429` 防刷 Token，Redis 不可用时平滑降级）。

---

## 系统架构

### 分层架构

```text
Frontend (Vue 3 + TypeScript + Pinia + Element Plus)
        │  HTTP REST API / POST SSE (Nginx / Vite Proxy)
        ▼
Backend (FastAPI Async)
  ├── api/v1/          接口层：参数校验、JWT 鉴权、限流依赖、角色守卫、SSE 响应
  ├── core/            基础层：配置、Argon2id/JWT 安全、Redis 缓存与 ZSet 限流
  ├── services/        业务层：领域规则、事务边界、会话持久化、两阶段检索编排
  ├── repositories/    数据访问层：SQLAlchemy 2.0 异步查询
  ├── rag/             RAG 模块：加载、章节/标题切分、Embedding、BM25/RRF、Rerank、Milvus 存储
  └── agent/           Agent 模块：LangGraph 状态机、Checkpointer、意图路由、受控工具集
        │
        ├──► PostgreSQL (asyncpg / psycopg)  business schema（业务）/ chat schema（会话）/ checkpoints（中断状态）
        ├──► Milvus                          项目专属 Database 与 Collection（向量与文本块存储）
        ├──► Redis 7 (redis.asyncio)         鉴权/角色缓存、AI 接口滑动窗口限流
        └──► External LLM APIs               DeepSeek（对话与工具调用）/ 阿里云百炼（Embedding & Rerank）
```

### Agent 工作流

```mermaid
flowchart LR
    S((START)) --> R["route (意图分类)"]
    R -->|knowledge / business| A["agent (绑定读写工具的 LLM)"]
    R -->|chat| C["chat (普通对话)"]
    A -->|有 tool_calls| T["tools (RAG / 查询 / 写操作 interrupt)"]
    T -->|写操作挂起| H["前端确认卡片 → POST /chat/resume"]
    H --> T
    T --> A
    A -->|无 tool_calls| E((END))
    C --> E
```

---

## 技术栈

| 层级 | 技术选型 | 说明 |
| --- | --- | --- |
| Web 框架 | FastAPI + Uvicorn | 全异步接口、依赖注入、BackgroundTasks、SSE 流式响应 |
| 关系数据库 | PostgreSQL + SQLAlchemy 2.0 (async) + asyncpg | 分 `business` / `chat` Schema 管理业务与对话数据 |
| 向量数据库 | Milvus + PyMilvus (`MilvusClient`) | 独立 Database 与 Collection，Cosine 相似度检索与标量查询 |
| 缓存与限流 | Redis 7 (`redis.asyncio`) | Cache-Aside 鉴权/角色缓存、ZSet 滑动窗口限流（异常平滑降级） |
| AI 编排 | LangChain + LangGraph | 状态图编排、多工具并行调用、`AsyncPostgresSaver` 与 `interrupt` 人工确认 |
| 模型服务 | DeepSeek (`deepseek-flash`) + 阿里云百炼 | `text-embedding-v1`（向量化）与 `gte-rerank-v2`（精排） |
| 安全认证 | PyJWT + Argon2id (`argon2-cffi`) | 无明文密码、实时 RBAC 鉴权、越权统一 `404` |
| 前端 | Vue 3 + TypeScript + Vite 8 + Pinia + Element Plus | 前后端分离控制台、POST SSE 流式对话与确认卡片交互 |
| 部署 | Docker Compose + Nginx | 前后端与 Redis 容器编排、多阶段构建、Nginx SSE 防缓冲 |
| 测试与评测 | pytest + httpx + anyio | 31 条零外部依赖回归测试 + 离线 RAG 对比评测脚本 |

---

## 关键工程设计

- **两阶段混合检索与离线评测闭环**：PDF/TXT 切分在递归切分前增加中文章节/小节边界（如 `一、`、`1.2 `）优先分节，避免不同小节与表格被贪心合并造成主题稀释；检索升级为「Dense 向量 + CJK Bigram BM25 并行粗排（`asyncio.gather`）→ RRF 倒数排名融合 → 百炼 `gte-rerank-v2` 精排与阈值过滤」，Rerank 异常自动平滑降级回粗排结果。配套 15 题内部示例评测集（`backend/scripts/eval_rag.py`）对比调优，在通用阈值 `0.25` 下将 Top-1 命中率从 `75.0%` 提至 `91.7%`、MRR 从 `0.861` 提至 `0.917` 并显著抑制无关噪声召回（注：示例库规模较小，仅作基线验证，生产环境建议拆分为验证集与更大规模盲测集持续回归）。
- **模型不可见的身份注入与 HITL 人工确认**：所有业务与知识库工具均通过 `InjectedState` 读取 `user_id` / `knowledge_base_id`（不暴露于工具 JSON Schema）；写操作 `submit_leave_application` 在落库前触发 `interrupt()` 挂起，由 `AsyncPostgresSaver` 持久化状态。`thread_id`（`u{user_id}_{uuid}`，单轮中断存档）与 `conversation_id`（业务会话历史）职责分离，既解决新会话首轮中断尚无 `conversation_id` 的问题，又避免双份历史叠加；恢复接口 `/assistant/chat/resume` 在开流前校验 `thread_id` 归属、`conversation_id` 归属与挂起状态存在性（防越权、防重提交）。
- **并行工具并发安全**：针对模型同轮并行调用多个工具的场景，自定义去重 Reducer（`merge_sources`）合并同一步状态写入；工具内部按次开启独立 `AsyncSession`，避免共享单条 `asyncpg` 连接触发并发冲突。
- **SSE 权限与落库一致性**：采用 `stream_mode=["values", "messages"]` 双流模式并按 `langgraph_node` 过滤非回答节点输出；流式入口在开流前用短生命周期会话完成归属校验（保证越权返回 `404`），图完整结束（含人工确认恢复完毕）后再另开会话同事务落库，中途中断或异常不留半截记录。前端基于 `fetch + ReadableStream` 消费 POST SSE，解决跨块中文防乱码、半包粘包拆帧与主动断流。
- **文档异步入库与异构存储一致性**：上传与手动重试接口仅执行校验、落盘与写库（`pending`）即刻返回，通过 `BackgroundTasks` 异步执行解析、切分、向量化与入库（后台独立 `AsyncSession`、解析/切分/向量化/Milvus 全程 `asyncio.to_thread` 防阻塞事件循环），配合前端 3 秒按需静默轮询、`error_message` 失败提示与删旧 + `upsert` 幂等重试。删除文档遵循「先清 Milvus 向量 → 再删 DB 记录 → 最后删磁盘文件」，删除知识库遵循「先删 DB 记录 → 再清向量 → 最后删目录」，按“删除后是否仍可达”决定清理顺序。
- **Redis 缓存、限流与生命周期治理**：用户状态与角色采用 `Cache-Aside` 缓存，更新数据库后主动删除缓存保证禁用与改权即时生效；AI 对话接口基于 `ZSet + pipeline` 实现滑动窗口限流（Redis 不可用时平滑降级）。SQLAlchemy 引擎、`AsyncPostgresSaver` 连接池与异步 Redis 客户端均在 FastAPI `lifespan` 中统一启停释放；Agent 图与多温度 `ChatOpenAI` 客户端通过 `lru_cache` 复用。

---

## 目录结构

```text
enterprise-ai-assistant/
├── backend/                     # FastAPI 后端服务
│   ├── app/
│   │   ├── agent/               # LangGraph 状态、Checkpointer、图编排、知识库/业务工具
│   │   ├── api/v1/              # REST 与 SSE 接口路由（含 /chat/resume）
│   │   ├── core/                # 配置、Argon2id/JWT、RBAC 依赖、Redis 缓存与限流
│   │   ├── db/                  # SQLAlchemy 异步引擎与会话工厂
│   │   ├── models/              # ORM 数据模型
│   │   ├── rag/                 # 解析、章节/标题切分、Embedding、BM25/RRF、Rerank、Milvus 存储
│   │   ├── repositories/        # 数据访问层
│   │   ├── schemas/             # Pydantic 请求与响应契约
│   │   ├── services/            # 业务逻辑层
│   │   └── main.py              # FastAPI 应用入口与生命周期
│   ├── scripts/                 # 初始化 SQL、示例制度文档（sample_docs/）、eval_rag.py 与联调脚本
│   ├── create_tables.py         # 数据库建表脚本
│   └── requirements.txt         # 后端直接依赖（锁定关键子依赖版本）
├── frontend/                    # Vue 3 + TypeScript 前端应用
│   ├── src/
│   │   ├── api/                 # 接口契约与公用 fetch SSE 流式消费器
│   │   ├── layouts/             # 后台主布局与角色菜单
│   │   ├── router/              # 路由表与鉴权/角色守卫
│   │   ├── stores/              # Pinia 用户登录态与权限仓库
│   │   ├── utils/               # Axios 封装与拦截器
│   │   └── views/               # 登录、智能助手、知识库、我的业务、审批管理、用户管理
│   └── Dockerfile               # Node 打包 + Nginx 多阶段构建
├── tests/                       # pytest 回归测试套件（31 条）与 eval_dataset.json
├── docker/                      # Nginx 反向代理配置（SPA 兜底 + SSE 防缓冲）
├── docs/                        # 需求规格、系统架构、数据库设计与技术亮点记录
├── docker-compose.yml           # 前后端 + Redis 7 容器编排
├── pytest.ini                   # pytest 测试配置
└── .env.example                 # 环境变量模板
```

---

## 快速开始

### 环境要求

- Python 3.11+（本地开发模式）
- PostgreSQL 15+
- Milvus 2.4+（Standalone）
- DeepSeek API Key 与阿里云百炼 API Key（Embedding 与 `gte-rerank-v2` 共用）

### 1. 克隆项目并配置环境变量

```bash
git clone https://github.com/007guan007/enterprise-ai-assistant.git
cd enterprise-ai-assistant
cp .env.example .env
```

按本机环境编辑 `.env`，填写 PostgreSQL 连接串、JWT 密钥（建议 32 字节以上）、`DEEPSEEK_API_KEY`、`ALIYUN_API_KEY` 及 Milvus 连接信息（Redis、混合检索与 Rerank 参数均有默认值，按需覆盖即可）。

### 方式一：Docker Compose 一键启动（推荐）

确认宿主机已运行 PostgreSQL 15+ 与 Milvus 2.4+ 并完成建表初始化（可执行 `backend/create_tables.py` 与可选的 `backend/scripts/init_data.sql`）后，在项目根目录执行：

```bash
docker compose up -d --build
```

Docker Compose 会一并拉起 `eaa-redis`（`redis:7-alpine`）、`eaa-backend` 和 `eaa-frontend`，无需在宿主机额外安装 Redis。

启动后访问：`http://localhost:8088`（Nginx 统一托管前端静态页面，并将 `/api` 反向代理至后端容器）。

### 方式二：本地前后端开发模式

#### 1. 安装并启动后端

```bash
cd backend
pip install -r requirements.txt
python create_tables.py   # 首次初始化建表，可选导入 backend/scripts/init_data.sql
uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```

> 本地未启动 Redis 时，系统会自动平滑降级（缓存回退查库、限流自动放行），不影响开发调试。

#### 2. 安装并启动前端

```bash
cd frontend
npm install
npm run dev
```

启动后访问：
- 前端页面：`http://localhost:5173`（Vite 已配置 `/api` 代理转发至本地 `127.0.0.1:8080`）
- Swagger 接口文档：`http://127.0.0.1:8080/docs`

### 演示账号与示例文档

导入 `backend/scripts/init_data.sql` 后，可使用以下演示账号（统一密码：`123456`）：

| 用户名 | 角色 | 可体验能力 |
| --- | --- | --- |
| `admin` | 系统管理员 | 全部权限（含用户与角色管理、审批、知识库管理） |
| `kbadmin` | 知识库管理员 | 知识库 CRUD、文档上传/重试/删除、单库问答测试 |
| `wangwu` | 人事专员（HR） | 请假/报销待审批列表与原子扣减审批 |
| `zhangsan` / `zhaoliu` | 普通员工 | 智能助手对话、对话发起请假、个人业务查询与申请 |

仓库 `backend/scripts/sample_docs/` 预置了 2 份示例制度文档（`员工请假与年假制度.md` 与 `差旅与费用报销规范.pdf`），由管理员上传至知识库后即可体验章节/标题切分、混合检索、引用溯源及跨数据源并行问答。

### 运行自动化测试与 RAG 评测

```bash
# 运行 31 条零外部依赖回归测试（无需启动数据库、Redis 或调用付费大模型）
pytest -v

# 运行 RAG 离线对比评测（需连接已初始化的 PostgreSQL、Milvus 及百炼 API）
python -u backend/scripts/eval_rag.py
```

---

## 核心接口概览

所有业务接口均挂载在 `/api/v1` 前缀下：

| 模块 | 主要接口 | 说明 |
| --- | --- | --- |
| 认证 | `POST /auth/login`、`GET /auth/me` | 登录签发 JWT、获取当前用户信息 |
| 知识库与文档 | `/knowledge-bases`、`/documents`、`/documents/{id}/process`、`/search` | 知识库 CRUD、异步上传/重试与失败原因查询、混合检索与 Rerank 精排 |
| 无状态 RAG | `POST /knowledge-bases/{id}/chat` | 单轮知识库问答（返回答案与来源） |
| HR 业务域 | `/leave-balances`、`/leave-applications`、`/reimbursements`、`/users` | 年假、请假/报销申请与审批、用户角色与状态管理 |
| 智能助手 | `POST /assistant/chat`、`POST /assistant/chat/stream`、`POST /assistant/chat/resume` | 多轮 Agent 对话（非流式 / SSE 流式 / 人工确认恢复，含 Redis 限流） |
| 历史会话 | `GET /conversations`、`GET /conversations/{id}` | 会话列表分页、消息详情查询 |

---

## 项目进度

- [x] 认证鉴权与 RBAC 四级角色权限
- [x] 知识库管理、异步文档解析 / 切分 / Milvus 向量入库 / 失败原因展示与异步重试
- [x] 两阶段混合检索（Dense + CJK Bigram BM25 + RRF）、百炼 `gte-rerank-v2` 精排与离线评测
- [x] HR 业务域（年假余额、请假与报销申请审批、用户与角色管理）
- [x] LangGraph 多工具并行 Agent、多轮会话持久化、POST SSE 流式输出与 `interrupt` 人工确认闭环
- [x] Redis Cache-Aside 鉴权/角色缓存与 `ZSet` 滑动窗口限流
- [x] Vue 3 + TypeScript + Element Plus 前端控制台（6 大页面全链路打通）
- [x] 31 条 `pytest` 自动化回归测试与 Docker Compose + Nginx 容器化部署

---

## 项目文档

- [技术亮点与排错记录](docs/04-project/技术亮点与排错记录.md)
- [项目背景说明](docs/01-requirements/项目背景说明.md)
- [需求规格说明书](docs/01-requirements/需求规格说明书.md)
- [系统架构设计说明书](docs/02-design/系统架构设计说明书.md)
- [技术选型说明](docs/02-design/技术选型说明.md)
- [数据库设计说明书](docs/03-database/数据库设计说明书.md)
