# CR Agent 项目架构与核心机制详解

## 一、项目架构层次

```
cr_agent_project/
├── app/
│   ├── __init__.py
│   │
│   ├── schema/                   # 1. 状态与数据契约层
│   │   ├── state.py              # 定义 CRAgentState 和 SingleFileState (状态黑板)
│   │   └── data_models.py        # Pydantic 模型 (比如对 LLM 输出结果的严格校验)
│   │
│   ├── services/                 # 2. 外部服务交互层 (真正的干活层)
│   │   ├── git_service.py        # 封装 GitLab/GitHub 的 API 调用 (获取 Diff、发评论)
│   │   └── llm_service.py        # 封装 OpenAI/LiteLLM 的底层调用逻辑
│   │
│   ├── prompts/                  # 3. 提示词工程层
│   │   └── cr_system_prompt.py   # 集中管理所有 System Prompts，方便版本控制与调优
│   │
│   ├── nodes/                    # 4. 业务节点层 (连接 State 和 Service)
│   │   ├── fetch_node.py         # 包含 fetch_and_filter_node
│   │   ├── review_node.py        # 包含 review_single_file_node
│   │   └── summary_node.py       # 包含 summary_node
│   │
│   ├── core/                     # 5. 核心基建层
│   │   └── database.py           # ThreadedConnectionPool 和 PostgresSaver
│   │
│   └── workflow.py               # 6. 图编排层 (仅负责把上面的组件拼装成有向图)
│
├── .env                          # 环境变量 (API Keys, DB URIs)
├── requirements.txt              # 依赖管理
└── main.py                       # FastAPI 入口 (接收 Webhook，触发 workflow.invoke)
```

---

## 二、核心概念

### 2.1 状态黑板 (Global State)

LangGraph 中所有节点共享同一个状态对象，通过读写这个"黑板"来传递数据。

```python
from typing import TypedDict, Annotated
import operator

class CRAgentState(TypedDict):
    mr_id: str
    raw_diff: str
    clean_file_diffs: list[dict]
    review_comments: Annotated[list[str], operator.add]  # Reducer 控制合并行为
    final_report: str
```

### 2.2 Reducer (状态合并策略)

定义当多个节点同时更新同一个状态字段时，这些更新如何合并。

| Reducer | 写法 | 效果 | 适用场景 |
|---------|------|------|---------|
| **覆盖** | 无 `Annotated` 或 `lambda old, new: new` | 新值替换旧值 | `mr_id`, `repo_name` |
| **追加** | `operator.add` | 列表/字符串拼接 | `review_comments` 累积多轮意见 |
| **自定义** | 任意函数 `f(old, new)` | 按你的逻辑合并 | 复杂状态合并 |

### 2.3 Send API (Fan-out 并发分发)

LangGraph 实现动态并行的核心机制。路由函数返回 `Send` 列表时，LangGraph 会为每个 `Send` 拉起一个独立的并行节点。

```python
from langgraph.constants import Send

def route_to_parallel_reviews(state: CRAgentState):
    files = state.get("clean_file_diffs", [])
    return [
        Send("review_file", {"filename": f["filename"], "content": f["content"]})
        for f in files
    ]
```

---

## 三、Map-Reduce 完整流程

### 3.1 进入 Review 节点之前

**Step 1: Fetch 节点执行完毕**

`fetch_and_filter_node` 完成工作：
- 调用 GitHub API 拉取 MR 原始 Diff
- 规则过滤掉 `yarn.lock`、`node_modules/` 等垃圾文件
- 按文件拆分，生成 `clean_file_diffs` 列表

此时全局状态黑板：

```
CRAgentState
├─ mr_id: "MR-42"
├─ raw_diff: "..."
├─ clean_file_diffs: [
│    {"filename": "auth.py", "content": "def login():\n    pass"},
│    {"filename": "payment.py", "content": "def pay(amt):\n    return amt"}
│ ]
├─ review_comments: []          (空的，等待填充)
└─ error_msg: ""
```

**Step 2: 条件边路由执行**

`route_to_parallel_reviews(state)` 读取 `clean_file_diffs`，返回 `Send` 列表：

```python
return [
    Send("review_file", {"filename": "auth.py", "content": "..."}),
    Send("review_file", {"filename": "payment.py", "content": "..."})
]
```

**Step 3: 状态转换：全局 → 局部**

每个 `Send` 携带的数据被包装成 `SingleFileState`（精简子状态）：

```
分支 1: SingleFileState              分支 2: SingleFileState
├─ filename: "auth.py"                ├─ filename: "payment.py"
└─ content: "def login():\n    pass"  └─ content: "def pay(amt):\n    return amt"
```

两个分支**互不相干，并行执行**。

### 3.2 Review 节点处理中

**Step 4: Worker 实例化并调用**

LangGraph 找到 `"review_file"` 名下的可调用对象，对每个分支调用：

```python
worker = ReviewFileNodeWorker(llm_service=my_llm)

# 分支 1
result_1 = await worker({"filename": "auth.py", "content": "..."})

# 分支 2（并行执行）
result_2 = await worker({"filename": "payment.py", "content": "..."})
```

**Step 5: Worker 内部执行**

```python
async def __call__(self, state: dict):
    validated = SingleFileState(**state)   # 运行时校验

    async with self.semaphore:             # 并发控制
        comment = await asyncio.to_thread(
            self.llm_service.chat_text,
            prompt_config=CR_EXPERT_SYSTEM_PROMPT,
            filename="auth.py",
            content="def login():\n    pass"
        )

    return {"review_comments": ["### `auth.py`\nLGTM"]}
```

### 3.3 Review 节点输出之后

**Step 6: 结果合并回全局黑板 (Fan-in / Reduce)**

`review_comments` 字段使用 `operator.add` 作为 Reducer，列表追加合并：

```python
# 初始: review_comments = []
# result_1 合并后: ["### `auth.py`\nLGTM"]
# result_2 合并后: ["### `auth.py`\nLGTM", "### `payment.py`\n**[🔴 Bug]**..."]
```

更新后的全局状态：

```
CRAgentState
├─ review_comments: [
│    "### `auth.py`\nLGTM",
│    "### `payment.py`\n**[🔴 潜在 Bug]** 缺少金额校验..."
│ ]
└─ ...
```

**Step 7: 汇聚到 Summary 节点**

所有 `review_file` 分支完成后，LangGraph 触发下游边：

```python
builder.add_edge("review_file", "summary")
```

`summary_node` 读取 `review_comments`，调用 LLM 汇总生成最终报告。

---

## 四、关键设计要点

### 4.1 分层职责

| 层级 | 职责 | 是否包含路由逻辑 |
|------|------|---------------|
| `services/` | 纯技术积木（Git API、LLM API） | ❌ 不包含 |
| `nodes/` | 单个节点的业务逻辑（读写状态） | ❌ 不感知图结构 |
| `workflow.py` | 图的拓扑结构、节点连接、并发策略 | 路由逻辑在这里 |

### 4.2 并发控制

```python
class ReviewFileNodeWorker:
    def __init__(self, llm_service):
        self.semaphore = asyncio.Semaphore(settings.MAX_CONCURRENCY)

    async def __call__(self, state):
        async with self.semaphore:   # 同时最多 N 个 LLM 请求
            comment = await self.llm_service.review(...)
```

`Semaphore(N)` = "同时最多允许 N 个任务运行，第 N+1 个排队等待。"

### 4.3 依赖注入

```python
# 创建实例时注入依赖
worker = ReviewFileNodeWorker(llm_service=my_llm)

# 实例本身是可调用对象，直接注册到 LangGraph
builder.add_node("review_file", worker)
```

消灭全局变量，支持 Mock 单元测试。

---

## 五、环境配置

### 5.1 .env 文件

```bash
# GitHub Token（多个用逗号分隔，支持轮询）
GITHUB_TOKENS=ghp_AAAAAAAAA,ghp_BBBBBBBBB,ghp_CCCCCCCCC

# Redis
REDIS_URL=redis://localhost:6379/0

# LLM
DASHSCOPE_API_KEY=sk-xxxxxxxxxxxxxxxx
LLM_MODEL=qwen3-30b-a3b

# 并发控制
MAX_CONCURRENCY=5
```

### 5.2 本地 Redis 启动

```bash
docker run -d --name redis-local -p 6379:6379 redis:7-alpine
```

---

## 六、Token 轮询机制

```python
class TokenPoolManager:
    def __init__(self):
        self.tokens = os.getenv("GITHUB_TOKENS", "").split(",")
        self.redis_client = redis.from_url(os.getenv("REDIS_URL"))
        self.counter_key = "cr_agent:github_token_counter"

    def get_next_token(self) -> str:
        # Redis INCR 是原子操作，保证多进程返回唯一递增数字
        current_count = self.redis_client.incr(self.counter_key)

        # 取模运算实现均匀轮询
        token_index = current_count % len(self.tokens)
        return self.tokens[token_index]
```

---

## 七、Qwen3 接入

```python
from openai import OpenAI

client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1"
)

response = client.chat.completions.create(
    model="qwen3-30b-a3b",
    messages=[
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]
)
```

---

## 八、Webhook 触发

```python
from fastapi import FastAPI, Request

app = FastAPI()

@app.post("/webhook/github")
async def handle_github_webhook(request: Request):
    payload = await request.json()

    if payload.get("action") == "opened":
        pr_number = payload["pull_request"]["number"]
        repo = payload["repository"]["full_name"]

        # 触发 CR Agent
        result = graph.invoke(
            {"mr_id": str(pr_number), "repo_name": repo},
            config={"configurable": {"thread_id": f"pr-{pr_number}"}}
        )

    return {"status": "ok"}
```

---

## 九、一句话总结

> **Fetch 节点把大 Diff 拆成文件列表写到黑板 → 路由函数用 `Send` 把每个文件分发成独立并行任务 → Worker 只看到自己那个文件的状态 → 各 Worker 并发审查 → 结果通过 `operator.add` 聚合回全局黑板的 `review_comments` 列表 → 所有完成后流向 Summary 节点汇总生成最终报告。**
