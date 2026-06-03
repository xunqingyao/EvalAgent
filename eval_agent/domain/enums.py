"""
EvalAgent 领域枚举定义。

所有状态枚举分为三层，禁止混用：
- SessionStatus: InterviewSession 的粗粒度生命周期状态
- AttemptStatus: InterviewAttempt 的候选人作答生命周期状态
- TaskStatus: InterviewTask 的执行状态
- TaskStepStatus: 单个 task step 的状态

此外还包括部署模式、workspace plan、推荐结论等业务枚举。
"""

from __future__ import annotations

from enum import StrEnum


# =============================================================================
# 三层状态枚举（核心状态机）
# =============================================================================


class SessionStatus(StrEnum):
    """
    InterviewSession 生命周期状态。

    只表达面试资源是否准备好、是否可进入、是否已有最终结果。
    不使用 ABANDONED，因为重开只废弃 attempt，不废弃整个 interview link。
    失败状态是粗粒度状态，面向管理端和候选人入口展示。
    """

    # --- 准备阶段 ---
    CREATED = "CREATED"
    """面试已创建，尚未开始处理 PDF/JD 等准备步骤。"""

    RESUME_PARSED = "RESUME_PARSED"
    """PDF 文本已提取并完成简历结构化。"""

    JD_PARSED = "JD_PARSED"
    """JD 文本已结构化。"""

    PLANNED = "PLANNED"
    """面试计划已生成。"""

    READY = "READY"
    """候选人链接已激活，等待候选人开始面试。"""

    # --- 面试进行中 ---
    IN_PROGRESS = "IN_PROGRESS"
    """候选人正在作答。"""

    FOLLOW_UP = "FOLLOW_UP"
    """候选人正在回答追问。"""

    PAUSED = "PAUSED"
    """候选人主动暂停。"""

    # --- 评估与完成 ---
    EVALUATING = "EVALUATING"
    """正在生成评估报告。"""

    COMPLETED = "COMPLETED"
    """面试报告已完成。"""

    ARCHIVED = "ARCHIVED"
    """回放和报告已归档。"""

    # --- 失败状态 ---
    FAILED_MODEL_CONFIG = "FAILED_MODEL_CONFIG"
    """模型配置验证失败。"""

    FAILED_PDF_PARSE = "FAILED_PDF_PARSE"
    """PDF 校验、文本提取或简历解析失败。"""

    FAILED_JD_PARSE = "FAILED_JD_PARSE"
    """JD 解析失败。"""

    FAILED_PLAN_GENERATION = "FAILED_PLAN_GENERATION"
    """面试计划生成失败。"""

    FAILED_EVALUATION = "FAILED_EVALUATION"
    """评估失败且不可恢复。"""

    FAILED_REPORT_GENERATION = "FAILED_REPORT_GENERATION"
    """报告生成失败且不可恢复。"""

    # --- 终止状态 ---
    CANCELLED = "CANCELLED"
    """管理员取消。"""

    EXPIRED = "EXPIRED"
    """面试链接或 attempt 已过期。"""


class AttemptStatus(StrEnum):
    """
    InterviewAttempt 生命周期状态。

    表达一次候选人作答尝试从准备到完成的全过程。
    COMPLETED、ABANDONED、EXPIRED、CANCELLED、FAILED 都是终止状态。
    只有 PREPARING、READY、IN_PROGRESS、FOLLOW_UP、PAUSED、EVALUATING 是 active 状态。
    """

    PREPARING = "PREPARING"
    """当前 attempt 的准备 task 正在执行中。"""

    READY = "READY"
    """准备完成，等待候选人开始作答。"""

    IN_PROGRESS = "IN_PROGRESS"
    """候选人正在回答面试问题。"""

    FOLLOW_UP = "FOLLOW_UP"
    """当前回答需要追问，等待候选人回答追问。"""

    PAUSED = "PAUSED"
    """候选人主动暂停面试。"""

    EVALUATING = "EVALUATING"
    """面试结束，正在生成评估报告。"""

    COMPLETED = "COMPLETED"
    """当前 attempt 的评估报告已完成。"""

    ABANDONED = "ABANDONED"
    """候选人选择了重开，此 attempt 被废弃。"""

    EXPIRED = "EXPIRED"
    """超过有效期，自动失效。"""

    CANCELLED = "CANCELLED"
    """管理员取消此 attempt。"""

    FAILED = "FAILED"
    """关键步骤失败且当前无法继续。"""


class TaskStatus(StrEnum):
    """
    InterviewTask 执行状态。

    表达一次 attempt 背后的任务执行进度。
    每个 InterviewAttempt 对应一个 InterviewTask。
    FAILED 不一定意味着 session 永久失败；
    如果可重试，管理员可以让 task 进入 RETRYING。
    """

    TASK_CREATED = "TASK_CREATED"
    """task 已创建但尚未开始执行任何步骤。"""

    PREPARING = "PREPARING"
    """正在执行 PDF/JD/计划生成等准备步骤。"""

    WAITING_CANDIDATE = "WAITING_CANDIDATE"
    """准备完成，等待候选人开始或继续作答。"""

    RUNNING = "RUNNING"
    """候选人正在面试流程中。"""

    PAUSED = "PAUSED"
    """候选人主动暂停，task 同步暂停。"""

    EVALUATING = "EVALUATING"
    """正在生成评估和报告。"""

    RETRYING = "RETRYING"
    """某个失败步骤正在重试中。"""

    COMPLETED = "COMPLETED"
    """task 全部步骤成功完成。"""

    PARTIAL_FAILED = "PARTIAL_FAILED"
    """非关键步骤失败，但主报告可用（例如画像更新失败）。"""

    FAILED = "FAILED"
    """关键步骤失败，当前 task 无法继续。"""

    ABANDONED = "ABANDONED"
    """attempt 被重开废弃，task 同步废弃。"""

    EXPIRED = "EXPIRED"
    """task 因 attempt 过期而失效。"""

    CANCELLED = "CANCELLED"
    """管理员或系统取消此 task。"""


class TaskStepStatus(StrEnum):
    """
    单个 InterviewTaskStep 的执行状态。
    """

    PENDING = "PENDING"
    """步骤尚未开始执行。"""

    RUNNING = "RUNNING"
    """步骤正在执行中。"""

    SUCCEEDED = "SUCCEEDED"
    """步骤执行成功。"""

    FAILED = "FAILED"
    """步骤执行失败。"""

    SKIPPED = "SKIPPED"
    """步骤被跳过（非关键步骤且策略允许跳过时）。"""

    RETRYING = "RETRYING"
    """步骤正在重试中。"""


# =============================================================================
# 业务枚举
# =============================================================================


class DeploymentMode(StrEnum):
    """
    部署形态。

    - self_hosted: 用户部署到自己的服务器，使用 default workspace
    - hosted_service: 平台托管，多 workspace 隔离
    """

    SELF_HOSTED = "self_hosted"
    HOSTED_SERVICE = "hosted_service"


class WorkspacePlan(StrEnum):
    """托管服务下的 workspace 套餐级别。"""

    PERSONAL = "personal"
    TEAM = "team"
    ENTERPRISE = "enterprise"


class ModelConfigSource(StrEnum):
    """模型配置来源。"""

    USER_PROVIDED = "user_provided"
    """用户自己提供的 OpenAI-compatible 配置。"""

    PLATFORM_PROVIDED = "platform_provided"
    """平台提供的模型配置，托管服务下可用。"""


class ModelConfigStatus(StrEnum):
    """模型配置的验证状态。"""

    PENDING_VALIDATION = "PENDING_VALIDATION"
    """刚创建，尚未验证。"""

    VALID = "VALID"
    """验证通过，可用。"""

    INVALID = "INVALID"
    """验证失败，不可用。"""

    DISABLED = "DISABLED"
    """已被管理员禁用。"""


class ProviderType(StrEnum):
    """模型协议类型。当前仅支持 openai_compatible。"""

    OPENAI_COMPATIBLE = "openai_compatible"


class Recommendation(StrEnum):
    """评估报告的推荐结论。"""

    STRONG_RECOMMEND = "strong_recommend"
    """强烈推荐（8.5-10.0 分）。"""

    RECOMMEND = "recommend"
    """推荐（7.0-8.4 分）。"""

    HOLD = "hold"
    """保留（5.5-6.9 分），需要更多证据或面试。"""

    NOT_RECOMMEND = "not_recommend"
    """不推荐（0.0-5.4 分）。"""


class EvidencePolarity(StrEnum):
    """证据倾向。"""

    POSITIVE = "positive"
    """正向证据，支持候选人胜任该职位。"""

    NEGATIVE = "negative"
    """负向证据，表明候选人存在不足。"""

    NEUTRAL = "neutral"
    """中性观察，不做正面或负面判断。"""

    RISK = "risk"
    """风险信号，需要关注但尚未定性的问题。"""


class MemoryType(StrEnum):
    """候选人长期记忆的类型。"""

    STRENGTH = "strength"
    """优势。"""

    WEAKNESS = "weakness"
    """短板。"""

    RISK = "risk"
    """风险标记。"""

    PROJECT_EXPERIENCE = "project_experience"
    """项目经验记录。"""

    SKILL_SIGNAL = "skill_signal"
    """技能信号。"""

    INTERVIEW_NOTE = "interview_note"
    """面试备注。"""

    ADMIN_NOTE = "admin_note"
    """管理员备注。"""


class MemorySource(StrEnum):
    """候选人长期记忆的来源。"""

    SYSTEM_GENERATED = "system_generated"
    """系统根据面试证据自动生成。"""

    ADMIN_EDITED = "admin_edited"
    """管理员修改过。"""

    ADMIN_CREATED = "admin_created"
    """管理员手动创建。"""


class MemoryStatus(StrEnum):
    """记忆条目的状态。"""

    ACTIVE = "active"
    """生效中。"""

    ARCHIVED = "archived"
    """已归档。"""

    DISPUTED = "disputed"
    """有争议，需管理员复核。"""


class ClaimType(StrEnum):
    """
    简历声明的类型，决定后续面试如何验证该声明。
    """

    TECHNICAL_SKILL = "technical_skill"
    """技术技能声明，例如"熟悉 MySQL 优化"。"""

    PROJECT_ROLE = "project_role"
    """项目角色声明，例如"负责订单系统架构设计"。"""

    ACHIEVEMENT = "achievement"
    """成果声明，例如"将接口延迟降低了 50%"。"""

    EXPERIENCE = "experience"
    """经历声明，例如"5 年后端开发经验"。"""


class QuestionType(StrEnum):
    """面试问题类型。"""

    PROJECT_DEEP_DIVE = "project_deep_dive"
    """项目深挖问题。"""

    JD_COMPETENCY = "jd_competency"
    """JD 技能匹配问题。"""

    SYSTEM_DESIGN = "system_design"
    """系统设计问题。"""

    TROUBLESHOOTING = "troubleshooting"
    """故障排查问题。"""

    TECHNICAL_TRADEOFF = "technical_tradeoff"
    """技术取舍问题。"""

    COLLABORATION = "collaboration"
    """协作与沟通问题。"""

    BEHAVIORAL = "behavioral"
    """行为面试问题。"""


class FollowUpTrigger(StrEnum):
    """追问触发原因。"""

    TOO_VAGUE = "too_vague"
    """回答太泛，缺少具体方法或细节。"""

    MISSING_PERSONAL_ROLE = "missing_personal_role"
    """只说了团队做了什么，没说个人负责什么。"""

    CONCEPT_CONFUSION = "concept_confusion"
    """概念混淆，例如混淆缓存穿透和缓存击穿。"""

    NO_TRADEOFF = "no_tradeoff"
    """只给了方案，没有讲代价和替代方案。"""

    UNSUPPORTED_RESUME_CLAIM = "unsupported_resume_claim"
    """讲不清简历里声称的项目细节。"""

    CONTRADICTION = "contradiction"
    """当前回答与之前回答或简历声明矛盾。"""


class FindingType(StrEnum):
    """AgentFinding 的类型。"""

    RESUME_RISK = "resume_risk"
    JD_PRIORITY = "jd_priority"
    MATCH_GAP = "match_gap"
    QUESTION_COVERAGE = "question_coverage"
    ANSWER_DEPTH = "answer_depth"
    PROJECT_AUTHENTICITY_SIGNAL = "project_authenticity_signal"
    CONTRADICTION = "contradiction"
    SCORE_SUGGESTION = "score_suggestion"


class KnowledgePurpose(StrEnum):
    """KnowledgeProvider 查询目的。"""

    JD_PARSING = "jd_parsing"
    RESUME_ENRICHMENT = "resume_enrichment"
    PLANNING = "planning"
    QUESTION_GENERATION = "question_generation"
    FOLLOW_UP = "follow_up"
    EVALUATION = "evaluation"
    REPORTING = "reporting"


class EventType(StrEnum):
    """
    系统事件类型。
    关键动作都写入 agent_events 表，用于审计和回放。
    """

    # --- 模型配置 ---
    MODEL_CONFIG_VALIDATED = "model_config_validated"
    MODEL_CONFIG_CREATED = "model_config_created"

    # --- Task ---
    TASK_CREATED = "task_created"
    TASK_STEP_STARTED = "task_step_started"
    TASK_STEP_COMPLETED = "task_step_completed"
    TASK_STEP_FAILED = "task_step_failed"
    TASK_FAILED = "task_failed"
    TASK_PARTIAL_FAILED = "task_partial_failed"
    TASK_RETRY_STARTED = "task_retry_started"
    TASK_RETRY_SUCCEEDED = "task_retry_succeeded"
    TASK_RETRY_FAILED = "task_retry_failed"
    TASK_FAILURE_RESOLVED = "task_failure_resolved"

    # --- 简历与 JD ---
    RESUME_UPLOADED = "resume_uploaded"
    PDF_TEXT_EXTRACTED = "pdf_text_extracted"
    RESUME_PROFILE_EXTRACTED = "resume_profile_extracted"
    JD_PROFILE_EXTRACTED = "jd_profile_extracted"
    CANDIDATE_JD_MATCHED = "candidate_jd_matched"

    # --- PlannerCouncil ---
    PLANNER_COUNCIL_STARTED = "planner_council_started"
    PLANNER_COUNCIL_COMPLETED = "planner_council_completed"
    INTERVIEW_PLANNED = "interview_planned"

    # --- 面试回答 ---
    ATTEMPT_CREATED = "attempt_created"
    INTERVIEW_STARTED = "interview_started"
    QUESTION_PRESENTED = "question_presented"
    ANSWER_SUBMITTED = "answer_submitted"
    DRAFT_SAVED = "draft_saved"

    # --- 暂停与重开 ---
    INTERVIEW_PAUSED = "interview_paused"
    INTERVIEW_CONTINUED = "interview_continued"
    INTERVIEW_STOPPED_EARLY = "interview_stopped_early"
    INTERVIEW_RESTARTED = "interview_restarted"
    ATTEMPT_ABANDONED = "attempt_abandoned"

    # --- InterviewerCouncil ---
    INTERVIEWER_COUNCIL_STARTED = "interviewer_council_started"
    INTERVIEWER_COUNCIL_COMPLETED = "interviewer_council_completed"
    FOLLOW_UP_GENERATED = "follow_up_generated"
    EVIDENCE_COLLECTED = "evidence_collected"

    # --- EvaluatorCouncil ---
    EVALUATOR_COUNCIL_STARTED = "evaluator_council_started"
    EVALUATOR_COUNCIL_COMPLETED = "evaluator_council_completed"
    EVALUATION_STARTED = "evaluation_started"
    EVALUATION_COMPLETED = "evaluation_completed"

    # --- 画像 ---
    PROFILE_UPDATE_SUGGESTED = "profile_update_suggested"
    PROFILE_MEMORY_ADDED = "profile_memory_added"
    PROFILE_MEMORY_UPDATED = "profile_memory_updated"
    PROFILE_MEMORY_ARCHIVED = "profile_memory_archived"

    # --- 报告 ---
    REPORT_GENERATED = "report_generated"


class ErrorCategory(StrEnum):
    """
    TaskFailureRecord 的错误分类。
    用于管理端展示和运维排查。
    """

    MODEL_CONFIG = "model_config"
    """模型配置相关错误。"""

    PDF_PARSE = "pdf_parse"
    """PDF 解析相关错误。"""

    LLM_CALL = "llm_call"
    """LLM 调用失败（HTTP 错误、超时等）。"""

    LLM_SCHEMA = "llm_schema"
    """LLM 输出不符合 schema 校验。"""

    PLANNING = "planning"
    """面试计划生成相关错误。"""

    INTERVIEW_RUNTIME = "interview_runtime"
    """面试执行过程中的运行时错误。"""

    EVALUATION = "evaluation"
    """评估阶段错误。"""

    REPORT = "report"
    """报告生成错误。"""

    PROFILE_MEMORY = "profile_memory"
    """候选人画像更新错误（非关键）。"""

    STORAGE = "storage"
    """数据存储写入错误。"""

    TIMEOUT = "timeout"
    """超时错误。"""

    PERMISSION = "permission"
    """权限错误。"""


class ErrorCode(StrEnum):
    """
    标准化错误码。
    每个底层异常都必须映射到统一错误码。
    """

    # --- 模型配置 ---
    MODEL_AUTH_FAILED = "MODEL_AUTH_FAILED"
    """API Key 无效或鉴权失败，需用户修改配置。不可重试。"""

    MODEL_RATE_LIMITED = "MODEL_RATE_LIMITED"
    """模型接口限流，可重试。"""

    MODEL_TIMEOUT = "MODEL_TIMEOUT"
    """模型调用超时，可重试。"""

    MODEL_SCHEMA_INVALID = "MODEL_SCHEMA_INVALID"
    """模型输出无法通过 JSON schema 校验，可重试。"""

    # --- PDF ---
    PDF_PARSE_EMPTY_TEXT = "PDF_PARSE_EMPTY_TEXT"
    """PDF 无法提取到文本内容。需要重新上传或启用 OCR。"""

    # --- 结构化提取 ---
    RESUME_EXTRACT_FAILED = "RESUME_EXTRACT_FAILED"
    """简历结构化提取失败，可重试。"""

    JD_EXTRACT_FAILED = "JD_EXTRACT_FAILED"
    """JD 结构化提取失败，可重试。"""

    CANDIDATE_MATCH_FAILED = "CANDIDATE_MATCH_FAILED"
    """简历与 JD 匹配分析失败，可重试。"""

    # --- 计划 ---
    PLAN_GENERATION_FAILED = "PLAN_GENERATION_FAILED"
    """面试计划生成失败，可重试。"""

    # --- 面试执行 ---
    ANSWER_ANALYSIS_FAILED = "ANSWER_ANALYSIS_FAILED"
    """回答分析失败，可重试。"""

    FOLLOWUP_GENERATION_FAILED = "FOLLOWUP_GENERATION_FAILED"
    """追问生成失败，可重试。"""

    EVIDENCE_COLLECT_FAILED = "EVIDENCE_COLLECT_FAILED"
    """证据收集失败，可重试。"""

    # --- 评估 ---
    EVALUATION_FAILED = "EVALUATION_FAILED"
    """评估失败，可重试。"""

    REPORT_RENDER_FAILED = "REPORT_RENDER_FAILED"
    """报告渲染失败，可重试。"""

    # --- 画像 ---
    PROFILE_UPDATE_FAILED = "PROFILE_UPDATE_FAILED"
    """候选人画像更新失败，可重试，不阻塞报告交付。"""

    # --- 存储 ---
    STORAGE_WRITE_FAILED = "STORAGE_WRITE_FAILED"
    """数据写入失败，可重试。"""


class RecoverAction(StrEnum):
    """
    失败恢复动作枚举。
    TaskFailureRecord.recover_action 的可选值。
    """

    RETRY_STEP = "retry_step"
    """重新执行当前步骤。"""

    EDIT_MODEL_CONFIG = "edit_model_config"
    """修改模型配置后重试。"""

    REUPLOAD_PDF = "reupload_pdf"
    """重新上传 PDF 简历。"""

    CONTACT_ADMIN = "contact_admin"
    """联系管理员或平台支持。"""

    IGNORE_OPTIONAL_STEP = "ignore_optional_step"
    """忽略非关键步骤的失败。"""


class TextExtractStatus(StrEnum):
    """PDF 文本提取状态。"""

    PENDING = "PENDING"
    """待提取。"""

    SUCCEEDED = "SUCCEEDED"
    """提取成功。"""

    EMPTY = "EMPTY"
    """提取成功但文本为空（扫描件且未启用 OCR）。"""

    FAILED = "FAILED"
    """提取过程出错。"""


class SuggestionStatus(StrEnum):
    """ProfileUpdateSuggestion 的状态。"""

    PENDING = "PENDING"
    """待管理员确认。"""

    APPLIED = "APPLIED"
    """已自动应用或管理员确认应用。"""

    REJECTED = "REJECTED"
    """管理员拒绝。"""

    EXPIRED = "EXPIRED"
    """超过确认窗口，自动过期。"""


class StepType(StrEnum):
    """
    InterviewTaskStep 的步骤类型。
    每个步骤对应面试链路中的一项关键操作。
    """

    MODEL_CONFIG_VALIDATE = "model_config_validate"
    """验证模型配置是否可用。"""

    RESUME_PARSE = "resume_parse"
    """提取 PDF 文本并结构化简历。"""

    JD_PARSE = "jd_parse"
    """结构化 JD 文本。"""

    CANDIDATE_MATCH = "candidate_match"
    """JD 与简历匹配分析。"""

    PLAN_GENERATE = "plan_generate"
    """生成面试计划。"""

    ANSWER_ANALYZE = "answer_analyze"
    """分析候选人回答。"""

    FOLLOWUP_GENERATE = "followup_generate"
    """生成追问。"""

    EVIDENCE_COLLECT = "evidence_collect"
    """收集当前回答的证据。"""

    EVALUATION = "evaluation"
    """生成评估报告。"""

    REPORT_GENERATE = "report_generate"
    """渲染最终报告。"""

    PROFILE_MEMORY_UPDATE = "profile_memory_update"
    """更新候选人长期画像（非关键步骤）。"""


class CouncilName(StrEnum):
    """AgentCouncil 名称。"""

    PLANNER = "PlannerCouncil"
    INTERVIEWER = "InterviewerCouncil"
    EVALUATOR = "EvaluatorCouncil"


class AgentName(StrEnum):
    """子 Agent 名称。"""

    # PlannerCouncil 成员
    RESUME_ANALYST = "ResumeAnalystAgent"
    JD_ANALYST = "JDAnalystAgent"
    MATCH_ANALYST = "MatchAnalystAgent"
    TRACK_PLANNER = "TrackPlannerAgent"
    QUESTION_DESIGNER = "QuestionDesignerAgent"
    PLAN_CRITIC = "PlanCriticAgent"

    # InterviewerCouncil 成员
    LEAD_INTERVIEWER = "LeadInterviewerAgent"
    DEPTH_PROBE = "DepthProbeAgent"
    PROJECT_AUTHENTICITY = "ProjectAuthenticityAgent"
    CONTRADICTION = "ContradictionAgent"
    EVIDENCE = "EvidenceAgent"

    # EvaluatorCouncil 成员
    TECHNICAL_UNDERSTANDING = "TechnicalUnderstandingEvaluator"
    PROJECT_AUTHENTICITY_EVAL = "ProjectAuthenticityEvaluator"
    JD_FIT = "JDFitEvaluator"
    ENGINEERING_JUDGMENT = "EngineeringJudgmentEvaluator"
    PROBLEM_ANALYSIS = "ProblemAnalysisEvaluator"
    COMMUNICATION = "CommunicationEvaluator"
    RISK_REVIEW = "RiskReviewAgent"
    SCORE_CALIBRATOR = "ScoreCalibratorAgent"
    REPORT_SYNTHESIZER = "ReportSynthesizerAgent"


# =============================================================================
# 辅助：状态机相关判断
# =============================================================================

# Attempt 的 active 状态集合（非终止状态）
ACTIVE_ATTEMPT_STATUSES: frozenset[AttemptStatus] = frozenset({
    AttemptStatus.PREPARING,
    AttemptStatus.READY,
    AttemptStatus.IN_PROGRESS,
    AttemptStatus.FOLLOW_UP,
    AttemptStatus.PAUSED,
    AttemptStatus.EVALUATING,
})

# Attempt 的终止状态集合
TERMINAL_ATTEMPT_STATUSES: frozenset[AttemptStatus] = frozenset({
    AttemptStatus.COMPLETED,
    AttemptStatus.ABANDONED,
    AttemptStatus.EXPIRED,
    AttemptStatus.CANCELLED,
    AttemptStatus.FAILED,
})

# Task 的终止状态集合（完成后不再接受新操作）
TERMINAL_TASK_STATUSES: frozenset[TaskStatus] = frozenset({
    TaskStatus.COMPLETED,
    TaskStatus.ABANDONED,
    TaskStatus.EXPIRED,
    TaskStatus.CANCELLED,
    TaskStatus.FAILED,
})


def is_key_step(step_type: StepType) -> bool:
    """
    判断给定步骤类型是否为关键步骤。

    关键步骤失败时 task 进入 FAILED。
    非关键步骤失败时 task 可进入 PARTIAL_FAILED。

    Args:
        step_type: 步骤类型枚举值。

    Returns:
        True 表示关键步骤，False 表示非关键步骤。
    """
    # 只有 profile_memory_update 是非关键步骤
    non_key_steps: frozenset[StepType] = frozenset({
        StepType.PROFILE_MEMORY_UPDATE,
    })
    return step_type not in non_key_steps
