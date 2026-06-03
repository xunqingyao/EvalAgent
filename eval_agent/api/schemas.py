"""
API 层 Pydantic Schemas。

定义请求/响应的数据结构，与 Domain 层模型分离：
- Domain 模型用于内部业务逻辑和持久化
- API Schema 用于 HTTP 请求验证和响应格式化
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# =============================================================================
# Workspace
# =============================================================================


class CreateWorkspaceRequest(BaseModel):
    """创建 workspace 请求体。"""

    name: str = Field(..., min_length=1, max_length=100, description="workspace 名称")
    owner_user_id: str = Field(..., description="所有者用户 ID")
    plan: str = Field(default="personal", description="套餐级别")
    public_base_url: str = Field(default="", description="候选人链接域名")


class WorkspaceResponse(BaseModel):
    """Workspace 详情响应。"""

    workspace_id: str
    name: str
    owner_user_id: str
    deployment_mode: str
    plan: str
    public_base_url: str
    allow_user_model_config: bool
    allow_platform_model_config: bool
    created_at: datetime


# =============================================================================
# Model Config（模型配置）
# =============================================================================


class ValidateModelConfigRequest(BaseModel):
    """验证模型配置请求体。"""

    base_url: str = Field(..., description="OpenAI-compatible API base URL")
    api_key: str = Field(..., description="API Key（仅本次请求使用）")
    model: str = Field(..., description="模型名称")


class ValidateModelConfigResponse(BaseModel):
    """验证模型配置响应体。"""

    valid: bool
    provider_type: str = "openai_compatible"
    model: str = ""
    latency_ms: int = 0
    error_message: str | None = None


class ModelConfigSummary(BaseModel):
    """模型配置摘要（不含密钥）。"""

    model_config_id: str
    display_name: str | None
    provider_type: str
    config_source: str
    base_url: str
    model: str
    api_key_masked: str
    status: str
    last_validated_at: datetime | None


# =============================================================================
# Interview（面试）
# =============================================================================


class CreateInterviewRequest(BaseModel):
    """创建面试请求体。"""

    jd_text: str = Field(..., min_length=10, description="JD 原始文本")
    position_title: str = Field(..., min_length=1, description="岗位名称")
    duration_minutes: int = Field(default=45, ge=10, le=180, description="面试时长（分钟）")
    target_seniority: str | None = Field(default=None, description="岗位级别")
    model_base_url: str = Field(..., description="模型 API base URL")
    model_api_key: str = Field(..., description="模型 API Key")
    model_name: str = Field(..., description="模型名称")
    model_display_name: str | None = Field(default=None, description="模型配置显示名称")


class CreateInterviewResponse(BaseModel):
    """创建面试响应体。"""

    interview_id: str
    attempt_id: str
    task_id: str
    session_status: str
    attempt_status: str
    task_status: str
    candidate_link: str
    model_config_summary: ModelConfigSummary
    plan_summary: dict[str, Any] = Field(default_factory=dict)


class InterviewListItem(BaseModel):
    """面试列表项。"""

    interview_id: str
    position_title: str
    candidate_name: str | None
    status: str
    duration_minutes: int
    created_at: datetime


class ListInterviewsResponse(BaseModel):
    """面试列表响应。"""

    items: list[InterviewListItem]
    total: int


# =============================================================================
# Candidate（候选人端）
# =============================================================================


class ReentryResponse(BaseModel):
    """候选人重新进入响应。"""

    interview_id: str
    attempt_id: str
    session_status: str
    attempt_status: str
    task_status: str
    reentry_mode: str = "choose"
    current_question: dict[str, Any] = Field(default_factory=dict)
    current_follow_up: dict[str, Any] | None = None
    answered_questions: list[dict[str, Any]] = Field(default_factory=list)
    remaining_seconds: int = 0
    can_continue: bool = True
    can_restart: bool = True
    restart_policy: dict[str, Any] = Field(default_factory=dict)


class SubmitAnswerRequest(BaseModel):
    """提交回答请求体。"""

    question_id: str = Field(..., description="问题 ID")
    answer: str = Field(..., min_length=1, description="回答文本")


class SubmitAnswerResponse(BaseModel):
    """提交回答响应体。"""

    accepted: bool
    next_action: str  # "follow_up" | "next_question" | "finished"
    follow_up: dict[str, Any] | None = None


# =============================================================================
# Task（任务管理）
# =============================================================================


class TaskStatusResponse(BaseModel):
    """Task 状态响应。"""

    task_id: str
    attempt_id: str
    task_status: str
    current_step: str
    progress: float
    failed_step_id: str | None
    error_code: str | None
    error_message: str | None
    retry_count: int
    max_retries: int
    last_error_at: datetime | None


class TaskFailureItem(BaseModel):
    """Task 失败记录项。"""

    failure_id: str
    task_id: str
    step_id: str | None
    step_type: str | None
    error_code: str
    error_category: str
    user_message: str
    retryable: bool
    recover_action: str | None
    created_at: datetime
    resolved_at: datetime | None


class RetryStepRequest(BaseModel):
    """重试 step 请求体。"""

    reason: str = Field(default="", description="重试原因")


class IgnoreFailureRequest(BaseModel):
    """忽略非关键失败请求体。"""

    reason: str = Field(default="", description="忽略原因")


# =============================================================================
# Candidate Profile（候选人画像）
# =============================================================================


class CandidateProfileResponse(BaseModel):
    """候选人画像响应。"""

    candidate_profile_id: str
    workspace_id: str
    display_name: str | None
    primary_email: str | None
    current_summary: str
    ability_snapshot: dict[str, float]
    tags: list[str]
    risk_flags: list[str]
    interview_count: int
    last_interview_at: datetime | None
    created_at: datetime


class UpdateCandidateProfileRequest(BaseModel):
    """更新候选人画像请求体。"""

    display_name: str | None = None
    tags: list[str] | None = None
    risk_flags: list[str] | None = None
    edit_reason: str = Field(default="", description="编辑原因")


class AddMemoryRequest(BaseModel):
    """新增长期记忆请求。"""

    memory_type: str = Field(..., description="记忆类型")
    content: str = Field(..., description="记忆内容")
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    edit_reason: str = Field(default="")


class UpdateMemoryRequest(BaseModel):
    """修改长期记忆请求。"""

    content: str | None = None
    status: str | None = None
    edit_reason: str = Field(default="")


class ArchiveMemoryRequest(BaseModel):
    """归档长期记忆请求。"""

    reason: str = Field(default="")


# =============================================================================
# Report（报告）
# =============================================================================


class ReportResponse(BaseModel):
    """评估报告响应。"""

    report_id: str
    interview_id: str
    attempt_id: str
    overall_score: float
    recommendation: str
    dimension_scores: list[dict[str, Any]]
    strengths: list[str]
    weaknesses: list[str]
    risk_flags: list[dict[str, Any]]
    jd_fit_summary: str
    ended_early: bool
    generated_at: datetime


# =============================================================================
# 通用
# =============================================================================


class ErrorResponse(BaseModel):
    """通用错误响应体。"""

    detail: str
    error_code: str | None = None
    recover_action: str | None = None


class HealthResponse(BaseModel):
    """健康检查响应。"""

    status: str = "ok"
    app_env: str = ""
    deployment_mode: str = ""
    database: str = "unknown"
    redis: str = "unknown"
