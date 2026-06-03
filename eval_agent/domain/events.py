"""
EvalAgent 领域事件定义。

每个事件对应 agent_events 表中的一条记录。
事件是审计和回放的基础，所有关键动作都必须写入事件。

事件数据结构包含：
- event_type: 事件类型（与 EventType 枚举对应）
- actor: 触发者
- payload: 事件负载，不包含敏感信息（无 API Key、无完整 PDF、无完整 prompt）
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from eval_agent.domain.enums import (
    ErrorCode,
    ErrorCategory,
    EventType,
    SessionStatus,
    AttemptStatus,
    TaskStatus,
)


# =============================================================================
# 基础事件
# =============================================================================


@dataclass(slots=True)
class BaseEvent:
    """
    所有事件的基类。

    Attributes:
        event_id: 事件唯一 ID。
        workspace_id: 归属 workspace。
        interview_id: 关联面试 ID。
        attempt_id: 关联 attempt ID（可选）。
        event_type: 事件类型枚举值。
        actor: 事件触发者。
        payload: 事件负载（不含敏感数据）。
        created_at: 事件时间戳。
    """

    event_id: str
    workspace_id: str
    interview_id: str
    attempt_id: str | None
    event_type: EventType
    actor: str
    payload: dict[str, object] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_dict(self) -> dict[str, Any]:
        """
        转为字典，适合序列化到数据库或日志。

        Returns:
            包含所有事件字段的字典。
        """
        return {
            "event_id": self.event_id,
            "workspace_id": self.workspace_id,
            "interview_id": self.interview_id,
            "attempt_id": self.attempt_id,
            "event_type": self.event_type.value,
            "actor": self.actor,
            "payload": self.payload,
            "created_at": self.created_at.isoformat(),
        }


# =============================================================================
# 事件工厂函数
# 每个关键动作对应一个工厂，确保事件结构一致
# =============================================================================


def model_config_validated(
    *,
    event_id: str,
    workspace_id: str,
    config_id: str,
    valid: bool,
    model: str,
    latency_ms: int,
    error_message: str | None = None,
) -> BaseEvent:
    """模型配置验证完成事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id="",  # 此事件发生在面试创建前，无 interview_id
        attempt_id=None,
        event_type=EventType.MODEL_CONFIG_VALIDATED,
        actor="system",
        payload={
            "model_config_id": config_id,
            "valid": valid,
            "model": model,
            "latency_ms": latency_ms,
            "error_message": error_message or "",
        },
    )


def model_config_created(
    *,
    event_id: str,
    workspace_id: str,
    config_id: str,
    owner_user_id: str,
    config_source: str,
    model: str,
) -> BaseEvent:
    """模型配置创建事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id="",
        attempt_id=None,
        event_type=EventType.MODEL_CONFIG_CREATED,
        actor=owner_user_id,
        payload={
            "model_config_id": config_id,
            "config_source": config_source,
            "model": model,
            # 不记录 API Key 和 base_url
        },
    )


# =============================================================================
# Task 事件
# task 的每一步开始、成功、失败都写事件
# =============================================================================


def task_created(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    task_id: str,
) -> BaseEvent:
    """task 创建事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.TASK_CREATED,
        actor="system",
        payload={"task_id": task_id},
    )


def task_step_started(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    task_id: str,
    step_id: str,
    step_type: str,
) -> BaseEvent:
    """task step 开始执行事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.TASK_STEP_STARTED,
        actor="system",
        payload={
            "task_id": task_id,
            "step_id": step_id,
            "step_type": step_type,
        },
    )


def task_step_completed(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    task_id: str,
    step_id: str,
    step_type: str,
    output_ref: str | None = None,
    elapsed_ms: int = 0,
) -> BaseEvent:
    """task step 完成事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.TASK_STEP_COMPLETED,
        actor="system",
        payload={
            "task_id": task_id,
            "step_id": step_id,
            "step_type": step_type,
            "output_ref": output_ref or "",
            "elapsed_ms": elapsed_ms,
        },
    )


def task_step_failed(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    task_id: str,
    step_id: str | None,
    step_type: str | None,
    failure_id: str,
    error_code: str,
    error_category: str,
    retryable: bool,
    task_status_before: str,
    task_status_after: str,
) -> BaseEvent:
    """task step 失败事件（包含新增的 failure record 引用）。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.TASK_STEP_FAILED,
        actor="system",
        payload={
            "task_id": task_id,
            "step_id": step_id or "",
            "step_type": step_type or "",
            "failure_id": failure_id,
            "error_code": error_code,
            "error_category": error_category,
            "retryable": retryable,
            "task_status_before": task_status_before,
            "task_status_after": task_status_after,
        },
    )


def task_failed(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    task_id: str,
    error_code: str,
) -> BaseEvent:
    """task 进入 FAILED 状态事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.TASK_FAILED,
        actor="system",
        payload={"task_id": task_id, "error_code": error_code},
    )


def task_partial_failed(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    task_id: str,
    error_code: str,
) -> BaseEvent:
    """task 进入 PARTIAL_FAILED 状态事件（非关键步骤失败）。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.TASK_PARTIAL_FAILED,
        actor="system",
        payload={"task_id": task_id, "error_code": error_code},
    )


def task_retry_started(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    task_id: str,
    step_id: str,
    step_type: str,
    requested_by: str,
) -> BaseEvent:
    """task step 重试开始事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.TASK_RETRY_STARTED,
        actor=requested_by,
        payload={
            "task_id": task_id,
            "step_id": step_id,
            "step_type": step_type,
            "requested_by": requested_by,
        },
    )


def task_retry_succeeded(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    task_id: str,
    step_id: str,
    step_type: str,
) -> BaseEvent:
    """task step 重试成功事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.TASK_RETRY_SUCCEEDED,
        actor="system",
        payload={
            "task_id": task_id,
            "step_id": step_id,
            "step_type": step_type,
        },
    )


def task_retry_failed(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    task_id: str,
    step_id: str,
    step_type: str,
    failure_id: str,
) -> BaseEvent:
    """task step 重试失败事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.TASK_RETRY_FAILED,
        actor="system",
        payload={
            "task_id": task_id,
            "step_id": step_id,
            "step_type": step_type,
            "failure_id": failure_id,
        },
    )


def task_failure_resolved(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    task_id: str,
    failure_id: str,
    resolution: str,
    resolved_by: str,
) -> BaseEvent:
    """task 失败被解决事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.TASK_FAILURE_RESOLVED,
        actor=resolved_by,
        payload={
            "task_id": task_id,
            "failure_id": failure_id,
            "resolution": resolution,
            "resolved_by": resolved_by,
        },
    )


# =============================================================================
# 简历与 JD 事件
# =============================================================================


def resume_uploaded(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    document_id: str,
    original_filename: str,
    file_size_bytes: int,
    sha256: str,
) -> BaseEvent:
    """PDF 简历上传成功事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=None,
        event_type=EventType.RESUME_UPLOADED,
        actor="admin",
        payload={
            "document_id": document_id,
            "original_filename": original_filename,
            "file_size_bytes": file_size_bytes,
            "sha256": sha256,
        },
    )


def pdf_text_extracted(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    document_id: str,
    page_count: int | None,
    text_length: int,
) -> BaseEvent:
    """PDF 文本提取成功事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=None,
        event_type=EventType.PDF_TEXT_EXTRACTED,
        actor="system",
        payload={
            "document_id": document_id,
            "page_count": page_count or 0,
            "text_length": text_length,
        },
    )


def resume_profile_extracted(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    profile_id: str,
    claims_count: int,
    risk_flags_count: int,
) -> BaseEvent:
    """简历结构化提取完成事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=None,
        event_type=EventType.RESUME_PROFILE_EXTRACTED,
        actor="ResumeExtractor",
        payload={
            "profile_id": profile_id,
            "claims_count": claims_count,
            "risk_flags_count": risk_flags_count,
        },
    )


def jd_profile_extracted(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    jd_profile_id: str,
    required_skills_count: int,
    position_title: str,
) -> BaseEvent:
    """JD 结构化提取完成事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=None,
        event_type=EventType.JD_PROFILE_EXTRACTED,
        actor="JDExtractor",
        payload={
            "jd_profile_id": jd_profile_id,
            "required_skills_count": required_skills_count,
            "position_title": position_title,
        },
    )


def candidate_jd_matched(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    match_id: str,
    matched_count: int,
    missing_count: int,
    uncertain_count: int,
) -> BaseEvent:
    """JD 与简历匹配分析完成事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=None,
        event_type=EventType.CANDIDATE_JD_MATCHED,
        actor="MatchAnalystAgent",
        payload={
            "match_id": match_id,
            "matched_count": matched_count,
            "missing_count": missing_count,
            "uncertain_count": uncertain_count,
        },
    )


# =============================================================================
# 面试计划事件
# =============================================================================


def planner_council_started(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    agent_count: int,
) -> BaseEvent:
    """PlannerCouncil 开始运行事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=None,
        event_type=EventType.PLANNER_COUNCIL_STARTED,
        actor="PlannerCouncil",
        payload={"agent_count": agent_count},
    )


def planner_council_completed(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    plan_id: str,
    question_count: int,
    track_count: int,
    elapsed_ms: int,
) -> BaseEvent:
    """PlannerCouncil 完成事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=None,
        event_type=EventType.PLANNER_COUNCIL_COMPLETED,
        actor="PlannerCouncil",
        payload={
            "plan_id": plan_id,
            "question_count": question_count,
            "track_count": track_count,
            "elapsed_ms": elapsed_ms,
        },
    )


def interview_planned(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    plan_id: str,
) -> BaseEvent:
    """面试计划已生成事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=None,
        event_type=EventType.INTERVIEW_PLANNED,
        actor="system",
        payload={"plan_id": plan_id},
    )


# =============================================================================
# 面试回答事件
# =============================================================================


def attempt_created(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    attempt_no: int,
) -> BaseEvent:
    """attempt 创建事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.ATTEMPT_CREATED,
        actor="system",
        payload={"attempt_id": attempt_id, "attempt_no": attempt_no},
    )


def interview_started(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    started_at: str,
) -> BaseEvent:
    """面试开始事件（候选人点击开始）。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.INTERVIEW_STARTED,
        actor="candidate",
        payload={"attempt_id": attempt_id, "started_at": started_at},
    )


def question_presented(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    question_id: str,
    question_index: int,
    total_questions: int,
) -> BaseEvent:
    """问题展示给候选人事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.QUESTION_PRESENTED,
        actor="system",
        payload={
            "question_id": question_id,
            "question_index": question_index,
            "total_questions": total_questions,
        },
    )


def answer_submitted(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    turn_id: str,
    question_id: str,
    is_follow_up: bool,
    content_length: int,
) -> BaseEvent:
    """候选人提交回答事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.ANSWER_SUBMITTED,
        actor="candidate",
        payload={
            "turn_id": turn_id,
            "question_id": question_id,
            "is_follow_up": is_follow_up,
            "content_length": content_length,
        },
    )


def draft_saved(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    question_id: str,
) -> BaseEvent:
    """草稿保存事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.DRAFT_SAVED,
        actor="candidate",
        payload={"question_id": question_id},
    )


# =============================================================================
# 暂停 / 继续 / 提前结束 / 重开 事件
# =============================================================================


def interview_paused(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    reason: str,
) -> BaseEvent:
    """面试暂停事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.INTERVIEW_PAUSED,
        actor="candidate",
        payload={"attempt_id": attempt_id, "reason": reason},
    )


def interview_continued(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
) -> BaseEvent:
    """面试继续事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.INTERVIEW_CONTINUED,
        actor="candidate",
        payload={"attempt_id": attempt_id},
    )


def interview_stopped_early(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    reason: str,
    answered_questions: int,
    total_questions: int,
) -> BaseEvent:
    """面试提前结束事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.INTERVIEW_STOPPED_EARLY,
        actor="candidate",
        payload={
            "attempt_id": attempt_id,
            "reason": reason,
            "answered_questions": answered_questions,
            "total_questions": total_questions,
        },
    )


def interview_restarted(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    old_attempt_id: str,
    new_attempt_id: str,
    attempt_no: int,
) -> BaseEvent:
    """面试重开事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=None,  # 跨 attempt 事件
        event_type=EventType.INTERVIEW_RESTARTED,
        actor="candidate",
        payload={
            "old_attempt_id": old_attempt_id,
            "new_attempt_id": new_attempt_id,
            "attempt_no": attempt_no,
        },
    )


def attempt_abandoned(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    reason: str,
) -> BaseEvent:
    """attempt 被废弃事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.ATTEMPT_ABANDONED,
        actor="system",
        payload={"attempt_id": attempt_id, "reason": reason},
    )


# =============================================================================
# InterviewerCouncil 事件
# =============================================================================


def interviewer_council_started(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    question_id: str,
) -> BaseEvent:
    """InterviewerCouncil 开始分析回答事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.INTERVIEWER_COUNCIL_STARTED,
        actor="InterviewerCouncil",
        payload={"question_id": question_id},
    )


def interviewer_council_completed(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    question_id: str,
    needs_follow_up: bool,
    evidence_count: int,
    elapsed_ms: int,
) -> BaseEvent:
    """InterviewerCouncil 完成分析事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.INTERVIEWER_COUNCIL_COMPLETED,
        actor="InterviewerCouncil",
        payload={
            "question_id": question_id,
            "needs_follow_up": needs_follow_up,
            "evidence_count": evidence_count,
            "elapsed_ms": elapsed_ms,
        },
    )


def follow_up_generated(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    question_id: str,
    trigger: str,
) -> BaseEvent:
    """追问生成事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.FOLLOW_UP_GENERATED,
        actor="LeadInterviewerAgent",
        payload={"question_id": question_id, "trigger": trigger},
    )


def evidence_collected(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    evidence_id: str,
    dimension: str,
    polarity: str,
) -> BaseEvent:
    """证据收集事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.EVIDENCE_COLLECTED,
        actor="EvidenceAgent",
        payload={
            "evidence_id": evidence_id,
            "dimension": dimension,
            "polarity": polarity,
        },
    )


# =============================================================================
# EvaluatorCouncil 事件
# =============================================================================


def evaluator_council_started(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    evidence_count: int,
) -> BaseEvent:
    """EvaluatorCouncil 开始评估事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.EVALUATOR_COUNCIL_STARTED,
        actor="EvaluatorCouncil",
        payload={"evidence_count": evidence_count},
    )


def evaluator_council_completed(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    overall_score: float,
    recommendation: str,
    elapsed_ms: int,
) -> BaseEvent:
    """EvaluatorCouncil 完成评估事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.EVALUATOR_COUNCIL_COMPLETED,
        actor="EvaluatorCouncil",
        payload={
            "overall_score": overall_score,
            "recommendation": recommendation,
            "elapsed_ms": elapsed_ms,
        },
    )


def evaluation_started(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
) -> BaseEvent:
    """评估开始事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.EVALUATION_STARTED,
        actor="system",
        payload={},
    )


def evaluation_completed(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    report_id: str,
) -> BaseEvent:
    """评估完成事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.EVALUATION_COMPLETED,
        actor="system",
        payload={"report_id": report_id},
    )


# =============================================================================
# 候选人画像事件
# =============================================================================


def profile_update_suggested(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    suggestion_id: str,
    candidate_profile_id: str,
    suggested_items_count: int,
) -> BaseEvent:
    """画像更新建议生成事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.PROFILE_UPDATE_SUGGESTED,
        actor="ProfileMemoryService",
        payload={
            "suggestion_id": suggestion_id,
            "candidate_profile_id": candidate_profile_id,
            "suggested_items_count": suggested_items_count,
        },
    )


def profile_memory_added(
    *,
    event_id: str,
    workspace_id: str,
    candidate_profile_id: str,
    memory_id: str,
    memory_type: str,
    source: str,
) -> BaseEvent:
    """候选人长期记忆新增事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id="",
        attempt_id=None,
        event_type=EventType.PROFILE_MEMORY_ADDED,
        actor="system",
        payload={
            "candidate_profile_id": candidate_profile_id,
            "memory_id": memory_id,
            "memory_type": memory_type,
            "source": source,
        },
    )


def profile_memory_updated(
    *,
    event_id: str,
    workspace_id: str,
    candidate_profile_id: str,
    memory_id: str,
    edited_by: str,
) -> BaseEvent:
    """候选人长期记忆修改事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id="",
        attempt_id=None,
        event_type=EventType.PROFILE_MEMORY_UPDATED,
        actor=edited_by,
        payload={
            "candidate_profile_id": candidate_profile_id,
            "memory_id": memory_id,
            "edited_by": edited_by,
        },
    )


def profile_memory_archived(
    *,
    event_id: str,
    workspace_id: str,
    candidate_profile_id: str,
    memory_id: str,
    reason: str,
) -> BaseEvent:
    """候选人长期记忆归档事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id="",
        attempt_id=None,
        event_type=EventType.PROFILE_MEMORY_ARCHIVED,
        actor="admin",
        payload={
            "candidate_profile_id": candidate_profile_id,
            "memory_id": memory_id,
            "reason": reason,
        },
    )


# =============================================================================
# 报告事件
# =============================================================================


def report_generated(
    *,
    event_id: str,
    workspace_id: str,
    interview_id: str,
    attempt_id: str,
    report_id: str,
    overall_score: float,
    recommendation: str,
    ended_early: bool,
) -> BaseEvent:
    """报告生成完成事件。"""
    return BaseEvent(
        event_id=event_id,
        workspace_id=workspace_id,
        interview_id=interview_id,
        attempt_id=attempt_id,
        event_type=EventType.REPORT_GENERATED,
        actor="ReportSynthesizerAgent",
        payload={
            "report_id": report_id,
            "overall_score": overall_score,
            "recommendation": recommendation,
            "ended_early": ended_early,
        },
    )
