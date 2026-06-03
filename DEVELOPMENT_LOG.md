# EvalAgent 开发记录

> 每个阶段完成后记录：创建了哪些文件、定义了哪些类/函数/枚举、各自的作用。

---

## 阶段 1：基础设施配置

**完成时间**：2026-06-02

### 创建文件

| 文件 | 说明 |
|---|---|
| `.env.example` | 环境变量模板，开发者复制为 `.env` 后填入实际值 |
| `eval_agent/config.py` | 统一配置模块，基于 pydantic-settings |
| `tests/test_config.py` | 配置模块测试（28 项） |
| `tests/conftest.py` | pytest 全局配置（asyncio auto 模式 + 自定义 markers） |

### `.env.example` — 环境变量模板

定义了部署必需的所有环境变量及说明：

| 变量 | 默认值 | 用途 |
|---|---|---|
| `APP_ENV` | `development` | 运行环境：development / staging / production |
| `DEPLOYMENT_MODE` | `self_hosted` | 部署形态：self_hosted / hosted_service |
| `HOST` | `127.0.0.1` | 服务监听地址 |
| `PORT` | `8900` | 服务监听端口 |
| `PUBLIC_BASE_URL` | `http://127.0.0.1:8900` | 候选人链接域名前缀 |
| `DATABASE_URL` | `postgresql://eval_agent:eval_agent@127.0.0.1:5432/eval_agent` | PostgreSQL 连接串 |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` | Redis 连接串 |
| `UPLOAD_DIR` | `workspace/uploads` | PDF 上传目录 |
| `MAX_PDF_SIZE_MB` | `10` | PDF 大小上限（MB） |
| `EVAL_AGENT_KEY_ENCRYPTION_SECRET` | `change-me-in-production` | API Key 加密密钥 |
| `OTEL_ENABLED` | `true` | 是否启用 OpenTelemetry |
| `OTEL_EXPORTER` | `console` | OTel 导出方式 |
| `RETENTION_DAYS` | `180` | 数据保留天数 |

### `eval_agent/config.py` — 统一配置模块

**类：`EvalAgentConfig(BaseSettings)`**

pydantic-settings 配置类，所有配置项通过字段 + 环境变量注入。字段分 12 个区块：

| 区块 | 字段 | 类型 | 作用 |
|---|---|---|---|
| 运行环境 | `app_env` | `Literal["development","staging","production"]` | 控制日志和热重载 |
| 运行环境 | `deployment_mode` | `Literal["self_hosted","hosted_service"]` | 决定 workspace 和数据隔离策略 |
| 服务绑定 | `host` | `str` | 绑定地址 |
| 服务绑定 | `port` | `int` | 绑定端口 |
| 服务绑定 | `public_base_url` | `str` | 候选人链接域名 |
| Workspace | `default_workspace_id` | `str` | 自部署默认 workspace |
| 数据库 | `storage_backend` | `Literal["postgresql"]` | 固定 postgresql，禁止 SQLite |
| 数据库 | `database_url` | `str` | PG 连接串 |
| 数据库 | `redis_url` | `str` | Redis 连接串 |
| 文件上传 | `upload_dir` | `str` | PDF 上传目录 |
| 文件上传 | `max_pdf_size_mb` | `int` | 文件大小上限 |
| 模型配置 | `llm_provider_type` | `Literal["openai_compatible"]` | 协议类型 |
| 模型配置 | `allow_user_model_config` | `bool` | 允许用户自带 key |
| 模型配置 | `allow_platform_model_config` | `bool` | 允许平台提供 key |
| 模型配置 | `default_platform_model_config_id` | `str \| None` | 平台默认配置 ID |
| 模型配置 | `model_validation_timeout_seconds` | `int` | 验证超时 |
| 模型配置 | `api_key_encryption_key_env` | `str` | 加密密钥环境变量名 |
| 知识库 | `knowledge_provider` | `Literal["noop"]` | 默认 noop，永远返回空 |
| 面试控制 | `default_duration_minutes` | `int` | 默认面试时长 |
| 面试控制 | `default_task_max_retries` | `int` | task 最大重试次数 |
| 面试控制 | `retryable_task_error_codes` | `list[str]` | 可重试错误码列表 |
| 面试控制 | `max_follow_ups_per_question` | `int` | 每道题最多追问轮数 |
| 暂停策略 | `allow_pause` | `bool` | 是否允许暂停 |
| 暂停策略 | `max_pause_count` | `int` | 最多暂停次数 |
| 暂停策略 | `max_pause_minutes` | `int` | 单次最长暂停分钟数 |
| 重开策略 | `allow_restart` | `bool` | 是否允许重开 |
| 重开策略 | `max_attempts` | `int` | 最多 attempt 次数 |
| 重开策略 | `restart_reuses_plan` | `bool` | 重开是否复用计划 |
| 断线处理 | `browser_close_pauses_timer` | `bool` | 关浏览器是否暂停计时 |
| 断线处理 | `disconnected_grace_seconds` | `int` | 断线宽限秒数 |
| 候选人画像 | `candidate_profile_enabled` | `bool` | 是否启用长期画像 |
| 候选人画像 | `profile_memory_auto_apply` | `bool` | 自动写入 memory |
| 候选人画像 | `profile_summary_max_items` | `int` | 摘要最大 memory 数量 |
| 可观测性 | `otel_enabled` | `bool` | 是否启用 OTel |
| 可观测性 | `otel_exporter` | `Literal["console","otlp"]` | 导出方式 |
| 数据保留 | `retention_days` | `int` | 数据保留天数 |

**属性：**

| 属性 | 返回类型 | 作用 |
|---|---|---|
| `effective_database_url` | `str` | 将 `postgresql://` 转为 `postgresql+asyncpg://` |
| `is_self_hosted` | `bool` | 是否为自部署模式 |
| `is_hosted_service` | `bool` | 是否为托管服务模式 |
| `upload_path` | `Path` | 上传目录 Path 对象 |

**方法：**

| 方法 | 作用 |
|---|---|
| `validate_deployment_mode()` | 校验自部署模式下 default_workspace_id 不为空 |

**函数：**

| 函数 | 作用 |
|---|---|
| `load_config(env_file, **overrides)` | 加载配置：.env → 环境变量 → overrides 三级优先级 |
| `init_config(env_file, **overrides)` | 初始化全局配置实例，应用启动时调用一次 |
| `get_config()` | 获取全局配置实例，未初始化时抛 RuntimeError |

---

## 阶段 2：领域模型和枚举

**完成时间**：2026-06-02

### 创建文件

| 文件 | 说明 |
|---|---|
| `eval_agent/domain/enums.py` | 33 个 StrEnum 枚举 + 状态集合 + 辅助判断函数 |
| `eval_agent/domain/models.py` | 45 个 Pydantic BaseModel 领域对象 |
| `eval_agent/domain/errors.py` | TaskError 归一化结构 + 12 个错误工厂函数 |
| `eval_agent/domain/events.py` | BaseEvent 基类 + 38 个事件工厂函数 |
| `tests/test_domain.py` | 领域层测试（55 项） |

### `eval_agent/domain/enums.py` — 33 个枚举

**三层状态枚举（核心状态机）：**

| 枚举 | 成员数 | 作用 |
|---|---|---|
| `SessionStatus` | 19 | InterviewSession 粗粒度生命周期：CREATED → RESUME_PARSED → JD_PARSED → PLANNED → READY → IN_PROGRESS → FOLLOW_UP → PAUSED → EVALUATING → COMPLETED → ARCHIVED + 6 个 FAILED_* + CANCELLED + EXPIRED |
| `AttemptStatus` | 11 | InterviewAttempt 作答生命周期：PREPARING → READY → IN_PROGRESS → FOLLOW_UP → PAUSED → EVALUATING → COMPLETED / ABANDONED / EXPIRED / CANCELLED / FAILED |
| `TaskStatus` | 13 | InterviewTask 执行状态：TASK_CREATED → PREPARING → WAITING_CANDIDATE → RUNNING → PAUSED → EVALUATING → RETRYING → COMPLETED / PARTIAL_FAILED / FAILED / ABANDONED / EXPIRED / CANCELLED |
| `TaskStepStatus` | 6 | 单步骤状态：PENDING → RUNNING → SUCCEEDED / FAILED / SKIPPED / RETRYING |

**部署与资源：**

| 枚举 | 成员 | 作用 |
|---|---|---|
| `DeploymentMode` | self_hosted, hosted_service | 部署形态 |
| `WorkspacePlan` | personal, team, enterprise | 套餐级别 |

**模型配置：**

| 枚举 | 成员 | 作用 |
|---|---|---|
| `ModelConfigSource` | user_provided, platform_provided | 配置来源 |
| `ModelConfigStatus` | PENDING_VALIDATION, VALID, INVALID, DISABLED | 验证状态 |
| `ProviderType` | openai_compatible | 协议类型（当前只有一种） |

**评估与证据：**

| 枚举 | 成员 | 作用 |
|---|---|---|
| `Recommendation` | strong_recommend, recommend, hold, not_recommend | 推荐结论 |
| `EvidencePolarity` | positive, negative, neutral, risk | 证据倾向 |

**候选人画像：**

| 枚举 | 成员 | 作用 |
|---|---|---|
| `MemoryType` | 7 个 | 长期记忆类型：strength / weakness / risk / project_experience / skill_signal / interview_note / admin_note |
| `MemorySource` | 3 个 | 记忆来源：system_generated / admin_edited / admin_created |
| `MemoryStatus` | active, archived, disputed | 记忆状态 |
| `ClaimType` | 4 个 | 简历声明类型：technical_skill / project_role / achievement / experience |

**面试业务：**

| 枚举 | 成员 | 作用 |
|---|---|---|
| `QuestionType` | 7 个 | 问题类型 |
| `FollowUpTrigger` | 6 个 | 追问触发原因 |
| `FindingType` | 9 个 | AgentFinding 类型 |
| `KnowledgePurpose` | 7 个 | KnowledgeProvider 查询目的 |
| `ErrorCategory` | 12 个 | 错误分类 |
| `ErrorCode` | 17 个 | 标准化错误码 |
| `RecoverAction` | 5 个 | 恢复动作 |
| `TextExtractStatus` | 4 个 | PDF 提取状态 |
| `SuggestionStatus` | 4 个 | 画像更新建议状态 |
| `StepType` | 11 个 | TaskStep 步骤类型 |
| `CouncilName` | 3 个 | AgentCouncil 名称 |
| `AgentName` | 21 个 | 子 Agent 名称 |
| `EventType` | 35 个 | 系统事件类型 |

**辅助——状态集合常量：**

| 常量 | 作用 |
|---|---|
| `ACTIVE_ATTEMPT_STATUSES` | 6 个非终止 attempt 状态 |
| `TERMINAL_ATTEMPT_STATUSES` | 5 个终止 attempt 状态 |
| `TERMINAL_TASK_STATUSES` | 5 个终止 task 状态 |

**辅助——函数：**

| 函数 | 作用 |
|---|---|
| `is_key_step(step_type)` | 判断是否为关键步骤（仅 profile_memory_update 是非关键） |

### `eval_agent/domain/models.py` — 45 个领域模型

**ID 生成工具：**

| 函数 | 作用 |
|---|---|
| `new_id(prefix)` | 生成 `{prefix}_{8位hex}` 格式的唯一 ID |

**Workspace 域：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `Workspace` | workspace_id, name, owner_user_id, deployment_mode, plan, public_base_url, allow_user_model_config, allow_platform_model_config | 资源归属边界 |

**LLM 模型配置：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `LLMModelConfig` | model_config_id, workspace_id, provider_type, config_source, base_url, model, encrypted_api_key, status | 模型配置（密钥加密保存） |
| `ModelValidationResult` | valid, provider_type, model, latency_ms, error_message | 模型验证结果 |

**简历域：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `EducationItem` | school, degree, major, start/end_date | 教育经历 |
| `WorkExperienceItem` | company, title, start/end_date, responsibilities, highlights | 工作经历 |
| `ProjectItem` | name, role, description, technologies, highlights | 项目经历 |
| `SkillClaim` | name, level, years, evidence | 技能声明 |
| `TimelineItem` | date, event, category | 简历时间线节点 |
| `ResumeClaim` | claim_id, source_section, text, claim_type, ability_points, confidence | 可在面试验证的简历声明 |
| `ResumeRiskFlag` | flag_id, flag_type, description, severity | 简历风险标记 |
| `ResumeProfile` | 汇总上述所有项 + candidate_name + email + phone + summary 属性 | 结构化简历画像 |
| `ResumeDocument` | document_id, original_filename, storage_uri, sha256, extracted_text, text_extract_status | PDF 文档元数据 |
| `PdfTextExtractionResult` | status, text, page_count, warnings | PDF 文本提取结果 |

**JD 域：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `JDRequirement` | requirement_id, name, category, importance, raw_text, ability_points | JD 单项技能要求 |
| `JDProfile` | jd_profile_id, position_title, seniority, required/preferred_skills, evaluation_focus + key_requirements 属性 | 结构化 JD 画像 |

**匹配域：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `MatchedRequirement` | jd_requirement, resume_evidence, confidence, recommended_track | 匹配上的要求 |
| `MissingRequirement` | jd_requirement, reason, recommended_track | 缺失的要求 |
| `UncertainRequirement` | jd_requirement, reason, recommended_track | 不确定的要求 |
| `OverClaimedArea` | area, claim_ids, concern | 过度声称的领域 |
| `CandidateJDMatch` | 汇总上述四类 + recommended_tracks | JD/简历匹配分析 |

**面试计划域：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `QuestionRubric` | dimension_weights, strong/acceptable/weak/risk_signals | 题目评分标准 |
| `FollowUpPolicy` | max_follow_ups, triggers, stop_conditions | 追问策略 |
| `InterviewQuestion` | question_id, track_id, title, prompt, question_type, rubric, follow_up_policy + candidate_view() | 面试问题（候选人视图隐藏内部字段） |
| `CoverageItem` | target_id, target_type, question_ids, coverage_level | JD/简历覆盖项 |
| `AssessmentTrackPlan` | track_id, track_name, allocated_minutes, question_count | Track 时间分配 |
| `InterviewPlan` | plan_id, duration_minutes, tracks, questions, coverage + question_count/total_planned_minutes 属性 | 面试计划 |

**面试会话域（三层状态模型）：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `InterviewSession` | interview_id, workspace_id, status: SessionStatus, position_title, candidate_token_hash（不存明文）, plan_id, report_id | 面试根对象 |
| `InterviewAttempt` | attempt_id, interview_id, attempt_no, status: AttemptStatus, is_active, ended_early, total_paused_seconds + is_terminal 属性 | 候选人作答尝试 |
| `InterviewTask` | task_id, attempt_id, status: TaskStatus, progress, retry_count, max_retries + can_retry 属性 | 执行任务 |
| `InterviewTaskStep` | step_id, task_id, step_type: StepType, status: TaskStepStatus, error_code/category, output_ref | 单步骤执行记录 |
| `TaskFailureRecord` | failure_id, task_id, step_id, error_code: ErrorCode, error_category: ErrorCategory, retryable, recover_action, retry_of_failure_id, resolved_at | 失败记录 |
| `InterviewControlPolicy` | allow_pause, max_pause_count, allow_restart, max_attempts, restart_reuses_plan 等 | 面试控制策略 |
| `AnswerDraft` | draft_id, question_id, content | 回答草稿（不进入评分） |

**问答与证据域：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `AnswerTurn` | turn_id, question_id, parent_turn_id, speaker, content | 问答记录（追问链） |
| `Evidence` | evidence_id, dimension, polarity: EvidencePolarity, summary, quote, source_turn_id, confidence | 证据条目 |

**评估报告域：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `DimensionScore` | dimension, score(0-10), weight, evidence_ids, reasoning | 维度评分 |
| `TrackScore` | track_id, score(0-10), evidence_ids, summary | Track 评分 |
| `EvaluationRiskFlag` | risk_type, severity, impact_on_recommendation | 报告风险标记 |
| `EvaluationReport` | overall_score, recommendation: Recommendation, dimension_scores, track_scores, strengths/weaknesses, risk_flags, ended_early + compute_overall_score() + map_recommendation() | 评估报告 |

**候选人画像域：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `CandidateProfile` | candidate_profile_id, identity_hash, current_summary, ability_snapshot, tags, risk_flags, interview_count | 长期画像 |
| `CandidateMemoryItem` | memory_id, memory_type, content, source, source_ref, confidence, status | 长期记忆条目 |
| `CandidateProfileRevision` | revision_id, target_type, before/after_json, edited_by, edit_reason | 画像修订记录 |
| `ProfileUpdateSuggestion` | suggestion_id, suggested_memory_items, suggested_ability_delta, rationale, status | 画像更新建议 |

**AgentCouncil 域：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `AgentFinding` | finding_id, source_agent, finding_type, summary, refs, confidence, payload | 子 Agent 结构化发现 |
| `ContextPacket` | packet_id, target_agent, task_type, payload, allowed_refs, token_budget | 发给 Agent 的最小上下文包 |
| `CouncilResult` | council_name, status, finding_ids, evidence_ids, output, warnings | Council 对外统一输出 |
| `InterviewCaseFile` | workspace_id, interview_id, attempt_id, resume/jd/match/plan IDs, finding_ids, evidence_ids | 多 Agent 共享黑板 |

**Knowledge 域：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `KnowledgeRequest` | purpose, jd/resume/match/question/answer, ability_points, limit | 知识查询请求 |
| `KnowledgeItem` | item_id, title, content, item_type, score | 单条知识条目 |
| `KnowledgeContext` | available, source, items | 知识返回上下文（默认 available=false） |

**事件域：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `AgentEvent` | event_id, event_type, actor, payload_json（不含敏感信息） | 审计事件记录 |

**API Schema：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `ReentryInfo` | interview_id, session/attempt/task_status, reentry_mode, can_continue, can_restart, restart_policy | 候选人恢复入口响应（三层状态聚合） |

**上下文裁剪——摘要对象：**

| 模型 | 关键字段 | 作用 |
|---|---|---|
| `ResumeProfileSummary` | top_skills, key_projects, risk_flags | 简历摘要（供 Planner） |
| `InterviewPlanSummary` | track_names, question_count, covered_jd_requirements | 计划摘要（供 Evaluator） |
| `AnswerSnippet` | turn_id, content_preview, key_points, is_follow_up | 回答片段（供 Evaluator） |
| `EvidenceIndex` | total_count, by_dimension, by_polarity, top_evidence_ids | 证据索引（供 Evaluator） |

### `eval_agent/domain/errors.py` — 错误归一化

**类：`TaskError`（@dataclass）**

| 字段 | 类型 | 作用 |
|---|---|---|
| `error_code` | `ErrorCode` | 统一错误码 |
| `error_category` | `ErrorCategory` | 错误分类 |
| `user_message` | `str` | 面向用户信息（不含密钥/堆栈） |
| `technical_message` | `str \| None` | 管理员排查摘要 |
| `retryable` | `bool` | 是否可重试 |
| `recover_action` | `RecoverAction \| None` | 推荐恢复动作 |
| `safe_detail_json` | `dict \| None` | 安全详情 |
| `raw_error_ref` | `str \| None` | 受控错误引用 |

**12 个错误工厂函数：**

| 函数 | 对应错误码 | 可重试 |
|---|---|---|
| `model_auth_failed()` | MODEL_AUTH_FAILED | 否 |
| `model_rate_limited()` | MODEL_RATE_LIMITED | 是 |
| `model_timeout()` | MODEL_TIMEOUT | 是 |
| `model_schema_invalid()` | MODEL_SCHEMA_INVALID | 是 |
| `pdf_parse_empty_text()` | PDF_PARSE_EMPTY_TEXT | 否 |
| `extraction_failed()` | RESUME_EXTRACT_FAILED / JD_EXTRACT_FAILED | 是 |
| `planning_failed()` | PLAN_GENERATION_FAILED | 是 |
| `interview_runtime_failed()` | ANSWER_ANALYSIS/FOLLOWUP/EVIDENCE 系列 | 是 |
| `evaluation_failed()` | EVALUATION_FAILED | 是 |
| `report_failed()` | REPORT_RENDER_FAILED | 是 |
| `profile_update_failed()` | PROFILE_UPDATE_FAILED | 是 |
| `storage_write_failed()` | STORAGE_WRITE_FAILED | 是 |
| `permission_denied()` | 复用 MODEL_AUTH_FAILED | 否 |

### `eval_agent/domain/events.py` — 事件定义

**基类：`BaseEvent`（@dataclass）**

| 字段 | 类型 | 作用 |
|---|---|---|
| `event_id` | `str` | 事件唯一 ID |
| `workspace_id` | `str` | 归属 workspace |
| `interview_id` | `str` | 关联面试 ID |
| `attempt_id` | `str \| None` | 关联 attempt ID |
| `event_type` | `EventType` | 事件类型枚举 |
| `actor` | `str` | 触发者 |
| `payload` | `dict` | 事件负载（不含敏感信息） |
| `created_at` | `datetime` | 时间戳 |

**38 个事件工厂函数，按阶段分组：**

| 阶段 | 事件数 | 事件列表 |
|---|---|---|
| 模型配置 | 2 | `model_config_validated`, `model_config_created` |
| Task | 11 | `task_created`, `task_step_started`, `task_step_completed`, `task_step_failed`, `task_failed`, `task_partial_failed`, `task_retry_started`, `task_retry_succeeded`, `task_retry_failed`, `task_failure_resolved` |
| 简历/JD | 5 | `resume_uploaded`, `pdf_text_extracted`, `resume_profile_extracted`, `jd_profile_extracted`, `candidate_jd_matched` |
| 面试计划 | 3 | `planner_council_started`, `planner_council_completed`, `interview_planned` |
| 面试回答 | 5 | `attempt_created`, `interview_started`, `question_presented`, `answer_submitted`, `draft_saved` |
| 暂停/重开 | 5 | `interview_paused`, `interview_continued`, `interview_stopped_early`, `interview_restarted`, `attempt_abandoned` |
| InterviewerCouncil | 4 | `interviewer_council_started`, `interviewer_council_completed`, `follow_up_generated`, `evidence_collected` |
| EvaluatorCouncil | 4 | `evaluator_council_started`, `evaluator_council_completed`, `evaluation_started`, `evaluation_completed` |
| 画像 | 4 | `profile_update_suggested`, `profile_memory_added`, `profile_memory_updated`, `profile_memory_archived` |
| 报告 | 1 | `report_generated` |

---

## 测试覆盖

**总测试数**：83 项

| 文件 | 数量 | 覆盖内容 |
|---|---|---|
| `tests/test_config.py` | 28 | 默认值、env 覆盖、.env 载入、部署模式校验、asyncpg URL 转换、全局实例、禁止项检查 |
| `tests/test_domain.py` | 55 | ID 生成、枚举合法性、状态不能混用、模型序列化/默认值、关键模型字段校验、workspace 隔离、状态机辅助函数 |
| `tests/test_migration.py` | 9 | 表存在性、唯一约束、active attempt 部分索引、workspace 索引、PostgreSQL 后端 |

---

## 阶段 3：PostgreSQL Schema 和 Alembic Migration

**完成时间**：2026-06-02

### 创建文件

| 文件 | 说明 |
|---|---|
| `alembic.ini` | Alembic 配置文件，指定迁移脚本路径和日志 |
| `eval_agent/persistence/migrations/env.py` | 迁移环境：异步 PG 连接，从应用配置读取 DATABASE_URL |
| `eval_agent/persistence/migrations/script.py.mako` | 迁移脚本模板 |
| `eval_agent/persistence/migrations/versions/001_initial_schema.py` | 初始 Schema migration：23 张表 + 索引 + 约束 |
| `eval_agent/persistence/postgres.py` | 异步数据库连接管理：engine、session factory、FastAPI DI |
| `eval_agent/domain/__init__.py` | 包初始化 |
| `eval_agent/persistence/__init__.py` | 包初始化 |
| `tests/test_migration.py` | 迁移测试（9 项） |
| `.env` | 本地开发环境变量文件 |

### `eval_agent/persistence/postgres.py` — 异步数据库连接管理

**函数：**

| 函数 | 作用 |
|---|---|
| `create_engine(database_url)` | 创建 SQLAlchemy AsyncEngine，使用 asyncpg 驱动，配置连接池（pool_size=10, max_overflow=20, pool_recycle=3600, pool_pre_ping=True） |
| `create_session_factory(engine)` | 创建 async_sessionmaker，expire_on_commit=False |
| `init_db(database_url)` | 应用启动时调用一次，初始化全局 engine 和 session factory |
| `close_db()` | 应用关闭时调用，dispose engine 释放连接池 |
| `get_session()` | FastAPI Depends 注入：每次请求 yield AsyncSession，异常时回滚，finally 中关闭 |

### `001_initial_schema.py` — 初始数据库 Schema

**23 张业务表 + 1 张 Alembic 版本表：**

| 表 | 行 | 关键列 | 索引/约束 |
|---|---|---|---|
| `workspaces` | ~16 | workspace_id, name, owner_user_id, deployment_mode, plan, public_base_url, allow_user_model_config, allow_platform_model_config | — |
| `llm_model_configs` | ~16 | model_config_id, workspace_id, provider_type, config_source, base_url, model, encrypted_api_key, status | `(workspace_id, status)` |
| `interview_sessions` | ~21 | interview_id, workspace_id, status, position_title, candidate_token_hash（不存明文）, plan_id, report_id | `(workspace_id, created_at)`, `(workspace_id, status)`, `(candidate_token_hash)` |
| `candidate_profiles` | ~19 | candidate_profile_id, workspace_id, identity_hash, current_summary, ability_snapshot_json, tags_json, risk_flags_json, interview_count | `(workspace_id, identity_hash)`, `(workspace_id, primary_email)`, `(workspace_id, primary_phone)` |
| `candidate_memory_items` | ~13 | memory_id, workspace_id, candidate_profile_id, memory_type, content, source, source_ref, confidence, status | `(candidate_profile_id, status)` |
| `candidate_profile_revisions` | ~11 | revision_id, workspace_id, candidate_profile_id, target_type, target_id, before_json, after_json, edited_by | `(candidate_profile_id, created_at)` |
| `profile_update_suggestions` | ~9 | suggestion_id, workspace_id, candidate_profile_id, interview_id, attempt_id, report_id, suggestion_json, status | — |
| `interview_attempts` | ~21 | attempt_id, workspace_id, interview_id, attempt_no, status, is_active, ended_early, total_paused_seconds, pause_count | `(workspace_id, interview_id)`, `(interview_id, attempt_no)`, `(interview_id, status)`, `(interview_id, is_active)` |
| `interview_tasks` | ~18 | task_id, workspace_id, interview_id, attempt_id, status, current_step, progress, error_code, retry_count, max_retries | `(workspace_id, status, updated_at)`, `(attempt_id)`, `(status, updated_at)`, `(failed_step_id)` |
| `interview_task_steps` | ~14 | step_id, workspace_id, task_id, step_type, status, error_code, error_category, output_ref | `(task_id, step_type)`, `(task_id, status)`, `(error_code)` |
| `task_failure_records` | ~19 | failure_id, workspace_id, task_id, step_id, error_code, error_category, user_message, technical_message, retryable, recover_action, retry_of_failure_id, resolved_at, resolution | `(workspace_id, created_at)`, `(task_id, created_at)`, `(interview_id, attempt_id)`, `(error_code, created_at)`, `(resolved_at)` |
| `answer_drafts` | ~7 | draft_id, workspace_id, interview_id, attempt_id, question_id, content | `UNIQUE (attempt_id, question_id)` |
| `resume_documents` | ~11 | document_id, workspace_id, interview_id, original_filename, storage_uri, sha256, extracted_text, text_extract_status | `UNIQUE (sha256)` |
| `resume_profiles` | ~8 | profile_id, workspace_id, interview_id, candidate_profile_id, profile_json | — |
| `jd_profiles` | ~6 | jd_profile_id, workspace_id, interview_id, raw_jd_text, profile_json | — |
| `candidate_jd_matches` | ~5 | match_id, workspace_id, interview_id, match_json | — |
| `interview_plans` | ~5 | plan_id, workspace_id, interview_id, plan_json | — |
| `interview_questions` | ~7 | question_id, workspace_id, interview_id, track_id, order_index, question_json | — |
| `answer_turns` | ~10 | turn_id, workspace_id, interview_id, attempt_id, question_id, parent_turn_id, speaker, content | `(attempt_id, created_at)`, `(question_id, created_at)` |
| `evidence` | ~11 | evidence_id, workspace_id, interview_id, attempt_id, question_id, dimension, polarity, summary, quote, source_turn_id, confidence | `(attempt_id, dimension)` |
| `evaluation_reports` | ~11 | report_id, workspace_id, interview_id, attempt_id, candidate_profile_id, overall_score, recommendation, ended_early, report_json | — |
| `agent_events` | ~9 | event_id, workspace_id, interview_id, attempt_id, event_type, actor, payload_json | `(interview_id)`, `(attempt_id)`, `(event_type)` |
| `knowledge_queries` | ~8 | query_id, workspace_id, interview_id, purpose, request_json, response_json, provider_name | — |

**关键约束：**
- `interview_attempts` 的部分唯一索引：`CREATE UNIQUE INDEX ... WHERE is_active = true`（每个 interview 最多一个 active attempt）
- `resume_documents.sha256` UNIQUE 约束（同文件去重）
- `answer_drafts(attempt_id, question_id)` UNIQUE 约束（每 attempt 每题一份草稿）
- 所有 timestamp 列使用 `TIMESTAMP(timezone=True)` 并 `server_default=func.now()`

### 验证结果
- `alembic upgrade head` → 成功创建 23 张表
- `alembic downgrade -1` → 成功回滚
- `alembic upgrade head` → 再次升级成功（完整性验证）
- 数据库确认：所有表存在，部分唯一索引、唯一约束、workspace 索引均已创建

---

## 阶段 4：Redis 基础模块

**完成时间**：2026-06-02

### 创建文件

| 文件 | 说明 |
|---|---|
| `eval_agent/cache/redis.py` | Redis 异步客户端连接管理 |
| `eval_agent/cache/locks.py` | Redis 分布式锁（DistributedLock） |
| `eval_agent/cache/idempotency.py` | 幂等存储（IdempotencyStore） |
| `eval_agent/cache/rate_limit.py` | 滑动窗口速率限制（RateLimiter） |
| `tests/test_cache.py` | Redis 模块测试（23 项） |

### `eval_agent/cache/redis.py` — Redis 异步客户端

**类：`RedisClientProvider`**

应用级别的 Redis 连接管理，使用 classmethod 提供全局单例访问。

| 方法 | 作用 |
|---|---|
| `init(redis_url, **kwargs)` | 初始化连接池：max_connections=20, socket_keepalive=True, connect_timeout=5s, retry_on_timeout=True, health_check_interval=30s |
| `get_client()` | 获取 Redis 异步客户端实例，未初始化时自动用默认配置初始化 |
| `close()` | 关闭连接池，释放所有连接 |

### `eval_agent/cache/locks.py` — 分布式锁

**类：`DistributedLock`**

基于 Redis SET NX EX 原子命令实现。

| 方法 | 作用 |
|---|---|
| `__init__(name, ttl_seconds)` | 初始化：生成随机 holder_id，锁 key 加 `lock:` 前缀 |
| `acquire()` | SET key holder_id NX EX ttl — 原子获取锁 |
| `extend(additional_seconds)` | 用 Lua 脚本原子延长 TTL（仅持有者可操作） |
| `release()` | 用 Lua 脚本原子释放（校验 holder_id，防止误删除他人锁） |
| `__aenter__()` / `__aexit__()` | 支持 `async with DistributedLock(...) as lock` |

**函数：`interview_lock(interview_id, purpose, ttl_seconds)`**

async context manager 便捷函数，自动构造锁名并管理生命周期。

**锁命名规范**：`lock:{resource_type}:{resource_id}:{purpose}`

- 重开 attempt：`lock:interview:iv_123:attempt`
- 创建 attempt：`lock:interview:iv_123:attempt_create`
- 任务协调：`lock:task:task_456:retry`

### `eval_agent/cache/idempotency.py` — 幂等存储

**类：`IdempotencyStore`**

| 方法 | 作用 |
|---|---|
| `check_and_set(resource_type, resource_id, key, ttl)` | SET NX EX 原子操作：首次返回 True，重复返回 False |
| `get_result(resource_type, resource_id, key)` | 获取已缓存的幂等结果 |
| `set_result(resource_type, resource_id, key, result, ttl)` | 存储首次请求的结果，重复请求可直接返回 |
| `remove(resource_type, resource_id, key)` | 删除幂等键（用于重试需要撤销幂等性的场景） |

**Key 命名规范**：`idem:{resource_type}:{resource_id}:{key_hash}`

- key_hash = SHA-256(key)[:16]，防止 key 过长且隐藏原始值

### `eval_agent/cache/rate_limit.py` — 滑动窗口限流

**类：`RateLimiter`**

使用 Redis sorted set 实现滑动窗口算法。

| 方法 | 作用 |
|---|---|
| `__init__(resource_key, max_requests, window_seconds)` | 初始化：key 加 `rate:` 前缀 |
| `check()` | Lua 脚本原子操作：清理过期记录 → 统计窗口内请求数 → 判断是否超限 → 记录时间戳 |
| `remaining()` | 查询剩余配额（先清理过期数据再统计） |
| `reset()` | 删除 key，立即重置计数器 |

**Lua 脚本流程**（`check()` 内部）：
1. `ZREMRANGEBYSCORE` 清理窗口外旧记录
2. `ZCARD` 统计窗口内请求数
3. 未超限 → `ZADD` 记录 + 返回 1
4. 已超限 → 返回 0

**Key 命名规范**：`rate:{resource_type}:{resource_id}`

- 模型验证限流：`rate:model_validate:ws_123`
- 候选人链接访问限流：`rate:candidate_link:{token_hash}`
- 回答提交限流：`rate:answer_submit:att_456`

### 安全设计

- **锁必须有 TTL**：避免死锁，默认 30s
- **锁释放校验身份**：Lua 脚本检查 holder_id，防止误删
- **幂等键自动过期**：默认 5 分钟，不永久占用 Redis 内存
- **限流器自动清理**：每次 check() 先清理过期记录，sorted set 自动过期
- **Redis 只是短期存储**：所有持久化真相在 PostgreSQL，Redis 数据丢失可恢复

---

## 阶段 5：Repository 层

**完成时间**：2026-06-02

### 创建文件

| 文件 | 说明 |
|---|---|
| `eval_agent/persistence/repositories.py` | 18 个 Repository 类，封装所有 PostgreSQL 读写 |
| `tests/test_repositories.py` | Repository 集成测试（21 项） |

### 设计原则

- **所有查询必须带 `workspace_id`**（候选人 token 入口除外）
- **token 入口先通过 `candidate_token_hash` 找 session，再进入 workspace 上下文**
- **Repository 不调用 LLM，不包含业务状态判断**
- **底层异常不直接冒泡，由服务层通过 TaskError 归一化**

### 18 个 Repository 类

| Repository | 关键方法 | 操作的表 |
|---|---|---|
| `WorkspaceRepository` | `create()`, `get()`, `get_default()` | workspaces |
| `ModelConfigRepository` | `create()`, `get()`, `list_by_workspace()`, `update_status()` | llm_model_configs |
| `InterviewRepository` | `create()`, `get()`, `get_by_token_hash()`, `list_by_workspace()`, `update_status()`, `update_plan_id()`, `update_report_id()` | interview_sessions |
| `AttemptRepository` | `create()`, `get()`, `get_active()`, `list_by_interview()`, `update_status()`, `deactivate()`, `get_next_attempt_no()` | interview_attempts |
| `TaskRepository` | `create()`, `get()`, `get_by_attempt()`, `update_status()`, `mark_failed()`, `clear_failure()`, `increment_retry()`, `append_step()`, `update_step()`, `list_steps()` | interview_tasks, interview_task_steps |
| `TaskFailureRepository` | `append()`, `get()`, `list_by_task()`, `list_by_attempt()`, `mark_resolved()` | task_failure_records |
| `ResumeRepository` | `save_document()`, `get_document()`, `save_profile()`, `get_profile()` | resume_documents, resume_profiles |
| `JDRepository` | `save()`, `get()` | jd_profiles |
| `CandidateProfileRepository` | `create()`, `get()`, `find_by_identity_hash()`, `update()` | candidate_profiles |
| `CandidateMemoryRepository` | `add()`, `update()`, `list_active()`, `archive()` | candidate_memory_items |
| `PlanRepository` | `save()`, `get_by_interview()` | interview_plans |
| `QuestionRepository` | `save()`, `save_batch()`, `list_by_interview()` | interview_questions |
| `AnswerRepository` | `append_turn()`, `list_turns()` | answer_turns |
| `DraftRepository` | `save()` (UPSERT), `get()` | answer_drafts |
| `EvidenceRepository` | `save()`, `save_batch()`, `list_by_attempt()` | evidence |
| `MatchRepository` | `save()`, `get_by_interview()` | candidate_jd_matches |
| `ReportRepository` | `save()`, `get_by_interview()` | evaluation_reports |
| `EventRepository` | `append()`, `list_by_interview()` | agent_events |
| `KnowledgeQueryRepository` | `record()` | knowledge_queries |
| `ProfileSuggestionRepository` | `save()` | profile_update_suggestions |
| `ProfileRevisionRepository` | `append()`, `list_by_profile()` | candidate_profile_revisions |

### 关键技术点

- **JSON 字段序列化**：Pydantic model → `json.dumps(model_dump(mode="json"))` → PostgreSQL JSON 列
- **JSON 字段反序列化**：兼容 asyncpg 返回 Python dict（PG JSON 类型）和 str（PG TEXT 存 JSON 串）
- **UPSERT 草稿**：`INSERT ... ON CONFLICT (attempt_id, question_id) DO UPDATE ...` 实现幂等草稿保存
- **部分唯一索引约束**：`deactivate()` + 创建新 attempt 在同一事务中保证 active 唯一性
- **候选人入口**：`get_by_token_hash()` 是唯一不需要 workspace_id 的查询（先找 session，再进入 workspace 上下文）

---

## 阶段 6：TaskService 状态机

**完成时间**：2026-06-02

### 创建文件

| 文件 | 说明 |
|---|---|
| `eval_agent/app/task_service.py` | TaskService 任务状态机编排层 |
| `tests/test_task_service.py` | TaskService 测试（11 项） |

### TaskService 方法和状态转换

**核心方法：**

| 方法 | 输入 | 输出 | 副作用 |
|---|---|---|---|
| `start_step(task_id, step_type)` | task ID + 步骤类型 | InterviewTaskStep (RUNNING) | 创建 step → 更新 task.current_step → 更新 task.status（按 step_type 分阶段）→ 写 AgentEvent |
| `complete_step(task_id, step_id, output_ref)` | step ID + 产出引用 | None | step → SUCCEEDED → 清除 task 失败标记 → 写 AgentEvent |
| `fail_step(task_id, step_id, error)` | 失败 step + TaskError | TaskFailureRecord | step → FAILED → task → FAILED / PARTIAL_FAILED → 创建 failure record → 写 AgentEvent × 2 |
| `retry_step(task_id, step_id, requested_by)` | 要重试的 step | InterviewTask (RETRYING) | task → RETRYING → step → RETRYING → retry_count++ → 清除 error 信息 |
| `retry_succeeded(task_id, step_id)` | task + step | None | step → SUCCEEDED → task 恢复失败前状态 → 清除失败标记 → 标记 failure record resolved |
| `retry_failed(task_id, step_id, error)` | 新错误 | TaskFailureRecord | task → FAILED / PARTIAL_FAILED → 创建新 failure record（retry_of_failure_id 指向前一条） |
| `resolve_failure(failure_id, resolution, resolved_by)` | failure ID + 解决方案 | None | mark resolved_at → 写 AgentEvent |

**状态转换规则：**

```
start_step:
  根据 step_type 决定 task 状态 →
    PREPARING (model_config_validate / resume_parse / jd_parse / candidate_match / plan_generate)
    RUNNING    (answer_analyze / followup_generate / evidence_collect)
    EVALUATING (evaluation / report_generate / profile_memory_update)

fail_step:
  关键步骤   → TaskStatus.FAILED
  非关键步骤 → TaskStatus.PARTIAL_FAILED  (仅 profile_memory_update)

retry_step:
  前置条件: task.status in (FAILED, PARTIAL_FAILED) AND retry_count < max_retries
  → TaskStatus.RETRYING

retry_succeeded:
  → 恢复到失败前所处阶段 (PREPARING / RUNNING / EVALUATING)
  → 清除 error_code, error_message, failed_step_id
  → 最近的 failure record → resolved

retry_failed:
  → 重新进入 FAILED / PARTIAL_FAILED
  → 新 failure record.retry_of_failure_id 指向前一条
  → 旧 failure record 不被覆盖
```

**关键校验：**
- 终止状态 task 不能开始新步骤
- 非 RUNNING 状态的 step 不能标记完成
- 超过 max_retries 不能重试
- 重试失败创建新记录（通过 retry_of_failure_id 串联），旧记录不覆盖

---

## 阶段 7：Workspace 和权限

**完成时间**：2026-06-02

### 创建文件

| 文件 | 说明 |
|---|---|
| `eval_agent/accounts/users.py` | 用户模型和角色定义 |
| `eval_agent/accounts/workspaces.py` | Workspace 初始化（ensure_default_workspace） |
| `eval_agent/accounts/permissions.py` | 权限枚举 + 角色→权限映射 + 校验函数 |
| `eval_agent/accounts/tenancy.py` | TenancyMiddleware + WorkspaceContext + 依赖注入 |
| `eval_agent/app/workspace_service.py` | WorkspaceService 应用服务 |
| `eval_agent/api/auth.py` | 候选人 token 校验 + 管理员认证 + 权限依赖工厂 |
| `eval_agent/api/schemas.py` | 19 个 API Request/Response Pydantic Schema |
| `eval_agent/api/workspace_routes.py` | Workspace 管理 API 路由 |
| `eval_agent/api/main.py` | FastAPI 应用入口：lifespan、中间件、路由注册、健康检查 |
| `tests/test_accounts.py` | Accounts/Workspace/Auth/Permissions 测试（18 项） |

### `eval_agent/accounts/permissions.py` — 权限模型

**17 个权限动作（Permission 枚举）：**

| 分组 | 权限 | 说明 |
|---|---|---|
| 面试管理 | `interview:create` / `read` / `list` / `delete` | CRUD |
| 报告 | `report:read` / `list` | 查看报告 |
| 候选人画像 | `candidate:read` / `edit` / `delete` | 画像管理 |
| 模型配置 | `model_config:create` / `read` / `delete` / `validate` | 配置管理 |
| Task 管理 | `task:read` / `retry` / `resolve` | 失败处理 |
| Workspace | `workspace:read` / `edit` | 工作区管理 |

**角色权限矩阵：**

| 角色 | 权限数 | 特点 |
|---|---|---|
| `admin` | 全部 17 个 | 完全访问 |
| `interviewer` | 9 个 | 可读写面试/报告/画像（不可创建面试/管理配置） |
| `viewer` | 6 个 | 只读 |

### `eval_agent/accounts/tenancy.py` — 租户中间件

**TenancyMiddleware** 请求进入时按优先级解析 workspace_id：
1. 请求头 `X-Workspace-Id`
2. 候选人 API 路径 `/api/interviews/{id}` → 通过 token 解析
3. 自部署模式 → `default` workspace
4. 托管服务模式 → 必须提供（否则后续校验拒绝）

**WorkspaceContext** 注入到 `request.state.workspace_ctx`，包含 `workspace_id` / `is_admin` / `is_candidate` / `source`。

### `eval_agent/api/auth.py` — 认证工具

| 函数 | 用途 |
|---|---|
| `_hash_token(token)` | SHA-256 候选人 token → hash（DB 不存明文） |
| `get_current_admin()` | FastAPI Depends：校验管理员身份 |
| `validate_candidate_token()` | FastAPI Depends：校验候选人 token → (interview_id, workspace_id) |
| `require_permission(p)` | 依赖工厂：校验当前用户拥有指定权限 |

### `eval_agent/api/main.py` — FastAPI 入口

- **lifespan**：startup 初始化 config/DB/Redis + ensure_default_workspace；shutdown 关闭连接
- **中间件**：CORS → TenancyMiddleware
- **路由**：workspace_router + health check
- **健康检查** `/api/health`：返回 DB 和 Redis 连接状态
