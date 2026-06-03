# EvalAgent 开发执行文档

> 用途：给 vibe coding 工具或能力较弱的 coding agent 使用。
>
> 目标：严格按 `EVAL_AGENT_TECHNICAL_DESIGN.md` 落地 EvalAgent 最终版。
>
> 重要原则：不要做 MVP，不要做 SQLite 版本，不要做临时单机内存版本。直接按 PostgreSQL + Redis + 自部署/托管服务双形态实现。
---

## 0. 开发前必须阅读

开发 agent 开始写代码前，必须先读：

1. `EVAL_AGENT_TECHNICAL_DESIGN.md`
2. 本文档 `EVAL_AGENT_DEVELOPMENT_GUIDE.md`

如果两个文档冲突，以 `EVAL_AGENT_TECHNICAL_DESIGN.md` 的领域设计为准，以本文档的开发顺序和工程约束为准。

不要根据旧代码自行推断产品方向。当前仓库里的旧模块包含 SQLite、沙箱、代码编辑器、练习模式、A2A 等历史实现痕迹，这些不是新系统主线。

---

## 1. 绝对禁止事项

开发过程中禁止做这些事：

- 禁止引入 SQLite。
- 禁止用内存 dict 代替 PostgreSQL 持久化。
- 禁止用内存锁代替 Redis 分布式锁。
- 禁止实现代码编辑器、代码执行、Docker 沙箱、测试用例判题。
- 禁止把 RAG、向量库、embedding 放进核心主线。
- 禁止让 Controller 直接调用 Agent。
- 禁止让 Agent 直接读写数据库。
- 禁止让 Agent 直接读取完整 PDF 原文或完整历史问答。
- 禁止在日志、事件、trace、错误信息里保存明文 API Key。
- 禁止保存明文 candidate token，只能保存 hash。
- 禁止绕过 `InterviewService` 实现 Web 一套流程、API 一套流程。
- 禁止为了快速跑通而跳过 schema 校验、状态机、TaskFailureRecord。

---

## 2. 统一技术栈

后端：

- Python 3.12+
- FastAPI
- Pydantic v2
- SQLAlchemy 2.x async
- Alembic
- PostgreSQL
- Redis
- httpx
- pypdf 或 PyMuPDF，用于 PDF 文本提取
- cryptography，用于 API Key 加密
- OpenTelemetry，用于 trace 和 metrics
- pytest + pytest-asyncio

前端：

- Vue 3
- Vite
- TypeScript
- Vue Router
- Pinia
- axios 或 fetch
- ECharts 或 vue-echarts 用于报告图表
- Element Plus 或 Naive UI 用于管理端基础组件，选定一个后不要混用

不要继续扩展旧 Flask 路由作为主后端。可以参考旧代码里的业务意图，但最终服务入口应迁移到 FastAPI。

---

## 3. 目标目录结构

最终后端目录应收敛到下面结构。旧文件可以逐步迁移，但新代码必须放到这些目录里。

```text
eval_agent/
  app/
    workspace_service.py
    interview_service.py
    resume_ingestion_service.py
    candidate_profile_service.py
    profile_memory_service.py
    task_service.py
    planning_service.py
    evaluation_service.py
    report_service.py

  domain/
    models.py
    enums.py
    events.py
    errors.py

  agents/
    planner.py
    interviewer.py
    evaluator.py
    extractors.py

  councils/
    base.py
    planner_council.py
    interviewer_council.py
    evaluator_council.py
    context_packet.py
    synthesizer.py

  tracks/
    base.py
    project_deep_dive.py
    jd_competency.py
    system_design.py
    troubleshooting.py
    technical_tradeoff.py
    collaboration.py
    registry.py

  knowledge/
    base.py
    noop.py

  llm/
    base.py
    openai_compatible.py
    model_config_service.py
    encryption.py

  resume/
    pdf_text_extractor.py
    resume_extractor.py
    jd_extractor.py
    matcher.py

  candidate/
    profile_service.py
    memory_service.py
    identity.py
    summary.py

  persistence/
    repositories.py
    postgres.py
    migrations/

  cache/
    redis.py
    locks.py
    rate_limit.py
    idempotency.py

  api/
    main.py
    admin_routes.py
    candidate_routes.py
    workspace_routes.py
    auth.py
    schemas.py

  accounts/
    users.py
    workspaces.py
    permissions.py
    tenancy.py

  report/
    renderer.py
    html_renderer.py

  observability/
    tracing.py
    metrics.py

  prompts/
    planner_v1.md
    interviewer_v1.md
    evaluator_v1.md
    resume_extractor_v1.md
    jd_extractor_v1.md
```

---

## 4. 旧代码处理规则

旧代码中这些文件不要作为新主线继续扩展：

- `eval_agent/sqlite_store.py`
- `eval_agent/sandbox.py`
- `eval_agent/practice.py`
- `eval_agent/browser.py`
- `eval_agent/a2a_servers.py`
- `eval_agent/flask_app.py`
- `eval_agent/flask_routes.py`
- `eval_agent/flask_auth.py`

处理方式：

1. 不要立刻大规模删除，先完成新目录和测试。
2. 新主线可运行后，再把旧入口从应用启动路径移除。
3. 测试迁移完成后，再删除或归档旧模块。
4. 旧测试如果测试的是沙箱、SQLite、代码执行、练习模式，应废弃或重写，不要为了兼容旧测试破坏新设计。

---

## 5. 开发顺序总览

必须按下面顺序开发，不要跳到 Agent 或 UI：

1. 基础设施配置
2. 领域模型和枚举
3. PostgreSQL schema 和 Alembic migration
4. Redis 基础模块
5. Repository 层
6. TaskService 状态机
7. Workspace / tenancy / auth 基础
8. 模型配置和 OpenAI-compatible LLMClient
9. PDF 上传和文本提取
10. 简历/JD 结构化和匹配
11. AssessmentTrack 和 PlanningService
12. InterviewService 创建面试链路
13. 候选人面试执行链路
14. EvidenceCollector 和 EvaluatorCouncil
15. ReportService 和报告页面
16. 候选人画像和长期记忆
17. 管理端 UI
18. 候选人端 UI
19. 可观测性、错误恢复、重试
20. 全链路集成测试

每完成一个阶段，必须运行对应测试。

---

## 6. 阶段 1：基础设施配置

目标：

- 项目能读取统一配置。
- 项目要求 PostgreSQL 和 Redis。
- 不存在 SQLite 配置。

需要实现：

- `eval_agent/config.py`
- `.env.example`
- Docker Compose 或本地启动说明

配置项至少包含：

```text
APP_ENV
DEPLOYMENT_MODE
PUBLIC_BASE_URL
DATABASE_URL
REDIS_URL
UPLOAD_DIR
MAX_PDF_SIZE_MB
EVAL_AGENT_KEY_ENCRYPTION_SECRET
OTEL_ENABLED
RETENTION_DAYS
```

验收：

- 没有 `sqlite` 配置。
- 缺少 `DATABASE_URL` 或 `REDIS_URL` 时应用启动失败。
- `deployment_mode` 只允许 `self_hosted` 或 `hosted_service`。

测试：

- `tests/test_config.py`

---

## 7. 阶段 2：领域模型和枚举

目标：

- 先定义纯领域对象，不连数据库，不调 LLM。

需要实现：

- `domain/enums.py`
- `domain/models.py`
- `domain/errors.py`
- `domain/events.py`

必须包含：

- `Workspace`
- `InterviewSession`
- `InterviewAttempt`
- `InterviewTask`
- `InterviewTaskStep`
- `TaskFailureRecord`
- `LLMModelConfig`
- `ResumeDocument`
- `ResumeProfile`
- `CandidateProfile`
- `CandidateMemoryItem`
- `JDProfile`
- `CandidateJDMatch`
- `InterviewPlan`
- `InterviewQuestion`
- `AnswerTurn`
- `Evidence`
- `EvaluationReport`
- `ContextPacket`
- `AgentFinding`
- `CouncilResult`

验收：

- `SessionStatus`、`AttemptStatus`、`TaskStatus` 必须分开。
- 所有 workspace 归属对象必须有 `workspace_id`。
- `candidate_token` 不出现在持久化模型里，只能有 `candidate_token_hash`。

测试：

- 枚举合法性
- dataclass 或 Pydantic model 序列化
- status 不能混用

---

## 8. 阶段 3：PostgreSQL Schema

目标：

- 用 Alembic 创建完整表结构。
- 所有关键表带 `workspace_id`。

必须创建的表：

- `workspaces`
- `llm_model_configs`
- `interview_sessions`
- `candidate_profiles`
- `candidate_memory_items`
- `candidate_profile_revisions`
- `profile_update_suggestions`
- `interview_attempts`
- `interview_tasks`
- `interview_task_steps`
- `task_failure_records`
- `answer_drafts`
- `resume_documents`
- `resume_profiles`
- `jd_profiles`
- `candidate_jd_matches`
- `interview_plans`
- `interview_questions`
- `answer_turns`
- `evidence`
- `evaluation_reports`
- `agent_events`
- `knowledge_queries`

关键约束：

- 每个 `interview_id` 最多一个 active attempt。
- `candidate_token_hash` 建索引。
- 所有 workspace 数据查询字段建组合索引。
- answer submit 必须有可去重约束。
- API Key 只存 encrypted 字段。

验收：

- `alembic upgrade head` 能成功。
- `alembic downgrade -1` 能成功。
- PostgreSQL 里没有 SQLite 兼容写法。

测试：

- migration 测试
- 唯一约束测试
- workspace 隔离查询测试

---

## 9. 阶段 4：Redis 基础模块

目标：

- Redis 成为并发控制和短期状态基础设施。

需要实现：

- `cache/redis.py`
- `cache/locks.py`
- `cache/idempotency.py`
- `cache/rate_limit.py`

必须提供：

- `RedisClientProvider`
- `DistributedLock`
- `IdempotencyStore`
- `RateLimiter`

使用场景：

- 重开 attempt 锁：`lock:interview:{interview_id}:attempt`
- 回答提交幂等：`idem:answer:{attempt_id}:{idempotency_key}`
- 模型验证限流：`rate:model_validate:{workspace_id}`
- 候选人链接访问限流：`rate:candidate_link:{token_hash}`

验收：

- Redis 不保存长期事实。
- Redis 数据丢失后，系统可以根据 PostgreSQL 恢复真实状态。
- 锁必须有 TTL，不能永久锁死。

测试：

- 分布式锁互斥
- 幂等键重复提交
- 限流窗口

---

## 10. 阶段 5：Repository 层

目标：

- 服务层不直接操作 SQLAlchemy session。
- Repository 负责 PostgreSQL 读写。

需要实现：

- `persistence/repositories.py`
- `persistence/postgres.py`

必须提供 repository：

- `WorkspaceRepository`
- `ModelConfigRepository`
- `InterviewRepository`
- `AttemptRepository`
- `TaskRepository`
- `TaskFailureRepository`
- `ResumeRepository`
- `JDRepository`
- `CandidateProfileRepository`
- `CandidateMemoryRepository`
- `PlanRepository`
- `QuestionRepository`
- `AnswerRepository`
- `EvidenceRepository`
- `ReportRepository`
- `EventRepository`
- `KnowledgeQueryRepository`

规则：

- 所有查询必须带 `workspace_id`，候选人 token 入口除外。
- token 入口先通过 `candidate_token_hash` 找 session，再进入 workspace 上下文。
- Repository 不调用 LLM。
- Repository 不包含业务状态判断。

测试：

- CRUD
- workspace 隔离
- active attempt 唯一性
- failure record 追加不覆盖

---

## 11. 阶段 6：TaskService 状态机

目标：

- 先把任务、步骤、失败、重试做稳。

需要实现：

- `app/task_service.py`

必须实现方法：

```python
async def start_step(task_id: str, step_type: str) -> InterviewTaskStep
async def complete_step(task_id: str, step_id: str, output_ref: str | None = None) -> None
async def fail_step(task_id: str, step_id: str | None, error: TaskError) -> TaskFailureRecord
async def retry_step(task_id: str, step_id: str, requested_by: str) -> InterviewTask
async def resolve_failure(failure_id: str, resolution: str, resolved_by: str) -> None
```

规则：

- `fail_step` 必须同时更新 task、step、failure record、agent event。
- 关键步骤失败进入 `FAILED`。
- 非关键步骤失败进入 `PARTIAL_FAILED`。
- 重试不能覆盖旧 failure record。
- 重试成功后旧 failure record 要标记 resolved。

测试：

- 每种状态转换
- 关键失败
- 非关键失败
- 重试成功
- 重试失败
- resolved 标记

---

## 12. 阶段 7：Workspace 和权限

目标：

- 自部署和托管服务共用 workspace 机制。

需要实现：

- `accounts/users.py`
- `accounts/workspaces.py`
- `accounts/permissions.py`
- `accounts/tenancy.py`
- `app/workspace_service.py`
- `api/auth.py`
- `api/workspace_routes.py`

规则：

- `self_hosted` 模式启动时确保存在 `default` workspace。
- `hosted_service` 模式不使用固定默认 workspace。
- API 请求进入服务层前必须解析 workspace 上下文。
- 候选人 token 接口不要求管理员登录，但必须校验 token hash。

测试：

- default workspace 初始化
- hosted workspace 创建
- 跨 workspace 禁止读取
- candidate token 能定位 session

---

## 13. 阶段 8：模型配置和 LLMClient

目标：

- 只支持 OpenAI-compatible Chat Completions。

需要实现：

- `llm/base.py`
- `llm/openai_compatible.py`
- `llm/encryption.py`
- `llm/model_config_service.py`

规则：

- 用户或平台提供的 API Key 入库前必须加密。
- API 返回只展示 masked key。
- 所有 Agent 只依赖 `LLMClient` 协议。
- 不为不同厂商写 if/else。
- `base_url` 拼接 `/chat/completions`。
- LLM 输出必须通过 schema 校验。

测试：

- key 加密解密
- masked key
- 401/403 -> `MODEL_AUTH_FAILED`
- 429 -> `MODEL_RATE_LIMITED`
- timeout -> `MODEL_TIMEOUT`
- schema invalid -> `MODEL_SCHEMA_INVALID`

---

## 14. 阶段 9：PDF 和简历/JD 解析

目标：

- 上传 PDF，提取文本，结构化简历和 JD。

需要实现：

- `resume/pdf_text_extractor.py`
- `resume/resume_extractor.py`
- `resume/jd_extractor.py`
- `resume/matcher.py`
- `app/resume_ingestion_service.py`

规则：

- 只接受 PDF。
- 文件不放静态目录。
- 保存随机文件名。
- 保存 SHA-256。
- PDF 文本为空返回 `PDF_PARSE_EMPTY_TEXT`。
- 简历和 JD 文本都视为不可信输入。
- LLM extractor 只能输出 schema 允许字段。

测试：

- 非 PDF 拒绝
- 空 PDF 拒绝
- PDF 文本提取
- ResumeProfile schema
- JDProfile schema
- CandidateJDMatch schema

---

## 15. 阶段 10：Track 和计划生成

目标：

- 生成非代码类面试计划。

需要实现：

- `tracks/base.py`
- `tracks/project_deep_dive.py`
- `tracks/jd_competency.py`
- `tracks/system_design.py`
- `tracks/troubleshooting.py`
- `tracks/technical_tradeoff.py`
- `tracks/collaboration.py`
- `tracks/registry.py`
- `councils/planner_council.py`
- `app/planning_service.py`

规则：

- 问题必须引用 JD requirement 或 resume claim。
- 禁止生成编程题。
- 每道题必须有 rubric 和 follow_up_policy。
- PlannerCouncil 至少两个子 Agent。
- 子 Agent 只输出 finding 或中间结构，不写数据库。

测试：

- 计划覆盖 JD 必须项
- 问题引用 claim 或 requirement
- 不出现代码题
- JSON schema 校验
- token budget 裁剪

---

## 16. 阶段 11：创建面试链路

目标：

- 管理员上传 PDF + JD + 模型配置后生成可用候选人链接。

入口：

```http
POST /api/admin/interviews
```

流程：

```text
创建 session
创建 attempt
创建 task
验证模型配置
校验 PDF
提取 PDF 文本
结构化简历
匹配或创建候选人画像
结构化 JD
JD/简历匹配
生成面试计划
生成 candidate token
返回 candidate_link
```

规则：

- 所有步骤都通过 TaskService 记录。
- candidate token 只返回一次明文。
- 数据库只保存 token hash。
- 创建失败必须写 TaskFailureRecord。

测试：

- 成功创建
- 模型失败
- PDF 失败
- plan 失败
- token hash
- task step 顺序

---

## 17. 阶段 12：候选人面试链路

目标：

- 候选人可以开始、回答、追问、暂停、继续、重开、提前结束。

候选人 API：

- `GET /api/interviews/{interview_id}/resume?token=...`
- `POST /api/interviews/{interview_id}/start`
- `GET /api/interviews/{interview_id}/current-question`
- `POST /api/interviews/{interview_id}/answers`
- `PUT /api/interviews/{interview_id}/draft`
- `POST /api/interviews/{interview_id}/pause`
- `POST /api/interviews/{interview_id}/continue`
- `POST /api/interviews/{interview_id}/stop`
- `POST /api/interviews/{interview_id}/restart`

规则：

- 回答提交必须幂等。
- 当前题推进以 active attempt 为准。
- 重开必须 Redis lock + PostgreSQL transaction。
- 暂停期间不能提交正式回答。
- 草稿自动保存但不进入评分。
- 追问每题最多按 policy 控制。

测试：

- 开始面试
- 提交回答
- 触发追问
- 草稿保存
- 暂停继续
- 重开 attempt
- 提前结束
- 重复提交去重

---

## 18. 阶段 13：证据和评估报告

目标：

- 从回答中抽取证据，生成六维评分报告。

需要实现：

- `councils/interviewer_council.py`
- `councils/evaluator_council.py`
- `agents/interviewer.py`
- `agents/evaluator.py`
- `app/evaluation_service.py`
- `app/report_service.py`
- `report/html_renderer.py`

规则：

- 每个分数必须引用 evidence_id。
- 风险降级必须可解释。
- 报告必须结构化保存。
- `ended_early=true` 时报告要标注。
- EvaluatorCouncil 至少两个子 Agent。

测试：

- evidence 抽取
- 维度评分
- 推荐结论映射
- 风险降级
- 报告 JSON schema
- HTML 渲染

---

## 19. 阶段 14：候选人长期画像

目标：

- 面试完成后更新候选人画像和长期记忆。

需要实现：

- `candidate/identity.py`
- `candidate/summary.py`
- `candidate/profile_service.py`
- `candidate/memory_service.py`
- `app/candidate_profile_service.py`
- `app/profile_memory_service.py`

规则：

- 画像更新必须引用 report、attempt 或 evidence。
- 管理员修改必须写 revision。
- 系统生成 memory 标记 `system_generated`。
- 后续面试只读取摘要和相关 memory item。

测试：

- identity hash
- find or create
- memory add/edit/archive
- revision
- profile update suggestion

---

## 20. 阶段 15：前端

前端技术栈：

- Vue 3 + Vite + TypeScript
- Vue Router 管理管理端和候选人端路由
- Pinia 管理登录态、workspace、面试状态、候选人作答状态
- axios 或统一 fetch client 调用后端 API
- ECharts 或 vue-echarts 渲染评分和报告图表
- Element Plus 或 Naive UI 作为管理端组件库，整个项目只能选一个

建议目录：

```text
frontend/
  src/
    main.ts
    App.vue
    router/
      index.ts
    stores/
      auth.ts
      workspace.ts
      interviews.ts
      candidateInterview.ts
    api/
      client.ts
      admin.ts
      candidate.ts
      workspace.ts
    layouts/
      AdminLayout.vue
      CandidateLayout.vue
    pages/
      admin/
        CreateInterview.vue
        InterviewList.vue
        InterviewDetail.vue
        ReportView.vue
        ReplayView.vue
        CandidateProfile.vue
      candidate/
        Welcome.vue
        ResumeChoice.vue
        InterviewRoom.vue
        Paused.vue
        Completed.vue
    components/
      charts/
      forms/
      task/
      report/
```

管理端页面：

- 创建面试
- 面试列表
- 面试详情
- Task 失败和重试
- 报告查看
- 面试回放
- 候选人画像
- 长期记忆编辑

候选人端页面：

- 欢迎页
- 恢复选择页
- 问答页
- 暂停页
- 完成页

规则：

- 不出现代码编辑器。
- 不出现沙箱、运行代码、测试用例等入口。
- 创建面试必须支持模型配置验证。
- 候选人端必须自动保存草稿。
- 失败信息对候选人隐藏技术细节。

测试：

- 前端 build
- 关键页面 smoke test
- 创建面试表单校验
- 候选人问答流程

---

## 21. 阶段 16：可观测性

目标：

- 所有关键动作可追踪、可审计、可排查。

需要实现：

- `observability/tracing.py`
- `observability/metrics.py`
- `EventRepository`

必须记录：

- task step started/completed/failed
- LLM call latency
- schema invalid
- PDF parse result
- interview started
- answer submitted
- follow up generated
- evidence collected
- evaluation completed
- report generated
- profile memory updated

安全规则：

- 不记录明文 API Key。
- 不记录完整 PDF 原文。
- 不记录完整 prompt 到普通日志。
- raw error 只能通过受控 ref 访问。

测试：

- AgentEvent 写入
- key 不泄露
- trace id 贯穿 task

---

## 22. 最终集成测试

必须至少有这些集成测试：

1. 创建面试成功链路
2. 创建面试模型鉴权失败
3. PDF 无文本失败
4. 计划生成 schema 失败并重试
5. 候选人完整作答
6. 候选人关闭后恢复
7. 候选人重开 attempt
8. 候选人提前结束
9. 生成报告
10. 更新候选人画像
11. 非关键画像更新失败但报告可用
12. 跨 workspace 访问被拒绝
13. API Key 不出现在日志和事件中
14. KnowledgeProvider 空返回不影响主流程

---

## 23. Coding Agent 工作规则

每次开发任务必须遵守：

1. 先读相关设计章节。
2. 只改本任务相关文件。
3. 先写或更新测试，再实现。
4. 不要引入新框架，除非本文档已列出。
5. 不要创建替代流程。
6. 不要用 TODO 代替关键逻辑。
7. 不要隐藏失败，必须返回结构化错误。
8. 每次完成后运行相关测试。

如果实现时遇到不确定：

- 优先保持领域模型不变。
- 优先保持状态机不变。
- 优先保持 `InterviewService` 单入口。
- 优先保持 PostgreSQL + Redis 架构。
- 不要为了省事绕开 TaskService。

---

## 24. 推荐开发提示词模板

给 vibe coding 工具下任务时，可以使用这个模板：

```text
请阅读 EVAL_AGENT_TECHNICAL_DESIGN.md 和 EVAL_AGENT_DEVELOPMENT_GUIDE.md。

当前任务：实现【阶段 X：具体模块名】。

要求：
1. 严格遵守开发文档中的禁止事项。
2. 不要使用 SQLite，不要使用内存替代 PostgreSQL/Redis。
3. 不要实现代码执行、沙箱、代码编辑器、RAG 主线。
4. 只修改与本阶段相关的文件。
5. 先补测试，再实现。
6. 完成后运行对应测试，并说明通过情况。

本阶段验收标准：
- ...
```

---

## 25. 最小可交付顺序

如果需要分批交付，按这个顺序验收：

1. PostgreSQL + Redis + 配置启动成功
2. migration + repository 通过测试
3. TaskService 状态机通过测试
4. create interview API 生成 READY session
5. candidate answer API 完成问答和追问
6. evaluation report 生成结构化报告
7. admin UI 可以创建面试和看报告
8. candidate UI 可以完整作答
9. workspace 隔离和安全检查通过
10. 全链路集成测试通过

注意：这是交付验收顺序，不是降低系统设计。每一步都必须基于最终架构实现。
