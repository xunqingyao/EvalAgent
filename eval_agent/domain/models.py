"""
EvalAgent 核心领域模型。

所有领域对象使用 Pydantic BaseModel 定义，支持：
- 结构化序列化/反序列化（用于 JSON 字段存储和 API 响应）
- 字段级校验
- 类型安全

设计原则：
- 所有 workspace 归属对象必须有 workspace_id
- 状态枚举分层：SessionStatus / AttemptStatus / TaskStatus 不混用
- candidate_token 不出现在持久化模型中，只存 hash
- API Key 只存 encrypted 字段，不存明文
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from eval_agent.domain.enums import (
    AttemptStatus,
    ClaimType,
    CouncilName,
    DeploymentMode,
    ErrorCategory,
    ErrorCode,
    EvidencePolarity,
    FindingType,
    FollowUpTrigger,
    KnowledgePurpose,
    MemorySource,
    MemoryStatus,
    MemoryType,
    ModelConfigSource,
    ModelConfigStatus,
    ProviderType,
    QuestionType,
    Recommendation,
    RecoverAction,
    SessionStatus,
    StepType,
    SuggestionStatus,
    TaskStatus,
    TaskStepStatus,
    TextExtractStatus,
    WorkspacePlan,
)


# =============================================================================
# ID 生成工具
# =============================================================================


def new_id(prefix: str) -> str:
    """
    生成带前缀的唯一 ID。

    ID 格式: {prefix}_{uuid_hex_short}
    例如: iv_a1b2c3d4, att_e5f6g7h8

    Args:
        prefix: ID 前缀，建议 2-4 字符。

    Returns:
        格式为 {prefix}_{8位随机hex} 的唯一 ID。
    """
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


# =============================================================================
# Workspace
# =============================================================================


class Workspace(BaseModel):
    """
    Workspace 表示资源归属边界。

    自部署模式下只有一个 default workspace。
    托管服务模式下每个用户或团队对应一个 workspace。
    所有面试、候选人画像、模型配置、报告都必须归属到某个 workspace。
    """

    workspace_id: str = Field(
        default_factory=lambda: new_id("ws"),
        description="workspace 唯一 ID",
    )
    name: str = Field(..., description="workspace 名称")
    owner_user_id: str = Field(
        ..., description="workspace 所有者用户 ID"
    )
    deployment_mode: DeploymentMode = Field(
        default=DeploymentMode.SELF_HOSTED,
        description="部署形态",
    )
    plan: WorkspacePlan = Field(
        default=WorkspacePlan.PERSONAL,
        description="套餐级别",
    )
    public_base_url: str = Field(
        default="http://127.0.0.1:8900",
        description="候选人链接的域名前缀，用于生成候选人入口 URL",
    )
    allow_user_model_config: bool = Field(
        default=True,
        description="是否允许用户自带模型配置",
    )
    allow_platform_model_config: bool = Field(
        default=False,
        description="是否允许使用平台提供的模型配置",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="创建时间",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="最后更新时间",
    )


# =============================================================================
# LLM 模型配置
# =============================================================================


class LLMModelConfig(BaseModel):
    """
    用户或平台为本次面试选择的 OpenAI-compatible 模型配置。

    api_key 必须加密保存，不允许明文入库。
    API 响应中只返回 masked_key，不返回 encrypted_api_key。
    """

    model_config_id: str = Field(
        default_factory=lambda: new_id("mc"),
        description="模型配置唯一 ID",
    )
    workspace_id: str = Field(
        ..., description="所属 workspace ID"
    )
    owner_user_id: str = Field(
        ..., description="配置所有者用户 ID"
    )
    display_name: str | None = Field(
        default=None,
        description="配置的显示名称，便于用户在列表中识别",
    )
    provider_type: ProviderType = Field(
        default=ProviderType.OPENAI_COMPATIBLE,
        description="模型协议类型，当前仅支持 openai_compatible",
    )
    config_source: ModelConfigSource = Field(
        ..., description="配置来源：用户提供 或 平台提供"
    )
    base_url: str = Field(
        ...,
        description="OpenAI-compatible API base URL，例如 https://api.example.com/v1",
    )
    model: str = Field(
        ...,
        description="模型名称，直接透传给 Chat Completions API",
    )
    encrypted_api_key: str = Field(
        ...,
        description="加密后的 API Key，不允许明文存储",
    )
    status: ModelConfigStatus = Field(
        default=ModelConfigStatus.PENDING_VALIDATION,
        description="配置验证状态",
    )
    last_validated_at: datetime | None = Field(
        default=None,
        description="上次验证时间",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="创建时间",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="最后更新时间",
    )

    @property
    def masked_key(self) -> str:
        """
        返回脱敏后的 API Key。

        例如: sk-a1b2c3d4e5f6g7h8 → sk-***g7h8

        Returns:
            脱敏后的 key 字符串。
        """
        # 解密由调用方控制，此处只对已解密的值做脱敏
        return "***masked***"


class ModelValidationResult(BaseModel):
    """模型配置验证结果。"""

    valid: bool = Field(..., description="配置是否通过验证")
    provider_type: ProviderType = Field(
        default=ProviderType.OPENAI_COMPATIBLE,
        description="识别的协议类型",
    )
    model: str = Field(default="", description="验证的模型名")
    latency_ms: int = Field(
        default=0, description="验证请求的延迟（毫秒）"
    )
    error_message: str | None = Field(
        default=None, description="验证失败时的错误信息"
    )


# =============================================================================
# 简历相关领域对象
# =============================================================================


class EducationItem(BaseModel):
    """教育经历。"""

    school: str = Field(default="", description="学校名称")
    degree: str = Field(default="", description="学位")
    major: str = Field(default="", description="专业")
    start_date: str = Field(default="", description="入学时间")
    end_date: str = Field(default="", description="毕业时间")


class WorkExperienceItem(BaseModel):
    """工作经历。"""

    company: str = Field(default="", description="公司名称")
    title: str = Field(default="", description="职位名称")
    start_date: str = Field(default="", description="入职时间")
    end_date: str = Field(default="", description="离职时间")
    responsibilities: list[str] = Field(
        default_factory=list, description="工作职责描述"
    )
    highlights: list[str] = Field(
        default_factory=list, description="关键成果或亮点"
    )


class ProjectItem(BaseModel):
    """项目经历。"""

    name: str = Field(default="", description="项目名称")
    role: str = Field(default="", description="在项目中的角色")
    start_date: str = Field(default="", description="项目开始时间")
    end_date: str = Field(default="", description="项目结束时间")
    description: str = Field(default="", description="项目描述")
    technologies: list[str] = Field(
        default_factory=list, description="使用的技术栈"
    )
    highlights: list[str] = Field(
        default_factory=list, description="项目亮点或个人贡献"
    )


class SkillClaim(BaseModel):
    """技能声明。"""

    name: str = Field(..., description="技能名称")
    level: str = Field(
        default="", description="自评等级: beginner/intermediate/advanced/expert"
    )
    years: float = Field(default=0, description="使用年限")
    evidence: str = Field(
        default="", description="简历中支撑此技能的具体描述"
    )


class TimelineItem(BaseModel):
    """简历时间线节点。"""

    date: str = Field(..., description="时间点")
    event: str = Field(..., description="事件描述：入职、毕业、项目等")
    category: str = Field(
        default="", description="事件分类：education/work/project"
    )


class ResumeClaim(BaseModel):
    """
    简历声明 —— 可以在面试中被验证或挑战的一句话。

    示例：
    - "负责订单系统架构设计"
    - "优化 MySQL 慢查询，将 P95 延迟降低 60%"
    - "参与微服务拆分项目"
    """

    claim_id: str = Field(
        default_factory=lambda: new_id("rc"),
        description="声明唯一 ID",
    )
    source_section: str = Field(
        default="", description="声明来源段落：work_experience / projects / skills"
    )
    text: str = Field(..., description="声明原文")
    claim_type: ClaimType = Field(
        default=ClaimType.TECHNICAL_SKILL,
        description="声明类型",
    )
    related_project: str | None = Field(
        default=None, description="关联的简历项目名称"
    )
    ability_points: list[str] = Field(
        default_factory=list,
        description="此声明隐含的能力点，用于面试出题",
    )
    confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="LLM 对该声明可验证性的信心度，0-1",
    )


class ResumeRiskFlag(BaseModel):
    """简历风险标记。"""

    flag_id: str = Field(
        default_factory=lambda: new_id("rf"),
        description="风险标记 ID",
    )
    flag_type: str = Field(
        ..., description="风险类型：timeline_gap / over_claim / frequent_job_change"
    )
    description: str = Field(..., description="风险描述")
    severity: str = Field(
        default="medium", description="严重程度：low / medium / high"
    )
    related_claim_ids: list[str] = Field(
        default_factory=list, description="关联的 ResumeClaim ID"
    )


class ResumeProfile(BaseModel):
    """结构化简历画像。"""

    profile_id: str = Field(
        default_factory=lambda: new_id("rp"),
        description="简历画像唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    candidate_name: str | None = Field(
        default=None, description="候选人姓名"
    )
    candidate_profile_id: str | None = Field(
        default=None,
        description="关联的候选人长期画像 ID，匹配或创建后填入",
    )
    email: str | None = Field(default=None, description="电子邮箱")
    phone: str | None = Field(default=None, description="电话号码")
    education: list[EducationItem] = Field(
        default_factory=list, description="教育经历"
    )
    work_experience: list[WorkExperienceItem] = Field(
        default_factory=list, description="工作经历"
    )
    projects: list[ProjectItem] = Field(
        default_factory=list, description="项目经历"
    )
    skills: list[SkillClaim] = Field(
        default_factory=list, description="技能列表"
    )
    certificates: list[str] = Field(
        default_factory=list, description="证书列表"
    )
    timeline: list[TimelineItem] = Field(
        default_factory=list, description="时间线"
    )
    claims: list[ResumeClaim] = Field(
        default_factory=list,
        description="从简历中提取的可验证声明",
    )
    risk_flags: list[ResumeRiskFlag] = Field(
        default_factory=list,
        description="简历中检测到的风险点",
    )

    @property
    def summary(self) -> str:
        """生成简历画像的短文本摘要。"""
        name = self.candidate_name or "未知候选人"
        skills_str = ", ".join(s.name for s in self.skills[:5])
        exp_years = len(self.work_experience)
        return f"{name} | {exp_years}段工作经历 | 技能: {skills_str}"


class ResumeDocument(BaseModel):
    """PDF 简历文档元数据和提取结果。"""

    document_id: str = Field(
        default_factory=lambda: new_id("doc"),
        description="文档唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    interview_id: str = Field(..., description="关联的面试 ID")
    original_filename: str = Field(
        ..., description="用户上传时的原始文件名"
    )
    storage_uri: str = Field(
        ..., description="文件存储路径，使用随机文件名"
    )
    mime_type: str = Field(
        default="application/pdf",
        description="文件 MIME 类型，只允许 application/pdf",
    )
    file_size_bytes: int = Field(
        ..., description="文件大小（字节）"
    )
    sha256: str = Field(
        ...,
        description="文件 SHA-256 哈希，用于去重和完整性校验",
    )
    text_extract_status: TextExtractStatus = Field(
        default=TextExtractStatus.PENDING,
        description="文本提取状态",
    )
    extracted_text: str = Field(
        default="", description="从 PDF 提取出的纯文本"
    )
    page_count: int | None = Field(
        default=None, description="PDF 页数"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="上传时间"
    )


class PdfTextExtractionResult(BaseModel):
    """PDF 文本提取结果。"""

    status: TextExtractStatus = Field(
        ..., description="提取状态"
    )
    text: str = Field(default="", description="提取的纯文本")
    page_count: int | None = Field(
        default=None, description="PDF 页数"
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="提取过程中的警告信息，例如缺少字体、扫描件提示等",
    )


# =============================================================================
# JD 相关领域对象
# =============================================================================


class JDRequirement(BaseModel):
    """
    JD 中的单项技能或能力要求。

    每个 requirement 都被分配 importance（重要性权重），
    用于面试计划中的时间分配。
    """

    requirement_id: str = Field(
        default_factory=lambda: new_id("jr"),
        description="要求唯一 ID",
    )
    name: str = Field(..., description="要求名称，例如 MySQL 优化")
    category: str = Field(
        default="",
        description="要求分类：backend / frontend / database / system_design / soft_skill",
    )
    importance: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="该要求在岗位中的重要性权重，0-1",
    )
    raw_text: str = Field(
        default="", description="JD 中对应的原文描述"
    )
    ability_points: list[str] = Field(
        default_factory=list,
        description="此要求对应的具体能力点，用于出题",
    )


class JDProfile(BaseModel):
    """结构化 JD 画像。"""

    jd_profile_id: str = Field(
        default_factory=lambda: new_id("jd"),
        description="JD 画像唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    position_title: str = Field(..., description="岗位名称")
    seniority: str | None = Field(
        default=None,
        description="岗位级别：junior / mid / senior / expert",
    )
    responsibilities: list[str] = Field(
        default_factory=list, description="岗位职责列表"
    )
    required_skills: list[JDRequirement] = Field(
        default_factory=list, description="必须技能要求"
    )
    preferred_skills: list[JDRequirement] = Field(
        default_factory=list, description="加分技能要求"
    )
    domain_keywords: list[str] = Field(
        default_factory=list, description="领域关键词"
    )
    evaluation_focus: list[str] = Field(
        default_factory=list,
        description="评估重点方向，由 JD 解析 Agent 推荐",
    )

    @property
    def key_requirements(self) -> list[JDRequirement]:
        """获取重要性 >= 0.7 的高优先级要求。"""
        return [r for r in self.required_skills if r.importance >= 0.7]


# =============================================================================
# JD 与简历匹配
# =============================================================================


class MatchedRequirement(BaseModel):
    """JD 要求与简历能够匹配上的项。"""

    jd_requirement: str = Field(
        ..., description="JD 要求描述"
    )
    resume_evidence: str = Field(
        default="", description="简历中支撑此要求的证据"
    )
    confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="匹配置信度",
    )
    recommended_track: str = Field(
        default="project_deep_dive",
        description="推荐的 AssessmentTrack 用于面试验证",
    )


class MissingRequirement(BaseModel):
    """JD 要求但简历中未体现的项。"""

    jd_requirement: str = Field(
        ..., description="JD 要求描述"
    )
    reason: str = Field(
        default="", description="为什么判定为缺失"
    )
    recommended_track: str = Field(
        default="jd_competency",
        description="推荐的 AssessmentTrack",
    )


class UncertainRequirement(BaseModel):
    """简历模糊提到但无法确认的 JD 要求。"""

    jd_requirement: str = Field(
        ..., description="JD 要求描述"
    )
    reason: str = Field(
        default="", description="为什么判定为不确定"
    )
    recommended_track: str = Field(
        default="project_deep_dive",
        description="推荐的 AssessmentTrack 用于面试验证",
    )


class OverClaimedArea(BaseModel):
    """简历声称很强但缺少支撑细节的领域。"""

    area: str = Field(..., description="声称的领域名称")
    claim_ids: list[str] = Field(
        default_factory=list, description="关联的 ResumeClaim ID"
    )
    concern: str = Field(default="", description="疑虑描述")


class CandidateJDMatch(BaseModel):
    """JD 与简历匹配分析结果。"""

    match_id: str = Field(
        default_factory=lambda: new_id("mh"),
        description="匹配分析唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    interview_id: str = Field(..., description="关联的面试 ID")
    matched_requirements: list[MatchedRequirement] = Field(
        default_factory=list, description="匹配上的 JD 要求"
    )
    missing_requirements: list[MissingRequirement] = Field(
        default_factory=list, description="缺失的 JD 要求"
    )
    uncertain_requirements: list[UncertainRequirement] = Field(
        default_factory=list, description="不确定是否匹配的 JD 要求"
    )
    over_claimed_areas: list[OverClaimedArea] = Field(
        default_factory=list, description="过度声称但缺少支撑的领域"
    )
    recommended_tracks: list[str] = Field(
        default_factory=list, description="根据匹配分析推荐的 AssessmentTrack 列表"
    )


# =============================================================================
# 面试计划
# =============================================================================


class QuestionRubric(BaseModel):
    """
    题目评分标准。

    定义什么样的回答算"好"、"可接受"、"差"。
    用于 EvaluatorAgent 逐题打分。
    """

    dimension_weights: dict[str, float] = Field(
        default_factory=dict,
        description="各评分维度的权重分配，例如 {'technical_understanding': 0.5, 'communication': 0.3}",
    )
    strong_signals: list[str] = Field(
        default_factory=list, description="高分信号：回答包含这些点说明候选人很强"
    )
    acceptable_signals: list[str] = Field(
        default_factory=list, description="及格信号：回答包含这些点说明基本合格"
    )
    weak_signals: list[str] = Field(
        default_factory=list, description="低分信号：回答包含这些点说明理解不足"
    )
    risk_signals: list[str] = Field(
        default_factory=list, description="风险信号：回答包含这些点需要标记风险"
    )


class FollowUpPolicy(BaseModel):
    """
    追问策略。

    控制每道题最多追问几轮、触发条件和停止条件。
    """

    max_follow_ups: int = Field(
        default=2, ge=0, le=5, description="此题最多追问轮数"
    )
    triggers: list[FollowUpTrigger] = Field(
        default_factory=list, description="启用追问的触发条件"
    )
    stop_conditions: list[str] = Field(
        default_factory=list,
        description="停止追问的条件，例如：回答包含具体数据、个人角色明确",
    )


class InterviewQuestion(BaseModel):
    """
    面试问题。

    候选人只能看到 title、prompt 和必要的上下文，
    看不到 rubric、expected_signal、risk_signal 和内部 ID 引用。
    """

    question_id: str = Field(
        default_factory=lambda: new_id("q"),
        description="问题唯一 ID",
    )
    track_id: str = Field(
        ..., description="所属 AssessmentTrack ID"
    )
    title: str = Field(..., description="问题标题，候选人可见")
    prompt: str = Field(..., description="问题正文，候选人可见")
    question_type: QuestionType = Field(
        default=QuestionType.PROJECT_DEEP_DIVE,
        description="问题类型",
    )
    target_ability_points: list[str] = Field(
        default_factory=list, description="此题考察的能力点"
    )
    resume_claim_ids: list[str] = Field(
        default_factory=list,
        description="引用的 ResumeClaim ID（候选人不可见）",
    )
    jd_requirement_ids: list[str] = Field(
        default_factory=list,
        description="引用的 JDRequirement ID（候选人不可见）",
    )
    expected_signal: list[str] = Field(
        default_factory=list,
        description="预期的正向信号（候选人不可见）",
    )
    risk_signal: list[str] = Field(
        default_factory=list,
        description="预期的风险信号（候选人不可见）",
    )
    rubric: QuestionRubric = Field(
        default_factory=QuestionRubric,
        description="评分标准（候选人不可见）",
    )
    follow_up_policy: FollowUpPolicy = Field(
        default_factory=FollowUpPolicy,
        description="追问策略（候选人不可见）",
    )
    estimated_minutes: int = Field(
        default=5, ge=1, description="预计此题用时（分钟）"
    )

    def candidate_view(self) -> dict[str, Any]:
        """
        返回候选人可见的字段（去掉内部评分与控制信息）。

        Returns:
            仅包含 title、prompt 和 question_type 等候选人可见字段。
        """
        return {
            "question_id": self.question_id,
            "title": self.title,
            "prompt": self.prompt,
            "question_type": self.question_type,
            "estimated_minutes": self.estimated_minutes,
        }


class CoverageItem(BaseModel):
    """
    面试计划的覆盖项。

    每一个 JD 要求或简历声明都应被至少一个问题覆盖。
    """

    target_id: str = Field(
        ..., description="被覆盖的目标 ID：JD requirement_id 或 resume claim_id"
    )
    target_type: str = Field(
        ..., description="目标类型：jd_requirement / resume_claim"
    )
    question_ids: list[str] = Field(
        default_factory=list, description="覆盖此目标的问题 ID 列表"
    )
    coverage_level: str = Field(
        default="partial",
        description="覆盖程度：full / partial / none",
    )


class AssessmentTrackPlan(BaseModel):
    """单个 AssessmentTrack 的时间分配和问题规划。"""

    track_id: str = Field(..., description="Track 唯一标识")
    track_name: str = Field(..., description="Track 名称，例如 ProjectDeepDive")
    allocated_minutes: int = Field(
        default=10, description="分配的时间（分钟）"
    )
    question_count: int = Field(
        default=2, description="此 Track 的问题数量"
    )


class InterviewPlan(BaseModel):
    """面试计划。"""

    plan_id: str = Field(
        default_factory=lambda: new_id("pl"),
        description="面试计划唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    interview_id: str = Field(..., description="关联的面试 ID")
    duration_minutes: int = Field(
        default=45, description="面试总时长（分钟）"
    )
    tracks: list[AssessmentTrackPlan] = Field(
        default_factory=list, description="各 AssessmentTrack 的时间分配"
    )
    questions: list[InterviewQuestion] = Field(
        default_factory=list, description="有序的问题列表"
    )
    coverage: list[CoverageItem] = Field(
        default_factory=list, description="JD 要求和简历声明的覆盖矩阵"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="计划生成时间"
    )

    @property
    def question_count(self) -> int:
        """问题总数。"""
        return len(self.questions)

    @property
    def total_planned_minutes(self) -> int:
        """所有 question 预计用时的总和。"""
        return sum(q.estimated_minutes for q in self.questions)


# =============================================================================
# 面试会话、Attempt、Task
# =============================================================================


class InterviewSession(BaseModel):
    """
    面试会话 —— 一次面试链接和所有关联资源的根对象。

    InterviewSession 不包含 ABANDONED 状态，因为重开只废弃 attempt。
    失败状态是粗粒度的，详细失败信息在 InterviewTask 和 TaskFailureRecord 中。
    """

    interview_id: str = Field(
        default_factory=lambda: new_id("iv"),
        description="面试唯一 ID",
    )
    workspace_id: str = Field(
        ..., description="所属 workspace ID"
    )
    status: SessionStatus = Field(
        default=SessionStatus.CREATED,
        description="面试当前状态",
    )
    position_title: str = Field(
        ..., description="岗位名称"
    )
    candidate_name: str | None = Field(
        default=None, description="候选人姓名（从简历提取）"
    )
    duration_minutes: int = Field(
        default=45, description="面试时长（分钟）"
    )
    target_seniority: str | None = Field(
        default=None, description="目标岗位级别"
    )
    candidate_profile_id: str | None = Field(
        default=None, description="候选人长期画像 ID"
    )
    jd_profile_id: str = Field(
        ..., description="JD 画像 ID"
    )
    resume_profile_id: str = Field(
        ..., description="简历画像 ID"
    )
    model_config_id: str = Field(
        ..., description="本场面试使用的模型配置 ID"
    )
    plan_id: str | None = Field(
        default=None, description="面试计划 ID"
    )
    report_id: str | None = Field(
        default=None, description="最终评估报告 ID"
    )
    created_by: str = Field(
        default="", description="创建者用户 ID"
    )
    candidate_token_hash: str = Field(
        default="",
        description="候选人访问 token 的哈希值，不存明文",
    )
    candidate_token_expires_at: datetime | None = Field(
        default=None, description="候选人 token 过期时间"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="创建时间"
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="最后更新时间"
    )


class InterviewAttempt(BaseModel):
    """
    候选人一次作答尝试。

    同一 InterviewSession 可以有多个 attempt（重开场景）。
    同一时间只有一个 is_active=true 的 attempt。
    候选人作答进度以当前 active attempt 为准。
    """

    attempt_id: str = Field(
        default_factory=lambda: new_id("att"),
        description="attempt 唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_no: int = Field(
        default=1, ge=1, description="attempt 序号，从 1 开始"
    )
    status: AttemptStatus = Field(
        default=AttemptStatus.PREPARING,
        description="attempt 当前状态",
    )
    current_question_id: str | None = Field(
        default=None, description="当前正在回答的问题 ID"
    )
    current_follow_up_id: str | None = Field(
        default=None, description="当前正在回答的追问 ID"
    )
    started_at: datetime | None = Field(
        default=None, description="候选人开始作答的时间"
    )
    paused_at: datetime | None = Field(
        default=None, description="最近一次暂停的时间"
    )
    stopped_at: datetime | None = Field(
        default=None, description="提前结束的时间"
    )
    completed_at: datetime | None = Field(
        default=None, description="面试完成时间"
    )
    expires_at: datetime | None = Field(
        default=None, description="attempt 过期时间，超时后不再接受作答"
    )
    total_paused_seconds: int = Field(
        default=0, ge=0, description="累计暂停秒数"
    )
    pause_count: int = Field(
        default=0, ge=0, description="累计暂停次数"
    )
    is_active: bool = Field(
        default=True,
        description="是否为当前 active attempt，重开后旧 attempt 置为 false",
    )
    ended_early: bool = Field(
        default=False,
        description="是否由候选人提前结束",
    )
    abandoned_reason: str | None = Field(
        default=None, description="被废弃的原因"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="创建时间"
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="最后更新时间"
    )

    @property
    def is_terminal(self) -> bool:
        """是否为终止状态。"""
        from eval_agent.domain.enums import TERMINAL_ATTEMPT_STATUSES
        return self.status in TERMINAL_ATTEMPT_STATUSES


class InterviewTask(BaseModel):
    """
    一次 attempt 背后的长生命周期执行任务。

    Task 是状态、失败、重试和恢复的入口。
    候选人交互阶段 task 处于 WAITING_CANDIDATE 或 RUNNING。
    """

    task_id: str = Field(
        default_factory=lambda: new_id("task"),
        description="task 唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_id: str = Field(
        ..., description="关联的 attempt ID"
    )
    status: TaskStatus = Field(
        default=TaskStatus.TASK_CREATED,
        description="task 当前状态",
    )
    current_step: str = Field(
        default="", description="当前正在执行的 step_type"
    )
    progress: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="task 整体进度，0.0 - 1.0",
    )
    failed_step_id: str | None = Field(
        default=None, description="失败的 step ID"
    )
    error_code: str | None = Field(
        default=None, description="当前错误码"
    )
    error_message: str | None = Field(
        default=None, description="面向用户的错误信息"
    )
    error_detail_json: dict[str, object] | None = Field(
        default=None, description="面向管理员的错误详情（不包含敏感信息）"
    )
    retry_count: int = Field(
        default=0, ge=0, description="累计重试次数"
    )
    max_retries: int = Field(
        default=2, ge=0, description="最大重试次数"
    )
    last_error_at: datetime | None = Field(
        default=None, description="最近一次错误发生时间"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="创建时间"
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="最后更新时间"
    )

    @property
    def can_retry(self) -> bool:
        """当前是否还可以重试。"""
        return (
            self.retry_count < self.max_retries
            and self.status in (TaskStatus.FAILED, TaskStatus.PARTIAL_FAILED)
        )


class InterviewTaskStep(BaseModel):
    """单个 task 步骤的执行记录。"""

    step_id: str = Field(
        default_factory=lambda: new_id("step"),
        description="step 唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    task_id: str = Field(..., description="所属 task ID")
    step_type: StepType = Field(
        ..., description="步骤类型"
    )
    status: TaskStepStatus = Field(
        default=TaskStepStatus.PENDING,
        description="步骤当前状态",
    )
    started_at: datetime | None = Field(
        default=None, description="开始执行时间"
    )
    completed_at: datetime | None = Field(
        default=None, description="完成时间"
    )
    retry_count: int = Field(
        default=0, ge=0, description="此步骤的重试次数"
    )
    error_code: str | None = Field(
        default=None, description="失败时的错误码"
    )
    error_category: str | None = Field(
        default=None, description="失败时的错误分类"
    )
    error_message: str | None = Field(
        default=None, description="面向用户的错误信息"
    )
    error_detail_json: dict[str, object] | None = Field(
        default=None, description="错误详情"
    )
    output_ref: str | None = Field(
        default=None,
        description="步骤产出的引用 key，例如 plan_id / report_id",
    )


class TaskFailureRecord(BaseModel):
    """
    任务失败记录。

    记录每次失败的原因、是否可重试以及恢复动作。
    多次重试会产生多条 failure record，通过 retry_of_failure_id 关联。
    问题解决后写入 resolved_at 和 resolution。
    """

    failure_id: str = Field(
        default_factory=lambda: new_id("fail"),
        description="失败记录唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    task_id: str = Field(..., description="所属 task ID")
    step_id: str | None = Field(
        default=None, description="失败的 step ID"
    )
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_id: str = Field(
        ..., description="关联的 attempt ID"
    )
    step_type: str | None = Field(
        default=None, description="失败的步骤类型"
    )
    error_code: ErrorCode = Field(
        ..., description="统一错误码"
    )
    error_category: ErrorCategory = Field(
        ..., description="错误分类"
    )
    user_message: str = Field(
        ...,
        description="面向用户展示的错误信息（不包含密钥、堆栈等敏感数据）",
    )
    technical_message: str | None = Field(
        default=None,
        description="面向管理员的排查信息（不包含完整 prompt 和密钥）",
    )
    retryable: bool = Field(
        default=False, description="此错误是否可重试"
    )
    recover_action: RecoverAction | None = Field(
        default=None, description="推荐的恢复动作"
    )
    raw_error_ref: str | None = Field(
        default=None,
        description="指向受控存储中的详细错误对象，默认只有管理员可访问",
    )
    task_status_before: str = Field(
        ..., description="失败前 task 的状态"
    )
    task_status_after: str = Field(
        ..., description="失败后 task 的状态"
    )
    retry_of_failure_id: str | None = Field(
        default=None,
        description="如果是重试失败，指向被重试的 failure record ID",
    )
    resolved_at: datetime | None = Field(
        default=None, description="问题解决时间"
    )
    resolution: str | None = Field(
        default=None, description="解决方案描述"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="创建时间"
    )


class InterviewControlPolicy(BaseModel):
    """
    面试控制策略。

    控制暂停、重开、断线等候选人行为的边界条件。
    默认值由全局配置提供，可在 workspace 或 interview 级别覆盖。
    """

    allow_pause: bool = Field(
        default=True, description="是否允许候选人暂停"
    )
    max_pause_count: int = Field(
        default=2, description="最多暂停次数"
    )
    max_pause_minutes: int = Field(
        default=10, description="单次最长暂停分钟数"
    )
    allow_restart: bool = Field(
        default=True, description="是否允许重开 attempt"
    )
    max_attempts: int = Field(
        default=2, description="最多 attempt 次数"
    )
    restart_reuses_plan: bool = Field(
        default=True,
        description="重开时是否复用原面试计划，false 时重新生成",
    )
    browser_close_pauses_timer: bool = Field(
        default=False,
        description="关闭浏览器是否自动暂停计时",
    )
    disconnected_grace_seconds: int = Field(
        default=0, description="断线宽限秒数"
    )


class AnswerDraft(BaseModel):
    """候选人回答草稿。只用于恢复输入框，不进入评分。"""

    draft_id: str = Field(
        default_factory=lambda: new_id("dft"),
        description="草稿唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_id: str = Field(
        ..., description="关联的 attempt ID"
    )
    question_id: str = Field(
        ..., description="关联的问题 ID"
    )
    content: str = Field(default="", description="草稿内容")
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="最后保存时间"
    )


# =============================================================================
# 问答
# =============================================================================


class AnswerTurn(BaseModel):
    """
    一次问答记录（包含候选人回答和追问）。

    通过 parent_turn_id 形成追问链：
    初始回答 parent_turn_id 为 None，追问的 parent_turn_id 指向上一轮回答。
    """

    turn_id: str = Field(
        default_factory=lambda: new_id("turn"),
        description="回答唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_id: str = Field(
        ..., description="关联的 attempt ID"
    )
    question_id: str = Field(
        ..., description="关联的问题 ID"
    )
    parent_turn_id: str | None = Field(
        default=None,
        description="上一轮追问的 turn_id，初始回答为 None",
    )
    speaker: Literal["candidate", "interviewer"] = Field(
        default="candidate",
        description="发言者：candidate 或 interviewer",
    )
    content: str = Field(
        ..., description="回答或追问的文本内容"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="创建时间"
    )


# =============================================================================
# 证据
# =============================================================================


class Evidence(BaseModel):
    """
    面试中收集的证据条目。

    每个证据都可以追溯到：
    JD requirement → resume claim → interview question → answer turn → follow-up answer
    """

    evidence_id: str = Field(
        default_factory=lambda: new_id("ev"),
        description="证据唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_id: str = Field(
        ..., description="关联的 attempt ID"
    )
    question_id: str | None = Field(
        default=None, description="关联的问题 ID"
    )
    dimension: str = Field(
        ...,
        description="评估维度：technical_depth / project_authenticity / jd_fit / engineering_judgment / problem_analysis / communication / risk",
    )
    polarity: EvidencePolarity = Field(
        ..., description="证据倾向"
    )
    summary: str = Field(
        ..., description="证据摘要，一句话描述该证据的含义"
    )
    quote: str | None = Field(
        default=None,
        description="候选人回答原文引用，用于报告中的证据追溯",
    )
    source_turn_id: str | None = Field(
        default=None,
        description="证据来源的 turn_id，用于回溯到具体回答",
    )
    confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="LLM 对该证据可靠性的置信度",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="证据创建时间"
    )


# =============================================================================
# 评估报告
# =============================================================================


class DimensionScore(BaseModel):
    """
    单个评估维度的得分。

    每个分数必须引用 evidence_id 列表，
    确保"先证据，后结论"原则。
    """

    dimension: str = Field(
        ..., description="评估维度名称"
    )
    score: float = Field(
        ...,
        ge=0.0,
        le=10.0,
        description="维度得分，0-10",
    )
    weight: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="该维度在总分中的权重",
    )
    evidence_ids: list[str] = Field(
        default_factory=list,
        description="支撑此分数的证据 ID 列表",
    )
    reasoning: str = Field(
        default="", description="评分理由，引用关键证据"
    )


class TrackScore(BaseModel):
    """单个 AssessmentTrack 的得分。"""

    track_id: str = Field(..., description="Track 标识")
    track_name: str = Field(..., description="Track 名称")
    score: float = Field(
        ...,
        ge=0.0,
        le=10.0,
        description="Track 得分",
    )
    evidence_ids: list[str] = Field(
        default_factory=list,
        description="支撑此 Track 得分的证据 ID",
    )
    summary: str = Field(default="", description="Track 表现总结")


class EvaluationRiskFlag(BaseModel):
    """评估报告中的风险标记。"""

    flag_id: str = Field(
        default_factory=lambda: new_id("erf"),
        description="风险标记 ID",
    )
    risk_type: str = Field(
        ...,
        description="风险类型：project_authenticity / skill_gap / contradiction / over_claim",
    )
    description: str = Field(
        ..., description="风险描述"
    )
    severity: str = Field(
        default="medium",
        description="严重程度：low / medium / high / critical",
    )
    related_evidence_ids: list[str] = Field(
        default_factory=list,
        description="关联的证据 ID",
    )
    impact_on_recommendation: str = Field(
        default="none",
        description="对推荐结论的影响：none / downgrade_one / downgrade_two",
    )


class EvaluationReport(BaseModel):
    """
    评估报告。

    所有评分和结论都在此结构化对象中。
    前端报告页面基于此对象渲染。
    """

    report_id: str = Field(
        default_factory=lambda: new_id("rep"),
        description="报告唯一 ID",
    )
    workspace_id: str = Field(..., description="所属 workspace ID")
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_id: str = Field(
        ..., description="关联的 attempt ID"
    )
    candidate_profile_id: str = Field(
        ..., description="关联的候选人画像 ID"
    )
    overall_score: float = Field(
        ...,
        ge=0.0,
        le=10.0,
        description="总分，由各维度加权求和得到",
    )
    recommendation: Recommendation = Field(
        ..., description="推荐结论"
    )
    dimension_scores: list[DimensionScore] = Field(
        default_factory=list, description="六维评分详情"
    )
    track_scores: list[TrackScore] = Field(
        default_factory=list, description="各 Track 得分"
    )
    strengths: list[str] = Field(
        default_factory=list, description="候选人优势列表"
    )
    weaknesses: list[str] = Field(
        default_factory=list, description="候选人短板列表"
    )
    risk_flags: list[EvaluationRiskFlag] = Field(
        default_factory=list, description="风险标记列表"
    )
    jd_fit_summary: str = Field(
        default="",
        description="岗位匹配度总结，说明候选人与 JD 的匹配程度",
    )
    ended_early: bool = Field(
        default=False,
        description="是否由候选人提前结束面试",
    )
    evidence_ids: list[str] = Field(
        default_factory=list,
        description="报告中引用的所有 evidence ID",
    )
    generated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="报告生成时间"
    )

    def compute_overall_score(self) -> float:
        """
        根据 dimension_scores 重新计算总分。

        总分 = Σ(score × weight)

        Returns:
            加权总分，0-10。
        """
        if not self.dimension_scores:
            return 0.0
        total = sum(ds.score * ds.weight for ds in self.dimension_scores)
        return round(total, 1)

    def map_recommendation(self) -> Recommendation:
        """
        根据总分映射推荐结论。

        映射规则：
        - 8.5 - 10.0 → strong_recommend
        - 7.0 - 8.4  → recommend
        - 5.5 - 6.9  → hold
        - 0.0 - 5.4  → not_recommend

        Returns:
            推荐结论枚举值。
        """
        if self.overall_score >= 8.5:
            return Recommendation.STRONG_RECOMMEND
        elif self.overall_score >= 7.0:
            return Recommendation.RECOMMEND
        elif self.overall_score >= 5.5:
            return Recommendation.HOLD
        else:
            return Recommendation.NOT_RECOMMEND


# =============================================================================
# 候选人长期画像
# =============================================================================


class CandidateProfile(BaseModel):
    """
    候选人长期画像。

    跨多次面试存在，可以被系统更新，也可以被管理员修改。
    后续面试只读取画像摘要和相关 memory item，不加载全部历史。
    """

    candidate_profile_id: str = Field(
        default_factory=lambda: new_id("cp"),
        description="候选人画像唯一 ID",
    )
    workspace_id: str = Field(
        ..., description="所属 workspace ID"
    )
    display_name: str | None = Field(
        default=None, description="候选人显示名称"
    )
    primary_email: str | None = Field(
        default=None, description="主要邮箱"
    )
    primary_phone: str | None = Field(
        default=None, description="主要电话号码"
    )
    identity_hash: str | None = Field(
        default=None,
        description="身份去重哈希：由邮箱或手机号归一化后哈希生成",
    )
    current_summary: str = Field(
        default="",
        description="供 PlannerCouncil 使用的短摘要，不是完整历史",
    )
    ability_snapshot: dict[str, float] = Field(
        default_factory=dict,
        description="长期能力快照，例如 {'system_design': 7.2, 'communication': 8.0}",
    )
    tags: list[str] = Field(
        default_factory=list,
        description="标签列表，例如 ['后端', '强沟通']",
    )
    risk_flags: list[str] = Field(
        default_factory=list,
        description="长期风险标记",
    )
    memory_item_ids: list[str] = Field(
        default_factory=list,
        description="关联的 CandidateMemoryItem ID 列表",
    )
    interview_count: int = Field(
        default=0, ge=0, description="累计面试次数"
    )
    last_interview_at: datetime | None = Field(
        default=None, description="最近一次面试时间"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="创建时间"
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="最后更新时间"
    )


class CandidateMemoryItem(BaseModel):
    """
    候选人的一条长期记忆。

    memory_type 区分记忆类型，source 区分来源。
    风险类记忆必须保留来源引用。
    """

    memory_id: str = Field(
        default_factory=lambda: new_id("mem"),
        description="记忆唯一 ID",
    )
    workspace_id: str = Field(
        ..., description="所属 workspace ID"
    )
    candidate_profile_id: str = Field(
        ..., description="所属候选人画像 ID"
    )
    memory_type: MemoryType = Field(
        ..., description="记忆类型"
    )
    content: str = Field(
        ..., description="记忆内容"
    )
    source: MemorySource = Field(
        ..., description="记忆来源"
    )
    source_ref: str | None = Field(
        default=None,
        description="来源引用：report_id / evidence_id / admin_user_id",
    )
    confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="此记忆的置信度，system_generated 的一般 <1.0",
    )
    status: MemoryStatus = Field(
        default=MemoryStatus.ACTIVE,
        description="记忆状态",
    )
    created_by: str = Field(
        default="system",
        description="创建者标识：system 或 user_id",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="创建时间"
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="最后更新时间"
    )


class CandidateProfileRevision(BaseModel):
    """
    候选人画像的修订记录。

    所有手动修改和系统合并都必须记录 revision。
    """

    revision_id: str = Field(
        default_factory=lambda: new_id("rev"),
        description="修订记录唯一 ID",
    )
    workspace_id: str = Field(
        ..., description="所属 workspace ID"
    )
    candidate_profile_id: str = Field(
        ..., description="关联的候选人画像 ID"
    )
    target_type: str = Field(
        ...,
        description="修改目标类型：profile / memory_item / ability_snapshot",
    )
    target_id: str = Field(
        ...,
        description="修改目标 ID（profile_id 或 memory_id）",
    )
    before_json: dict[str, object] | None = Field(
        default=None,
        description="修改前的内容快照",
    )
    after_json: dict[str, object] = Field(
        ..., description="修改后的内容"
    )
    edited_by: str = Field(
        ..., description="修改者：system 或 user_id"
    )
    edit_reason: str | None = Field(
        default=None, description="修改原因"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="修改时间"
    )


class ProfileUpdateSuggestion(BaseModel):
    """
    面试完成后系统生成的画像更新建议。

    管理员可以直接应用，也可以修改或拒绝。
    """

    suggestion_id: str = Field(
        default_factory=lambda: new_id("sug"),
        description="建议唯一 ID",
    )
    workspace_id: str = Field(
        ..., description="所属 workspace ID"
    )
    candidate_profile_id: str = Field(
        ..., description="关联的候选人画像 ID"
    )
    interview_id: str = Field(
        ..., description="来源面试 ID"
    )
    attempt_id: str = Field(
        ..., description="来源 attempt ID"
    )
    report_id: str = Field(
        ..., description="来源报告 ID"
    )
    suggested_memory_items: list[CandidateMemoryItem] = Field(
        default_factory=list,
        description="建议新增的长期记忆条目",
    )
    suggested_ability_delta: dict[str, float] = Field(
        default_factory=dict,
        description="建议的能力快照更新，例如 {'system_design': +0.3}",
    )
    rationale: str = Field(
        default="",
        description="建议理由，引用证据",
    )
    status: SuggestionStatus = Field(
        default=SuggestionStatus.PENDING,
        description="建议状态",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="创建时间"
    )


# =============================================================================
# AgentCouncil / ContextPacket / CaseFile
# =============================================================================


class AgentFinding(BaseModel):
    """
    子 Agent 写入 CaseFile 的结构化发现。

    子 Agent 只能输出 AgentFinding、Evidence 或 Council 私有中间结果，
    不能直接修改 InterviewSession 状态，不能直接读写数据库。
    """

    finding_id: str = Field(
        default_factory=lambda: new_id("fn"),
        description="发现唯一 ID",
    )
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_id: str = Field(
        ..., description="关联的 attempt ID"
    )
    source_agent: str = Field(
        ..., description="产生此发现的 Agent 名称"
    )
    finding_type: FindingType = Field(
        ..., description="发现类型"
    )
    summary: str = Field(
        ..., description="发现摘要"
    )
    refs: list[str] = Field(
        default_factory=list,
        description="引用的 ID 列表（evidence_id / turn_id / claim_id / requirement_id 等）",
    )
    confidence: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="置信度",
    )
    payload: dict[str, object] = Field(
        default_factory=dict,
        description="发现的结构化内容",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="创建时间"
    )


class ContextPacket(BaseModel):
    """
    Harness 发给某个 Agent 的最小上下文包。

    payload 只能包含当前任务需要的结构化对象或片段，
    不能直接塞入全量 PDF 文本和完整面试记录。
    """

    packet_id: str = Field(
        default_factory=lambda: new_id("pkt"),
        description="上下文包唯一 ID",
    )
    workspace_id: str = Field(
        ..., description="所属 workspace ID"
    )
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_id: str = Field(
        ..., description="关联的 attempt ID"
    )
    target_agent: str = Field(
        ..., description="目标 Agent 名称"
    )
    task_type: str = Field(
        ...,
        description="任务类型：planning / answer_analysis / evaluation",
    )
    payload: dict[str, object] = Field(
        default_factory=dict,
        description="当前任务需要的结构化上下文",
    )
    allowed_refs: list[str] = Field(
        default_factory=list,
        description="允许此 Agent 引用的 ID 列表，超出范围的引用被拒绝",
    )
    token_budget: int = Field(
        default=8000,
        description="token 预算上限",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="创建时间"
    )


class CouncilResult(BaseModel):
    """
    每个 AgentCouncil 对外的唯一结构化输出。

    Council 内部可以并行或串行调用多个子 Agent，
    但对外只返回一个 CouncilResult。
    """

    council_name: CouncilName = Field(
        ..., description="Council 名称"
    )
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_id: str = Field(
        ..., description="关联的 attempt ID"
    )
    status: Literal["success", "partial", "failed"] = Field(
        default="success",
        description="Council 执行结果：success / partial / failed",
    )
    finding_ids: list[str] = Field(
        default_factory=list,
        description="本次 Council 运行产生的 AgentFinding ID",
    )
    evidence_ids: list[str] = Field(
        default_factory=list,
        description="本次 Council 运行收集的 Evidence ID",
    )
    output: dict[str, object] = Field(
        default_factory=dict,
        description="Council 的结构化输出",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="运行过程中的警告信息",
    )


class InterviewCaseFile(BaseModel):
    """
    多智能体协作的共享黑板。

    不替代数据库，而是当前面试的结构化工作视图。
    Agent 输入 ContextPacket，输出 AgentFinding，
    所有 finding 写入 CaseFile，下一个 Agent 只读相关 finding。
    """

    workspace_id: str = Field(
        ..., description="所属 workspace ID"
    )
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_id: str = Field(
        ..., description="关联的 attempt ID"
    )
    candidate_profile_id: str | None = Field(
        default=None, description="候选人画像 ID"
    )
    resume_profile_id: str = Field(
        ..., description="简历画像 ID"
    )
    jd_profile_id: str = Field(
        ..., description="JD 画像 ID"
    )
    match_id: str | None = Field(
        default=None, description="JD/简历匹配分析 ID"
    )
    plan_id: str | None = Field(
        default=None, description="面试计划 ID"
    )
    finding_ids: list[str] = Field(
        default_factory=list,
        description="所有 AgentFinding ID 列表",
    )
    evidence_ids: list[str] = Field(
        default_factory=list,
        description="所有 Evidence ID 列表",
    )
    risk_flag_ids: list[str] = Field(
        default_factory=list,
        description="所有风险标记 ID 列表",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="最后更新时间"
    )


# =============================================================================
# KnowledgeProvider 相关
# =============================================================================


class KnowledgeRequest(BaseModel):
    """KnowledgeProvider 查询请求。"""

    purpose: KnowledgePurpose = Field(
        ..., description="查询目的"
    )
    jd_profile: JDProfile | None = Field(
        default=None, description="JD 画像，用于领域知识检索"
    )
    resume_profile: ResumeProfile | None = Field(
        default=None, description="简历画像"
    )
    match: CandidateJDMatch | None = Field(
        default=None, description="JD/简历匹配结果"
    )
    current_question: InterviewQuestion | None = Field(
        default=None, description="当前面试问题"
    )
    candidate_answer: str | None = Field(
        default=None, description="候选人当前回答"
    )
    ability_points: list[str] = Field(
        default_factory=list, description="需要知识的能力点列表"
    )
    limit: int = Field(
        default=5, ge=1, le=20, description="返回结果数量上限"
    )


class KnowledgeItem(BaseModel):
    """单条知识条目。"""

    item_id: str = Field(
        default_factory=lambda: new_id("ki"),
        description="知识条目 ID",
    )
    title: str = Field(..., description="知识标题")
    content: str = Field(..., description="知识内容")
    item_type: str = Field(
        default="text", description="知识类型：text / code / link"
    )
    metadata: dict[str, object] = Field(
        default_factory=dict, description="元数据"
    )
    score: float | None = Field(
        default=None, description="向量检索相似度得分"
    )


class KnowledgeContext(BaseModel):
    """KnowledgeProvider 返回的知识上下文。"""

    available: bool = Field(
        default=False,
        description="是否有可用知识，NoopKnowledgeProvider 永远返回 False",
    )
    source: str = Field(
        default="none",
        description="知识来源标识：none / vector_db / custom",
    )
    items: list[KnowledgeItem] = Field(
        default_factory=list, description="知识条目列表"
    )


# =============================================================================
# Agent 事件
# =============================================================================


class AgentEvent(BaseModel):
    """
    审计与回放用的事件记录。

    所有关键动作都写入 agent_events 表。
    不记录明文 API Key、完整 PDF 原文、完整 prompt。
    """

    event_id: str = Field(
        default_factory=lambda: new_id("evt"),
        description="事件唯一 ID",
    )
    workspace_id: str = Field(
        ..., description="所属 workspace ID"
    )
    interview_id: str = Field(
        ..., description="关联的面试 ID"
    )
    attempt_id: str | None = Field(
        default=None, description="关联的 attempt ID"
    )
    event_type: str = Field(
        ..., description="事件类型，见 EventType 枚举"
    )
    actor: str = Field(
        default="system",
        description="事件触发者：agent 名称 / user_id / system",
    )
    payload_json: dict[str, object] = Field(
        default_factory=dict,
        description="事件详情 JSON，不包含敏感信息",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC), description="事件时间"
    )


# =============================================================================
# API Schema: 候选人恢复接口响应
# =============================================================================


class ReentryInfo(BaseModel):
    """
    候选人重新进入面试时返回的状态聚合。

    聚合了三层状态（session + attempt + task），
    前端据此展示恢复选择页。
    """

    interview_id: str = Field(
        ..., description="面试 ID"
    )
    attempt_id: str = Field(
        ..., description="当前 active attempt ID"
    )
    session_status: SessionStatus = Field(
        ..., description="session 级状态"
    )
    attempt_status: AttemptStatus = Field(
        ..., description="attempt 级状态"
    )
    task_status: TaskStatus = Field(
        ..., description="task 级状态"
    )
    reentry_mode: Literal["prepare", "start", "choose", "completed", "blocked"] = Field(
        default="choose",
        description="重新进入模式",
    )
    current_question: dict[str, Any] = Field(
        default_factory=dict,
        description="当前问题（候选人可见字段）",
    )
    current_follow_up: dict[str, Any] | None = Field(
        default=None,
        description="当前追问内容",
    )
    answered_questions: list[dict[str, Any]] = Field(
        default_factory=list,
        description="已回答的问题摘要列表",
    )
    remaining_seconds: int = Field(
        default=0, description="剩余面试时间（秒）"
    )
    can_continue: bool = Field(
        default=True, description="是否可以继续当前 attempt"
    )
    can_restart: bool = Field(
        default=True, description="是否可以重开新 attempt"
    )
    restart_policy: dict[str, Any] = Field(
        default_factory=dict,
        description="重开策略：max_attempts / used_attempts / restart_reuses_plan",
    )


# =============================================================================
# 摘要对象（用于上下文裁剪）
# =============================================================================


class ResumeProfileSummary(BaseModel):
    """简历画像摘要，供 PlannerCouncil 和上下文裁剪使用。"""

    profile_id: str = Field(..., description="简历画像 ID")
    candidate_name: str | None = Field(default=None, description="候选人姓名")
    total_experience_years: int = Field(
        default=0, description="总工作年限"
    )
    top_skills: list[str] = Field(
        default_factory=list, description="核心技能（最多 5 个）"
    )
    key_projects: list[str] = Field(
        default_factory=list, description="高价值项目名称（最多 3 个）"
    )
    education_summary: str = Field(
        default="", description="教育背景摘要"
    )
    risk_flags: list[str] = Field(
        default_factory=list, description="简历风险标记摘要"
    )


class InterviewPlanSummary(BaseModel):
    """面试计划摘要，供 EvaluatorCouncil 使用。"""

    plan_id: str = Field(..., description="面试计划 ID")
    track_names: list[str] = Field(
        default_factory=list, description="使用的 Track 名称"
    )
    question_count: int = Field(
        default=0, description="总问题数"
    )
    covered_jd_requirements: list[str] = Field(
        default_factory=list, description="被覆盖的 JD 要求 ID"
    )
    covered_claims: list[str] = Field(
        default_factory=list, description="被引用的简历声明 ID"
    )


class AnswerSnippet(BaseModel):
    """
    候选人回答片段，供 EvaluatorCouncil 使用。

    不把完整问答传给每个子 Agent，只传关键片段。
    """

    turn_id: str = Field(..., description="回答 turn ID")
    question_id: str = Field(..., description="关联的问题 ID")
    speaker: str = Field(..., description="发言者")
    content_preview: str = Field(
        ...,
        description="回答内容的前 N 个字符，完整内容通过 turn_id 查询",
    )
    key_points: list[str] = Field(
        default_factory=list,
        description="LLM 提取的回答关键点",
    )
    is_follow_up: bool = Field(
        default=False, description="是否为追问回答"
    )


class EvidenceIndex(BaseModel):
    """证据索引，供 EvaluatorCouncil 使用。"""

    total_count: int = Field(
        default=0, description="证据总数"
    )
    by_dimension: dict[str, int] = Field(
        default_factory=dict,
        description="按维度分组的证据数量",
    )
    by_polarity: dict[str, int] = Field(
        default_factory=dict,
        description="按倾向分组的证据数量",
    )
    risk_evidence_ids: list[str] = Field(
        default_factory=list, description="风险类证据 ID"
    )
    top_evidence_ids: list[str] = Field(
        default_factory=list, description="高分证据 ID"
    )
