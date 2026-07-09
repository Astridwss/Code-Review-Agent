# 搭架子： 用 LangGraph 定义这个 Agent 的状态图（State Graph）

- 全局状态黑板 (CRAgentState)： 这是图流转的灵魂。Agent 的每一个步骤都在读写这个字典（字典这里不合适，应该做状态持久化和多并发状态隔离。状态持久化采用的工具是langgraph内置的checkpoint.postgres，postgres是关系型数据库（主流选型是**PostgreSQL (PgSQL)，为什么不选redis原因在下面会讲**）。因此在使用**postgres**时要先与数据库建立连接，连接数据库不采用单点连接，采用连接池连接，这样支持并发。然后将状态黑板与postgres绑定）。我们定义了 mr_id (入参)、diff_content (中间数据)、review_comments (出参) 等关键字段。
- 单一职责的节点 (Nodes)： 将业务拆分为 fetch_diff、review_code、post_comment。这就像流水线上的三个工人，彼此解耦，方便后续单独调试和替换。
- 条件流转 (Conditional Edges)： 在真实业务中，不是每一次 Review 都要发评论的（比如代码没问题，或者拉取 Diff 失败了）。我们在代码中加入了一个条件边 check_if_need_comment，展现了你对系统容错性和边界情况的考虑。

# 写逻辑： 编写获取 Diff、调用 LLM 审查、发布评论的 Node（节点）函数

## fetch_diff_node 感知节点，获取Diff

  `call_git_api`具体的开发要面临两个问题：

1. 拉取代码api限流导致429 （Too Many Requests）
  采用令牌池，将多个令牌存入redis。通过轮询使用令牌，避免单个token请求频率过高。
   利用 Redis 单线程的原子递增命令（`INCR`），结合取模运算（Modulo）来实现绝对安全的分布式轮询。”
2. **Token 爆炸问题**：如果开发者提交的 Diff 包含了 10 万行代码改动，超出了大模型的最大上下文限制，大脑会宕机。在代码逻辑上，你怎么做文本截断或者分块阅读？解决办法：
  **第一步：规则层面的物理过滤（Rule-based Filtering）—— “先把垃圾扔掉”**
  - **答题：**解决 Token 爆炸的第一步永远不是靠算法，而是靠工程规则。一个巨大的 MR 中，真正需要大模型去审查的核心业务逻辑代码可能只占 20%。我会写一段前置的正则匹配脚本，直接过滤掉所有自动生成的锁文件（如 package-lock.json、yarn.lock）、静态资源（.svg、.png）、压缩后的前端代码（.min.js）以及配置文件。这一步就能砍掉至少 50% 的无效 Token。
   **第二步：架构层面的分而治之（Map-Reduce 范式）—— “并行化拆分”**
  - **答题：**“过滤之后，如果 Diff 依然很大，绝对不能硬塞。在 LangGraph 架构下，我会引入 Map-Reduce 的思想来重构图节点。我不会把整个 MR 当作一个 Prompt 输入，而是按文件（File-level）将 Diff 进行拆分。
  利用 LangGraph 最新的并行能力，我会分发出多个子任务（Map），让大模型**并行**去 Review 每一个独立的代码文件。每个并发请求的 Token 都很小，不仅绕过了窗口限制，还大幅提升了审查速度。最后，再加一个 reduce_node，用一个小模型把所有文件的审查意见汇总合并，输出最终的 Markdown 报告。”
   **第三步：算法与代码层面的精准截断（AST / Context Pruning）—— “只给必要的上下文”**
  - **答题：** “如果遇到了极端情况——单个文件的改动就超过了 Token 限制，该怎么办？这就需要深入到代码的抽象语法树（AST）层面。
  首先，调用 Git API 时我会强制使用 `git diff -U3`，只拉取改动行上下 3 行的上下文，绝不拉取全量文件。
  其次，如果逻辑极度复杂，我会写一个轻量级的 Python 脚本（借助 `tree-sitter` 等工具）解析代码结构。 **我只把被修改的那个函数块（Function Block），以及它依赖的函数签名提取出来喂给模型** ，而把该文件中其他几千行没改动的代码直接丢弃。这样喂给大模型的数据，不仅 Token 极短，而且全是‘高信息密度的精华’。”

- Prompt 工程：怎么设计指令，逼迫大模型严格按照“【严重级别】+【代码行号】+【修改建议】”的结构化格式输出，而不说废话？

## review_node 思考节点，进行代码审查


```
全局状态黑板 (CRAgentState)
├─ mr_id: "MR-42"
├─ clean_file_diffs: [                    ← fetch_node 写入
│    {"filename": "auth.py", "content": "..."},
│    {"filename": "payment.py", "content": "..."}
│ ]
└─ review_comments: []                    ← Map 节点要写入这里

        ↓
条件边路由 (Send API)
        ↓
Send("review_file", {"filename": "auth.py", "content": "..."})   ← 只传一个文件
Send("review_file", {"filename": "payment.py", "content": "..."})  ← 只传一个文件
        ↓
每个 Send 创建一个独立的 SingleFileState
        ↓
ReviewFileNodeWorker.__call__(state) 审核节点被调用
        ↓
返回 {"review_comments": ["..."]}        ← operator.add 合并回全局黑板
```

## post_comment_node 行动节点，提交审查意见

# 做接口： 用 FastAPI 把它包装成一个接收 Webhook 的服务。

   触发： Webhook 收到 MR-1024。
   初始化： FastAPI 后端在 PostgreSQL 中新建一条 thread_id = "MR-1024" 的记录。
   执行节点 A： 拿到 Diff，LangGraph 自动更新 Postgres。
   意外宕机： 进程死掉。
   恢复： 重启服务，LangGraph 拿着 MR-1024 去 Postgres 查到上一次断点在节点 A。
   继续流转： 从节点 B（大模型审查）接着往下跑，完美实现状态恢复。

# 为什么首选 PostgreSQL (搭配 JSONB)？

- **复杂对象存储：** 我们的状态黑板里不仅有字符串，还有巨长的 Diff 代码、大模型生成的 JSON 格式审查结果、甚至是列表。PostgreSQL 对 `JSONB` 格式的支持极度完美，能够非常方便地存储和结构化检索。
- **Time-Travel (时间旅行/版本追踪)：** LangGraph 的 Checkpointer 不仅存最新状态，还会存 **历史切片** 。PostgreSQL 这种关系型数据库非常适合做版本控制（比如你想查看 Agent 在第二个节点时的思考状态，这叫做“可观测性”）。**Dify** 的底层数据库核心也是 Postgres。

# Redis 适合什么场景？

- Redis 确实被支持（`RedisSaver`），但它更适合作为**极高频、不需要长久落盘**的短期缓存。比如在非常注重毫秒级延迟的对话路由网关中，用来做高速的状态流转。
- 但对于像“自动写单测”、“代码审查”这种可能要挂起等待几个小时、且极具审计价值的长周期任务，持久化到 Postgres 是更稳妥的架构。

# 什么是Map-Reduce范式？

Reducer = "**状态的合并策略**"，重构图节点。当多个节点/并行同时更新同一个状态字段时，这些更新的状态如何合并的规则。

reduce发生在节点返回之后，状态更新之前。确保**并发/多节点**更新时的数据一致性。

```
节点A执行 ──► 返回 {"review_comments": "A的意见"}
            	↓
     	Reducer 被调用: operator.add(old="", new="A的意见")
            	↓
     	状态更新: review_comments = "A的意见"
            	↓
节点B执行 ──► 返回 {"review_comments": "B的意见"}
            	↓
     	Reducer 被调用: operator.add(old="A的意见", new="B的意见")
            	↓
     	状态更新: review_comments = "A的意见B的意见"
```

# `Send` + `operator.add` 这对核心组合？

这是 Map-Reduce 在 LangGraph 中的 **标准范式** ：

- `Send` 负责  **==Fan==-out** （动态拉起 N 个并行任务）#Map
- `Annotated[list[str], operator.add]` 负责  **==Fan==-in/Reduce** （自动合并结果）#Reduce