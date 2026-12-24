# Agent App · LangGraph 智能体服务

> 一个基于 **FastAPI + LangGraph** 的中文 AI Agent 服务示例：把「路由分发、多任务编排、代码生成与审查、上下文压缩、长期记忆、人工审批、审计追踪」这些 Agent 工程里的关键能力，集中实现在一张可运行的状态图里。
>
> A FastAPI + LangGraph agent service demonstrating routing, multi-step planning, code review loops, context summarization, long-term memory, human-in-the-loop approval and audit logging.

大模型通过智谱 GLM 的 OpenAI 兼容接口调用（`langchain-openai`），会话状态由 SQLite 持久化，对外提供 SSE 流式接口。项目面向学习与二次开发，代码结构按「图 / 节点 / 工具 / 上下文 / 持久化 / API」分层，便于逐个模块阅读。

## 核心特性

**图编排**
- 单一 `StateGraph` 入口 `router`，按意图分五条路径：`weather` / `memory` / `general` / `multi` / `code`
- `multi` 路径：`planner → supervisor → worker_agent → tools → aggregator` 的任务规划与分派闭环
- `code` 路径：`coder → reviewer → finalize` 的代码生成/审查循环，最多 3 轮审查后收敛
- 普通路径：`agent ↔ tools` 的工具调用循环，工具按路由分组下发，避免工具集过大

**上下文工程**
- 滚动摘要：超出近期字符预算的历史由低温模型压缩成结构化事实摘要
- 原子单元切分：`AIMessage(tool_calls)` 与对应 `ToolMessage` 成组保留，防止裁剪出孤立工具消息导致 API 400
- 大结果外置：超过 500 字符的工具输出写入 artifact 表，只回传摘要与 `artifact_id`，可分页/关键词局部读取

**记忆与持久化**
- 短期会话：`AsyncSqliteSaver` checkpoint，按 `thread_id` 恢复状态
- 长期记忆：LangGraph `SqliteStore`，按 `user_id` 命名空间隔离，支持 `remember_memory` / `recall_memory`
- 结构化审计：路由决策、模型意图、人工审批、工具结果、业务状态提交等事件全量落库
- 会话归属：`thread_id` 与 `user_id` 绑定校验，跨用户访问返回 403

**人在回路（HITL）与可观测性**
- 敏感工具（当前为 `get_weather`）通过 `interrupt()` 挂起图，等待 `/approve` 决定是否执行
- SSE 流式输出模型 token，内部节点打 tag 过滤，不污染用户可见流
- 可选 LangSmith 追踪；运行时打印各节点决策日志

## 工作流

```mermaid
flowchart TD
    START(["用户请求"]) --> router["router<br/>意图分类 + 规则兜底"]

    router -->|"weather / memory / general"| agent["agent<br/>上下文裁剪 + 工具绑定"]
    router -->|multi| planner["planner<br/>拆分 1-3 个任务"]
    router -->|code| coder["coder<br/>生成 Python 代码"]

    subgraph 常规路径
        agent -->|有 tool_calls| tools["tools<br/>审批 / 执行 / 外置 / 审计"]
        tools --> agent
        agent -->|无 tool_calls| END1(["END"])
    end

    subgraph 多任务路径
        planner --> supervisor["supervisor<br/>分派待办任务"]
        supervisor -->|有待办| worker["worker_agent<br/>单任务执行"]
        supervisor -->|全部完成| aggregator["aggregator<br/>汇总结果"] --> END2(["END"])
        worker -->|需工具| tools
        worker -->|任务完成| supervisor
        tools -->|"multi 且任务进行中"| worker
    end

    subgraph 代码路径
        coder --> reviewer["reviewer<br/>结构化审查"]
        reviewer -->|"未通过且轮次 < 3"| coder
        reviewer -->|"通过 / 达上限"| finalize["finalize<br/>最终回复"] --> END3(["END"])
    end
```

## 目录结构

```
agent_app/
├── app/
│   ├── main.py                  # FastAPI 应用、lifespan 初始化、编译图
│   ├── config.py                # 环境变量与 5 个 SQLite 路径
│   ├── api/routes.py            # /chat、/approve，SSE 流式响应
│   ├── graph/
│   │   ├── builder.py           # 状态图节点与条件边定义
│   │   ├── routing.py           # 所有条件跳转逻辑
│   │   └── nodes/               # router / agent / tools / planner / ...
│   ├── models/                  # AgentState、Pydantic Schema、三个 LLM 实例
│   ├── tools/                   # 工具注册表与按路由的工具分组
│   ├── context/                 # 摘要、裁剪、原子单元、token 估算
│   └── persistence/             # 审计、artifact、长期记忆、会话归属
├── data/                        # 运行时自动生成的 SQLite 数据库（不入库）
├── .env.example                 # 环境变量模板
├── requirements.txt
├── LICENSE                      # MIT
└── README.md
```

## 快速开始

**环境要求**：Python 3.10+（本机验证于 3.13）、一个可用的智谱 GLM API Key。

```bash
# 1. 克隆并进入项目
git clone <你的仓库地址>
cd agent_app

# 2. 创建虚拟环境
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS / Linux: source .venv/bin/activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 配置密钥
cp .env.example .env      # Windows: copy .env.example .env
# 编辑 .env，填入 ZHIPU_API_KEY

# 5. 启动服务（默认 0.0.0.0:8000）
python -m app.main
# 或：uvicorn app.main:web_app --reload
```

启动后访问 `http://localhost:8000/docs` 查看 FastAPI 自动生成的接口文档。`data/` 目录及 5 个 SQLite 库会在首次启动时自动创建，无需手动建表。

## API

两个接口都返回 `text/event-stream`。事件统一为 `data: {JSON}\n\n` 格式，流以 `data: [DONE]\n\n` 结束。

| 事件 `type` | 字段 | 含义 |
| --- | --- | --- |
| `token` | `content` | 面向用户的模型输出片段 |
| `interrupt` | `payload` | 图挂起，等待人工审批（含 `action`、`args`、`question`） |
| `completed` | `reply` | 本轮最终回复 |
| `error` | `message` | 执行异常信息 |

### POST /chat

```json
{"thread_id": "t1", "user_id": "u1", "message": "北京天气怎么样？"}
```

```bash
curl -N -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"thread_id":"t1","user_id":"u1","message":"北京天气怎么样？"}'
```

`thread_id` 相同的请求共享会话状态；首次请求会初始化完整 state，后续请求只追加一条 `HumanMessage`。命中敏感工具时流里会出现 `interrupt` 事件。

### POST /approve

```bash
curl -N -X POST http://localhost:8000/approve \
  -H "Content-Type: application/json" \
  -d '{"thread_id":"t1","user_id":"u1","approved":true}'
```

`approved: false` 时工具不执行，模型会收到「用户拒绝」的提示并尝试换一种方式回答。若无挂起任务返回 400；`thread_id` 归属不符返回 403。

### 请求示例

| 输入 | 走向 |
| --- | --- |
| `"你好，介绍一下自己"` | `general` → agent 直接回复 |
| `"北京天气怎么样？"` | `weather` → 触发 `get_weather`，需人工审批 |
| `"记住我以后都用华氏度"` | `memory` → 写入长期记忆 |
| `"查一下上海天气，并记住我偏好华氏度"` | `multi` → planner 拆两个任务 → supervisor/worker → aggregator |
| `"写一个判断回文字符串的 Python 函数"` | `code` → coder/reviewer 循环 → finalize |

## 配置

在 `.env` 中配置，未填项使用 `app/config.py` 中的默认值。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `ZHIPU_API_KEY` | — | **必填**，智谱 API Key，缺失时启动即报错 |
| `MODEL_NAME` | `glm-5.3-flash` | 模型名，可按账号可用模型调整 |
| `ZHIPU_BASE_URL` | `https://open.bigmodel.cn/api/paas/v4/` | OpenAI 兼容端点 |
| `LANGSMITH_TRACING` | 未设置 | 设为 `true` 开启追踪 |
| `LANGSMITH_API_KEY` | 未设置 | LangSmith 密钥 |
| `EXTERNALIZE_CHARS` | `500` | 工具结果超过该字符数时外置为 artifact |
| `RECENT_CHARS_BUDGET` | `6000` | 送入模型的近期消息字符预算 |
| `MIN_SUMMARIZE_CHARS` | `1200` | 触发滚动摘要的字符阈值 |
| `MIN_SUMMARIZE_MESSAGES` | `6` | 触发滚动摘要的消息数阈值 |

## 数据存储

`data/` 下共 5 个 SQLite 数据库，全部由代码自动初始化，且已在 `.gitignore` 中排除。

| 文件 | 用途 |
| --- | --- |
| `agent_memory.db` | LangGraph checkpoint，会话状态与挂起点 |
| `long_term_memory.db` | 按用户隔离的长期记忆 Store |
| `artifacts.db` | 外置的大工具结果 |
| `audit.db` | 结构化审计事件日志 |
| `thread_meta.db` | `thread_id` ↔ `user_id` 归属关系 |

## 内置工具

| 工具 | 说明 |
| --- | --- |
| `get_weather(city)` | 返回模拟天气数据（固定 22°C 晴天），**属于敏感工具，需人工审批** |
| `calcular(a, b, op, save_as)` | 四则运算，可通过 `save_as` 回写业务状态字段 |
| `read_artifact(artifact_id, offset, limit, query)` | 分页/关键词读取外置结果 |
| `remember_memory(key, value)` | 写入当前用户长期偏好，`user_id` 由运行时注入 |
| `recall_memory(query)` | 召回当前用户长期记忆 |

## 说明与限制

- `get_weather` 是示例用的模拟数据，不接入真实天气服务；接入真实 API 时把 `app/tools/weather.py` 换成实际调用即可。
- `user_id` 仅用于会话与记忆隔离，**不是身份认证**；服务未实现鉴权，若要公网部署需自行在 API 层加认证、限流与 HTTPS。
- 代码生成/审查链路只由模型产出代码文本，不会在本地执行生成的代码。
- 本项目偏向教学与实验，生产使用建议补充测试、连接池管理与密钥轮换策略。

## 许可证

[MIT](LICENSE) © 2026 Aimer
