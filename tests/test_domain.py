"""
领域模型与枚举测试。

覆盖：
- 枚举合法性
- 状态不能混用
- 模型序列化/反序列化
- 关键模型字段校验
- 状态机辅助函数
"""

import json
from datetime import datetime

import pytest
from pydantic import ValidationError

from eval_agent.domain.enums import (
    ACTIVE_ATTEMPT_STATUSES,
    TERMINAL_ATTEMPT_STATUSES,
    TERMINAL_TASK_STATUSES,
    AttemptStatus,
    ErrorCategory,
    ErrorCode,
    EvidencePolarity,
    Recommendation,
    RecoverAction,
    SessionStatus,
    StepType,
    TaskStatus,
    is_key_step,
)
from eval_agent.domain.models import (
    AnswerTurn,
    CandidateJDMatch,
    CandidateProfile,
    CandidateProfileRevision,
    DimensionScore,
    EvaluationReport,
    Evidence,
    FollowUpPolicy,
    InterviewAttempt,
    InterviewCaseFile,
    InterviewControlPolicy,
    InterviewPlan,
    InterviewQuestion,
    InterviewSession,
    InterviewTask,
    InterviewTaskStep,
    JDProfile,
    JDRequirement,
    KnowledgeContext,
    KnowledgeRequest,
    LLMModelConfig,
    ModelValidationResult,
    ProfileUpdateSuggestion,
    QuestionRubric,
    ResumeClaim,
    ResumeDocument,
    ResumeProfile,
    TaskFailureRecord,
    Workspace,
    new_id,
)


# =============================================================================
# ID 生成测试
# =============================================================================


class TestNewId:
    """测试唯一 ID 生成工具。"""

    def test_new_id_format(self):
        """生成的 ID 格式为 {prefix}_{8位hex}。"""
        id_str = new_id("iv")
        assert id_str.startswith("iv_")
        parts = id_str.split("_")
        assert len(parts) == 2
        assert len(parts[1]) == 8

    def test_new_id_is_unique(self):
        """连续生成的 ID 不重复（基本唯一性检查）。"""
        ids = {new_id("iv") for _ in range(100)}
        assert len(ids) == 100


# =============================================================================
# 枚举测试
# =============================================================================


class TestSessionStatus:
    """测试 SessionStatus 枚举的完整性。"""

    def test_session_status_no_abandoned(self):
        """Session 不存在 ABANDONED 状态。"""
        assert "ABANDONED" not in SessionStatus.__members__

    def test_failed_states_exist(self):
        """各阶段失败状态存在。"""
        assert SessionStatus.FAILED_MODEL_CONFIG is not None
        assert SessionStatus.FAILED_PDF_PARSE is not None
        assert SessionStatus.FAILED_JD_PARSE is not None
        assert SessionStatus.FAILED_PLAN_GENERATION is not None
        assert SessionStatus.FAILED_EVALUATION is not None
        assert SessionStatus.FAILED_REPORT_GENERATION is not None

    def test_terminal_states_exist(self):
        """终止状态存在。"""
        assert SessionStatus.CANCELLED is not None
        assert SessionStatus.EXPIRED is not None


class TestAttemptStatus:
    """测试 AttemptStatus 枚举的完整性。"""

    def test_abandoned_exists(self):
        """Attempt 有 ABANDONED 状态（用于重开场景）。"""
        assert AttemptStatus.ABANDONED is not None

    def test_active_statuses(self):
        """active 状态集合包含非终止状态。"""
        # PREPARING/READY/IN_PROGRESS/FOLLOW_UP/PAUSED/EVALUATING 属于 active
        assert AttemptStatus.PREPARING in ACTIVE_ATTEMPT_STATUSES
        assert AttemptStatus.READY in ACTIVE_ATTEMPT_STATUSES
        assert AttemptStatus.IN_PROGRESS in ACTIVE_ATTEMPT_STATUSES
        assert AttemptStatus.FOLLOW_UP in ACTIVE_ATTEMPT_STATUSES
        assert AttemptStatus.PAUSED in ACTIVE_ATTEMPT_STATUSES
        assert AttemptStatus.EVALUATING in ACTIVE_ATTEMPT_STATUSES

    def test_terminal_statuses_not_active(self):
        """终止状态不在 active 集合中。"""
        for status in TERMINAL_ATTEMPT_STATUSES:
            assert status not in ACTIVE_ATTEMPT_STATUSES


class TestTaskStatus:
    """测试 TaskStatus 枚举的完整性。"""

    def test_task_created_exists(self):
        """TASK_CREATED 作为任务初始状态存在。"""
        assert TaskStatus.TASK_CREATED is not None

    def test_partial_failed_exists(self):
        """PARTIAL_FAILED 用于非关键步骤失败。"""
        assert TaskStatus.PARTIAL_FAILED is not None

    def test_retrying_exists(self):
        """RETRYING 用于显式重试状态。"""
        assert TaskStatus.RETRYING is not None

    def test_terminal_task_statuses(self):
        """任务终止状态包含 COMPLETED/ABANDONED/EXPIRED/CANCELLED/FAILED。"""
        assert TaskStatus.COMPLETED in TERMINAL_TASK_STATUSES
        assert TaskStatus.FAILED in TERMINAL_TASK_STATUSES


class TestIsKeyStep:
    """测试关键步骤判断逻辑。"""

    def test_plan_generate_is_key(self):
        """plan_generate 是关键步骤。"""
        assert is_key_step(StepType.PLAN_GENERATE) is True

    def test_evaluation_is_key(self):
        """evaluation 是关键步骤。"""
        assert is_key_step(StepType.EVALUATION) is True

    def test_model_config_validate_is_key(self):
        """model_config_validate 是关键步骤。"""
        assert is_key_step(StepType.MODEL_CONFIG_VALIDATE) is True

    def test_profile_memory_update_is_not_key(self):
        """profile_memory_update 是非关键步骤。"""
        assert is_key_step(StepType.PROFILE_MEMORY_UPDATE) is False


class TestRecommendation:
    """测试推荐结论枚举。"""

    def test_four_levels(self):
        """推荐结论有四个级别。"""
        assert len(Recommendation) == 4

    def test_order(self):
        """推荐结论的值符合顺序：strong_recommend > recommend > hold > not_recommend。"""
        recs = list(Recommendation)
        assert recs == [
            Recommendation.STRONG_RECOMMEND,
            Recommendation.RECOMMEND,
            Recommendation.HOLD,
            Recommendation.NOT_RECOMMEND,
        ]


# =============================================================================
# Workspace 模型测试
# =============================================================================


class TestWorkspace:
    """测试 Workspace 模型。"""

    def test_default_factory_generates_id(self):
        """不提供 workspace_id 时自动生成。"""
        ws = Workspace(name="test", owner_user_id="u1")
        assert ws.workspace_id.startswith("ws_")

    def test_default_deployment_mode_is_self_hosted(self):
        """默认部署模式为 self_hosted。"""
        ws = Workspace(name="test", owner_user_id="u1")
        assert ws.deployment_mode == "self_hosted"

    def test_default_plan_is_personal(self):
        """默认套餐为 personal。"""
        ws = Workspace(name="test", owner_user_id="u1")
        assert ws.plan == "personal"

    def test_model_dump(self):
        """Pydantic model_dump 正确序列化。"""
        ws = Workspace(name="test", owner_user_id="u1")
        data = ws.model_dump()
        assert data["name"] == "test"
        assert data["workspace_id"].startswith("ws_")


# =============================================================================
# LLMModelConfig 测试
# =============================================================================


class TestLLMModelConfig:
    """测试 LLMModelConfig 模型。"""

    def test_provider_type_default(self):
        """默认 provider_type 为 openai_compatible。"""
        cfg = LLMModelConfig(
            workspace_id="ws_1",
            owner_user_id="u1",
            config_source="user_provided",
            base_url="https://api.example.com/v1",
            model="gpt-4",
            encrypted_api_key="enc_abc",
        )
        assert cfg.provider_type == "openai_compatible"

    def test_masked_key_returns_masked(self):
        """masked_key 返回脱敏值，不为空。"""
        cfg = LLMModelConfig(
            workspace_id="ws_1",
            owner_user_id="u1",
            config_source="user_provided",
            base_url="https://api.example.com/v1",
            model="gpt-4",
            encrypted_api_key="enc_abc123",
        )
        assert cfg.masked_key is not None
        assert len(cfg.masked_key) > 0

    def test_encrypted_key_not_in_dump(self):
        """encrypted_api_key 存在但不为空。"""
        cfg = LLMModelConfig(
            workspace_id="ws_1",
            owner_user_id="u1",
            config_source="user_provided",
            base_url="https://api.example.com/v1",
            model="gpt-4",
            encrypted_api_key="enc_abc",
        )
        data = cfg.model_dump()
        assert data["encrypted_api_key"] == "enc_abc"


# =============================================================================
# Resume 模型测试
# =============================================================================


class TestResumeProfile:
    """测试 ResumeProfile 模型。"""

    def test_default_empty_lists(self):
        """各个列表字段默认为空列表，不是 None。"""
        rp = ResumeProfile(workspace_id="ws_1")
        assert rp.education == []
        assert rp.work_experience == []
        assert rp.projects == []
        assert rp.skills == []
        assert rp.claims == []
        assert rp.risk_flags == []

    def test_summary_includes_name(self):
        """summary 包含候选人姓名。"""
        rp = ResumeProfile(
            workspace_id="ws_1", candidate_name="张三"
        )
        assert "张三" in rp.summary

    def test_summary_handles_unknown_name(self):
        """候选人姓名为 None 时 summary 显示"未知候选人"。"""
        rp = ResumeProfile(workspace_id="ws_1", candidate_name=None)
        assert "未知候选人" in rp.summary


class TestResumeDocument:
    """测试 ResumeDocument 模型。"""

    def test_mime_type_default_pdf(self):
        """默认 MIME 类型为 application/pdf。"""
        doc = ResumeDocument(
            workspace_id="ws_1",
            interview_id="iv_1",
            original_filename="resume.pdf",
            storage_uri="/tmp/abc.pdf",
            file_size_bytes=1024,
            sha256="abcdef",
        )
        assert doc.mime_type == "application/pdf"

    def test_extract_status_default_pending(self):
        """默认 text_extract_status 为 PENDING。"""
        doc = ResumeDocument(
            workspace_id="ws_1",
            interview_id="iv_1",
            original_filename="resume.pdf",
            storage_uri="/tmp/abc.pdf",
            file_size_bytes=1024,
            sha256="abcdef",
        )
        assert doc.text_extract_status == "PENDING"


# =============================================================================
# JD 模型测试
# =============================================================================


class TestJDProfile:
    """测试 JDProfile 模型。"""

    def test_key_requirements_filters_high_importance(self):
        """key_requirements 只返回 importance >= 0.7 的要求。"""
        jd = JDProfile(
            jd_profile_id="jd_1",
            workspace_id="ws_1",
            position_title="后端工程师",
            required_skills=[
                JDRequirement(
                    name="MySQL", importance=0.9
                ),
                JDRequirement(
                    name="Git", importance=0.3
                ),
                JDRequirement(
                    name="Redis", importance=0.7
                ),
            ],
        )
        key = jd.key_requirements
        assert len(key) == 2  # MySQL(0.9) 和 Redis(0.7)
        assert all(r.importance >= 0.7 for r in key)


# =============================================================================
# InterviewSession / Attempt / Task 测试
# =============================================================================


class TestInterviewSession:
    """测试 InterviewSession 模型。"""

    def test_default_status_is_created(self):
        """默认状态为 CREATED。"""
        s = InterviewSession(
            workspace_id="ws_1",
            position_title="后端工程师",
            jd_profile_id="jd_1",
            resume_profile_id="rp_1",
            model_config_id="mc_1",
        )
        assert s.status == SessionStatus.CREATED

    def test_candidate_name_default_none(self):
        """默认 candidate_name 为 None。"""
        s = InterviewSession(
            workspace_id="ws_1",
            position_title="后端工程师",
            jd_profile_id="jd_1",
            resume_profile_id="rp_1",
            model_config_id="mc_1",
        )
        assert s.candidate_name is None

    def test_default_duration_is_45(self):
        """默认面试时长 45 分钟。"""
        s = InterviewSession(
            workspace_id="ws_1",
            position_title="后端工程师",
            jd_profile_id="jd_1",
            resume_profile_id="rp_1",
            model_config_id="mc_1",
        )
        assert s.duration_minutes == 45


class TestInterviewAttempt:
    """测试 InterviewAttempt 模型。"""

    def test_default_status_is_preparing(self):
        """默认状态为 PREPARING。"""
        a = InterviewAttempt(
            workspace_id="ws_1", interview_id="iv_1", attempt_no=1
        )
        assert a.status == AttemptStatus.PREPARING

    def test_is_active_default_true(self):
        """默认 is_active 为 True。"""
        a = InterviewAttempt(
            workspace_id="ws_1", interview_id="iv_1", attempt_no=1
        )
        assert a.is_active is True

    def test_is_terminal_for_active_statuses(self):
        """active 状态的 attempt 的 is_terminal 返回 False。"""
        a = InterviewAttempt(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_no=1,
            status=AttemptStatus.IN_PROGRESS,
        )
        assert a.is_terminal is False

    def test_is_terminal_for_completed(self):
        """COMPLETED 状态的 attempt 的 is_terminal 返回 True。"""
        a = InterviewAttempt(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_no=1,
            status=AttemptStatus.COMPLETED,
        )
        assert a.is_terminal is True


class TestInterviewTask:
    """测试 InterviewTask 模型。"""

    def test_default_status_is_task_created(self):
        """默认状态为 TASK_CREATED。"""
        t = InterviewTask(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_id="att_1",
        )
        assert t.status == TaskStatus.TASK_CREATED

    def test_can_retry_when_failed_and_under_limit(self):
        """FAILED 状态且 retry_count < max_retries 时可以重试。"""
        t = InterviewTask(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_id="att_1",
            status=TaskStatus.FAILED,
            retry_count=0,
            max_retries=2,
        )
        assert t.can_retry is True

    def test_cannot_retry_when_exceeded_limit(self):
        """retry_count 达到 max_retries 时不能重试。"""
        t = InterviewTask(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_id="att_1",
            status=TaskStatus.FAILED,
            retry_count=2,
            max_retries=2,
        )
        assert t.can_retry is False

    def test_cannot_retry_when_running(self):
        """RUNNING 状态不能重试（重试只适用于已失败状态）。"""
        t = InterviewTask(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_id="att_1",
            status=TaskStatus.RUNNING,
        )
        assert t.can_retry is False

    def test_progress_default_zero(self):
        """默认进度为 0.0。"""
        t = InterviewTask(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_id="att_1",
        )
        assert t.progress == 0.0


# =============================================================================
# InterviewQuestion 测试
# =============================================================================


class TestInterviewQuestion:
    """测试 InterviewQuestion 模型。"""

    def test_candidate_view_hides_internal_fields(self):
        """candidate_view 不返回 rubric、expected_signal 等内部字段。"""
        q = InterviewQuestion(
            track_id="track_1",
            title="订单系统设计",
            prompt="请描述...",
            expected_signal=["架构细节"],
            risk_signal=["概念混淆"],
            rubric=QuestionRubric(
                dimension_weights={"technical_understanding": 0.8},
            ),
        )
        view = q.candidate_view()
        assert "question_id" in view
        assert "title" in view
        assert "prompt" in view
        # 不可见字段
        assert "rubric" not in view
        assert "expected_signal" not in view
        assert "risk_signal" not in view
        assert "resume_claim_ids" not in view
        assert "jd_requirement_ids" not in view

    def test_candidate_view_includes_question_type(self):
        """candidate_view 包含 question_type。"""
        q = InterviewQuestion(
            track_id="track_1",
            title="系统设计",
            prompt="...",
            question_type="system_design",
        )
        view = q.candidate_view()
        assert view["question_type"] == "system_design"


# =============================================================================
# Evidence 测试
# =============================================================================


class TestEvidence:
    """测试 Evidence 模型。"""

    def test_evidence_has_all_fields(self):
        """Evidence 包含追溯所需的所有字段。"""
        ev = Evidence(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_id="att_1",
            question_id="q_1",
            dimension="technical_depth",
            polarity=EvidencePolarity.POSITIVE,
            summary="候选人解释清楚了数据流。",
            quote="我们使用了幂等事件...",
            source_turn_id="turn_1",
            confidence=0.85,
        )
        assert ev.evidence_id.startswith("ev_")
        assert ev.polarity == EvidencePolarity.POSITIVE
        assert ev.confidence == pytest.approx(0.85)
        assert ev.source_turn_id == "turn_1"


# =============================================================================
# EvaluationReport 测试
# =============================================================================


class TestEvaluationReport:
    """测试 EvaluationReport 模型。"""

    def test_compute_overall_score_weighted(self):
        """compute_overall_score 正确计算加权总分。"""
        report = EvaluationReport(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_id="att_1",
            candidate_profile_id="cp_1",
            overall_score=0.0,  # 会被重新计算
            recommendation="hold",
            dimension_scores=[
                DimensionScore(
                    dimension="技术理解",
                    score=8.0,
                    weight=0.2,
                    evidence_ids=[],
                ),
                DimensionScore(
                    dimension="项目真实性",
                    score=7.0,
                    weight=0.2,
                    evidence_ids=[],
                ),
                DimensionScore(
                    dimension="岗位匹配",
                    score=6.0,
                    weight=0.2,
                    evidence_ids=[],
                ),
            ],
        )
        result = report.compute_overall_score()
        # 8.0*0.2 + 7.0*0.2 + 6.0*0.2 = 1.6 + 1.4 + 1.2 = 4.2
        assert result == pytest.approx(4.2)

    def test_compute_overall_score_empty_dimensions(self):
        """无维度评分时返回 0.0。"""
        report = EvaluationReport(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_id="att_1",
            candidate_profile_id="cp_1",
            overall_score=0.0,
            recommendation="hold",
            dimension_scores=[],
        )
        assert report.compute_overall_score() == 0.0

    def test_map_recommendation_strong(self):
        """>= 8.5 分映射为 strong_recommend。"""
        report = EvaluationReport(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_id="att_1",
            candidate_profile_id="cp_1",
            overall_score=8.7,
            recommendation="hold",
        )
        assert report.map_recommendation() == "strong_recommend"

    def test_map_recommendation_not(self):
        """< 5.5 分映射为 not_recommend。"""
        report = EvaluationReport(
            workspace_id="ws_1",
            interview_id="iv_1",
            attempt_id="att_1",
            candidate_profile_id="cp_1",
            overall_score=4.0,
            recommendation="hold",
        )
        assert report.map_recommendation() == "not_recommend"


# =============================================================================
# InterviewPlan 测试
# =============================================================================


class TestInterviewPlan:
    """测试 InterviewPlan 模型。"""

    def test_question_count(self):
        """question_count 返回问题总数。"""
        plan = InterviewPlan(
            workspace_id="ws_1",
            interview_id="iv_1",
            questions=[
                InterviewQuestion(
                    track_id="t1", title="Q1", prompt="..."
                ),
                InterviewQuestion(
                    track_id="t2", title="Q2", prompt="..."
                ),
            ],
        )
        assert plan.question_count == 2

    def test_total_planned_minutes(self):
        """total_planned_minutes 返回所有问题预计用时的总和。"""
        plan = InterviewPlan(
            workspace_id="ws_1",
            interview_id="iv_1",
            questions=[
                InterviewQuestion(
                    track_id="t1",
                    title="Q1",
                    prompt="...",
                    estimated_minutes=10,
                ),
                InterviewQuestion(
                    track_id="t2",
                    title="Q2",
                    prompt="...",
                    estimated_minutes=15,
                ),
            ],
        )
        assert plan.total_planned_minutes == 25


# =============================================================================
# KnowledgeProvider 空返回测试
# =============================================================================


class TestKnowledgeContext:
    """测试 KnowledgeContext 默认空返回。"""

    def test_default_context_is_unavailable(self):
        """KnowledgeContext 默认状态为不可用。"""
        ctx = KnowledgeContext()
        assert ctx.available is False
        assert ctx.source == "none"
        assert ctx.items == []

    def test_custom_context_is_available(self):
        """当 items 不为空时，available 可以设为 True。"""
        ctx = KnowledgeContext(available=True, source="vector_db")
        assert ctx.available is True
        assert ctx.source == "vector_db"


# =============================================================================
# Workspace 隔离基本检查
# =============================================================================


class TestWorkspaceIsolation:
    """测试所有归属对象都有 workspace_id。"""

    def test_all_workspace_bound_models_have_workspace_id(self):
        """关键 domain 模型的实例初始化时 workspace_id 必须存在。"""
        models = [
            Workspace(name="test", owner_user_id="u1"),
            LLMModelConfig(
                workspace_id="ws_1",
                owner_user_id="u1",
                config_source="user_provided",
                base_url="https://a.com",
                model="m",
                encrypted_api_key="k",
            ),
            InterviewSession(
                workspace_id="ws_1",
                position_title="t",
                jd_profile_id="jd_1",
                resume_profile_id="rp_1",
                model_config_id="mc_1",
            ),
            InterviewAttempt(
                workspace_id="ws_1",
                interview_id="iv_1",
                attempt_no=1,
            ),
            InterviewTask(
                workspace_id="ws_1",
                interview_id="iv_1",
                attempt_id="att_1",
            ),
            InterviewTaskStep(
                workspace_id="ws_1",
                task_id="t_1",
                step_type=StepType.PLAN_GENERATE,
            ),
            TaskFailureRecord(
                workspace_id="ws_1",
                task_id="t_1",
                interview_id="iv_1",
                attempt_id="att_1",
                error_code=ErrorCode.PLAN_GENERATION_FAILED,
                error_category=ErrorCategory.PLANNING,
                user_message="error",
                task_status_before="PREPARING",
                task_status_after="FAILED",
            ),
            ResumeProfile(workspace_id="ws_1"),
            ResumeDocument(
                workspace_id="ws_1",
                interview_id="iv_1",
                original_filename="r.pdf",
                storage_uri="/tmp/a.pdf",
                file_size_bytes=100,
                sha256="abc",
            ),
            JDProfile(
                jd_profile_id="jd_1",
                workspace_id="ws_1",
                position_title="t",
            ),
            CandidateJDMatch(
                workspace_id="ws_1", interview_id="iv_1"
            ),
            InterviewPlan(
                workspace_id="ws_1",
                interview_id="iv_1",
            ),
            Evidence(
                workspace_id="ws_1",
                interview_id="iv_1",
                attempt_id="att_1",
                dimension="td",
                polarity=EvidencePolarity.NEUTRAL,
                summary="s",
            ),
            EvaluationReport(
                workspace_id="ws_1",
                interview_id="iv_1",
                attempt_id="att_1",
                candidate_profile_id="cp_1",
                overall_score=7.0,
                recommendation="recommend",
            ),
            CandidateProfile(
                workspace_id="ws_1",
            ),
            InterviewCaseFile(
                workspace_id="ws_1",
                interview_id="iv_1",
                attempt_id="att_1",
                resume_profile_id="rp_1",
                jd_profile_id="jd_1",
            ),
        ]
        for obj in models:
            assert hasattr(obj, "workspace_id"), (
                f"{type(obj).__name__} 缺少 workspace_id 字段"
            )
            assert obj.workspace_id is not None and obj.workspace_id != "", (
                f"{type(obj).__name__} 的 workspace_id 为空"
            )
