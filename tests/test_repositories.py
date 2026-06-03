"""
Repository 层集成测试。

所有测试需要 PostgreSQL + Redis。
覆盖核心 Repository 的 CRUD、workspace 隔离、约束校验。
"""

import json

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from eval_agent.domain.enums import (
    AttemptStatus,
    ErrorCategory,
    ErrorCode,
    EvidencePolarity,
    MemorySource,
    MemoryType,
    RecoverAction,
    SessionStatus,
    TaskStatus,
    TaskStepStatus,
    StepType,
)
from eval_agent.domain.models import (
    AgentEvent,
    AnswerDraft,
    AnswerTurn,
    CandidateJDMatch,
    CandidateMemoryItem,
    CandidateProfile,
    CandidateProfileRevision,
    EvaluationReport,
    Evidence,
    InterviewAttempt,
    InterviewPlan,
    InterviewQuestion,
    InterviewSession,
    InterviewTask,
    InterviewTaskStep,
    JDProfile,
    LLMModelConfig,
    ProfileUpdateSuggestion,
    ResumeDocument,
    ResumeProfile,
    TaskFailureRecord,
    Workspace,
    new_id,
)

# =============================================================================
# 所有测试需要 PostgreSQL
# =============================================================================
pytestmark = pytest.mark.integration


# =============================================================================
# Fixture: 每个测试函数独立的 session
# =============================================================================


@pytest.fixture
async def db_session():
    """每个测试获取独立数据库连接。"""
    from eval_agent.config import init_config
    from eval_agent.persistence.postgres import init_db, close_db
    init_config(env_file=".env")
    session_factory = init_db()
    async with session_factory() as session:
        yield session
    await close_db()


# =============================================================================
# WorkspaceRepository 测试
# =============================================================================


class TestWorkspaceRepository:
    """测试 workspace CRUD。"""

    @pytest.mark.asyncio
    async def test_create_and_get(self, db_session):
        """创建后可按 ID 获取。"""
        from eval_agent.persistence.repositories import WorkspaceRepository
        repo = WorkspaceRepository(db_session)

        ws = Workspace(
            workspace_id="ws_test_1",
            name="Test Workspace",
            owner_user_id="user_1",
        )
        await repo.create(ws)

        fetched = await repo.get("ws_test_1")
        assert fetched is not None
        assert fetched.name == "Test Workspace"

        # 清理
        await db_session.execute(text("DELETE FROM workspaces WHERE workspace_id = 'ws_test_1'"))
        await db_session.commit()

    @pytest.mark.asyncio
    async def test_get_default_workspace(self, db_session):
        """自部署模式启动时应存在 default workspace。"""
        from eval_agent.persistence.repositories import WorkspaceRepository
        repo = WorkspaceRepository(db_session)

        # 先确保 default 存在
        ws = Workspace(workspace_id="default", name="Default", owner_user_id="system")
        # 使用 UPSERT 确保不报 duplicate
        await db_session.execute(
            text("""
                INSERT INTO workspaces (workspace_id, name, owner_user_id, deployment_mode, plan, public_base_url, allow_user_model_config, allow_platform_model_config)
                VALUES ('default', 'Default', 'system', 'self_hosted', 'personal', 'http://127.0.0.1:8900', true, false)
                ON CONFLICT (workspace_id) DO NOTHING
            """)
        )
        await db_session.commit()

        default = await repo.get_default()
        assert default is not None
        assert default.workspace_id == "default"


# =============================================================================
# InterviewRepository 测试
# =============================================================================


class TestInterviewRepository:
    """测试面试会话 CRUD。"""

    @pytest.mark.asyncio
    async def test_create_and_get(self, db_session):
        """创建面试后可通过 ID 获取。"""
        from eval_agent.persistence.repositories import InterviewRepository
        repo = InterviewRepository(db_session)

        session = InterviewSession(
            interview_id="iv_test_1",
            workspace_id="ws_test_1",
            position_title="后端工程师",
            jd_profile_id="jd_1",
            resume_profile_id="rp_1",
            model_config_id="mc_1",
        )
        await repo.create(session)

        fetched = await repo.get("iv_test_1")
        assert fetched is not None
        assert fetched.position_title == "后端工程师"

        # 清理
        await db_session.execute(text("DELETE FROM interview_sessions WHERE interview_id = 'iv_test_1'"))
        await db_session.commit()

    @pytest.mark.asyncio
    async def test_get_by_token_hash(self, db_session):
        """通过 candidate_token_hash 可以找到面试（候选人入口）"""
        from eval_agent.persistence.repositories import InterviewRepository
        repo = InterviewRepository(db_session)

        session = InterviewSession(
            interview_id="iv_tok_test",
            workspace_id="ws_test_1",
            position_title="测试",
            jd_profile_id="jd_1",
            resume_profile_id="rp_1",
            model_config_id="mc_1",
            candidate_token_hash="hash_abc123",
        )
        await repo.create(session)

        fetched = await repo.get_by_token_hash("hash_abc123")
        assert fetched is not None
        assert fetched.interview_id == "iv_tok_test"

        # 不存在的 hash 返回 None
        missing = await repo.get_by_token_hash("nonexistent")
        assert missing is None

        await db_session.execute(text("DELETE FROM interview_sessions WHERE interview_id = 'iv_tok_test'"))
        await db_session.commit()

    @pytest.mark.asyncio
    async def test_list_by_workspace(self, db_session):
        """按 workspace 列出面试列表。"""
        from eval_agent.persistence.repositories import InterviewRepository
        repo = InterviewRepository(db_session)

        for i in range(3):
            s = InterviewSession(
                interview_id=f"iv_list_{i}",
                workspace_id="ws_list_test",
                position_title=f"岗位{i}",
                jd_profile_id="jd_1",
                resume_profile_id="rp_1",
                model_config_id="mc_1",
            )
            await repo.create(s)

        results = await repo.list_by_workspace("ws_list_test")
        assert len(results) == 3

        # 清理
        for i in range(3):
            await db_session.execute(text(f"DELETE FROM interview_sessions WHERE interview_id = 'iv_list_{i}'"))
        await db_session.commit()

    @pytest.mark.asyncio
    async def test_update_status(self, db_session):
        """更新面试状态。"""
        from eval_agent.persistence.repositories import InterviewRepository
        repo = InterviewRepository(db_session)

        session = InterviewSession(
            interview_id="iv_status_test",
            workspace_id="ws_test_1",
            position_title="测试",
            jd_profile_id="jd_1",
            resume_profile_id="rp_1",
            model_config_id="mc_1",
        )
        await repo.create(session)

        await repo.update_status("iv_status_test", SessionStatus.READY)
        fetched = await repo.get("iv_status_test")
        assert fetched.status == SessionStatus.READY

        await db_session.execute(text("DELETE FROM interview_sessions WHERE interview_id = 'iv_status_test'"))
        await db_session.commit()


# =============================================================================
# Attempt + Task + TaskFailure 生命周期测试
# =============================================================================


class TestAttemptTaskLifecycle:
    """测试 attempt / task / failure record 的核心 CRUD 和状态流转。"""

    @pytest.mark.asyncio
    async def test_create_attempt_and_task(self, db_session):
        """创建 attempt 和关联的 task。"""
        from eval_agent.persistence.repositories import AttemptRepository, TaskRepository
        arepo = AttemptRepository(db_session)
        trepo = TaskRepository(db_session)

        attempt = InterviewAttempt(
            attempt_id="att_test_1",
            workspace_id="ws_test_1",
            interview_id="iv_test_1",
            attempt_no=1,
        )
        await arepo.create(attempt)

        task = InterviewTask(
            task_id="task_test_1",
            workspace_id="ws_test_1",
            interview_id="iv_test_1",
            attempt_id="att_test_1",
        )
        await trepo.create(task)

        # 验证
        fetched_att = await arepo.get("att_test_1")
        assert fetched_att is not None
        assert fetched_att.status == AttemptStatus.PREPARING

        fetched_task = await trepo.get("task_test_1")
        assert fetched_task is not None
        assert fetched_task.status == TaskStatus.TASK_CREATED

        # 清理
        await db_session.execute(text("DELETE FROM interview_tasks WHERE task_id = 'task_test_1'"))
        await db_session.execute(text("DELETE FROM interview_attempts WHERE attempt_id = 'att_test_1'"))
        await db_session.commit()

    @pytest.mark.asyncio
    async def test_get_active_attempt(self, db_session):
        """获取当前 active 的 attempt。"""
        from eval_agent.persistence.repositories import AttemptRepository
        arepo = AttemptRepository(db_session)

        # 创建 active attempt
        att = InterviewAttempt(
            attempt_id="att_active_1",
            workspace_id="ws_test_1",
            interview_id="iv_active_test",
            attempt_no=1,
            is_active=True,
        )
        await arepo.create(att)

        active = await arepo.get_active("iv_active_test")
        assert active is not None
        assert active.is_active is True

        await db_session.execute(text("DELETE FROM interview_attempts WHERE attempt_id = 'att_active_1'"))
        await db_session.commit()

    @pytest.mark.asyncio
    async def test_deactivate_attempt(self, db_session):
        """废弃 attempt（重开场景）。"""
        from eval_agent.persistence.repositories import AttemptRepository
        arepo = AttemptRepository(db_session)

        att = InterviewAttempt(
            attempt_id="att_deact",
            workspace_id="ws_test_1",
            interview_id="iv_deact_test",
            attempt_no=1,
            is_active=True,
        )
        await arepo.create(att)

        await arepo.deactivate("att_deact", "candidate_restarted")
        fetched = await arepo.get("att_deact")
        assert fetched.is_active is False
        assert fetched.status == AttemptStatus.ABANDONED
        assert fetched.abandoned_reason == "candidate_restarted"

        await db_session.execute(text("DELETE FROM interview_attempts WHERE attempt_id = 'att_deact'"))
        await db_session.commit()

    @pytest.mark.asyncio
    async def test_next_attempt_no(self, db_session):
        """获取下一个 attempt 序号。"""
        from eval_agent.persistence.repositories import AttemptRepository
        arepo = AttemptRepository(db_session)

        # 第一个 attempt
        no = await arepo.get_next_attempt_no("iv_nextno_test")
        assert no == 1

        # 创建后用获取下一个
        att = InterviewAttempt(
            attempt_id="att_no_1",
            workspace_id="ws_test_1",
            interview_id="iv_nextno_test",
            attempt_no=1,
            is_active=False,
        )
        await arepo.create(att)
        no2 = await arepo.get_next_attempt_no("iv_nextno_test")
        assert no2 == 2

        await db_session.execute(text("DELETE FROM interview_attempts WHERE attempt_id = 'att_no_1'"))
        await db_session.commit()

    @pytest.mark.asyncio
    async def test_task_mark_failed_and_failure_record(self, db_session):
        """task 失败 → 写入 failure record → 可重试。"""
        from eval_agent.persistence.repositories import TaskRepository, TaskFailureRepository
        trepo = TaskRepository(db_session)
        frepo = TaskFailureRepository(db_session)

        # 创建 task
        task = InterviewTask(
            task_id="task_fail_test",
            workspace_id="ws_test_1",
            interview_id="iv_test_1",
            attempt_id="att_test_1",
            status=TaskStatus.PREPARING,
        )
        await trepo.create(task)

        # 标记失败
        await trepo.mark_failed(
            "task_fail_test",
            status=TaskStatus.FAILED.value,
            failed_step_id="step_001",
            error_code=ErrorCode.PLAN_GENERATION_FAILED.value,
            error_message="计划生成失败",
        )

        # 验证 task
        fetched = await trepo.get("task_fail_test")
        assert fetched.status == TaskStatus.FAILED
        assert fetched.error_code == ErrorCode.PLAN_GENERATION_FAILED.value

        # 写 failure record
        failure = TaskFailureRecord(
            failure_id="fail_test_1",
            workspace_id="ws_test_1",
            task_id="task_fail_test",
            step_id="step_001",
            interview_id="iv_test_1",
            attempt_id="att_test_1",
            step_type=StepType.PLAN_GENERATE.value,
            error_code=ErrorCode.PLAN_GENERATION_FAILED,
            error_category=ErrorCategory.PLANNING,
            user_message="计划生成失败，请重试",
            retryable=True,
            recover_action=RecoverAction.RETRY_STEP,
            task_status_before=TaskStatus.PREPARING.value,
            task_status_after=TaskStatus.FAILED.value,
        )
        await frepo.append(failure)

        # 验证 failure record
        failures = await frepo.list_by_task("task_fail_test")
        assert len(failures) == 1
        assert failures[0].error_code == ErrorCode.PLAN_GENERATION_FAILED
        assert failures[0].retryable is True

        # 清理
        await db_session.execute(text("DELETE FROM task_failure_records WHERE task_id = 'task_fail_test'"))
        await db_session.execute(text("DELETE FROM interview_tasks WHERE task_id = 'task_fail_test'"))
        await db_session.commit()


# =============================================================================
# ResumeRepository 测试
# =============================================================================


class TestResumeRepository:
    """测试简历文档和画像存储。"""

    @pytest.mark.asyncio
    async def test_save_and_get_document(self, db_session):
        """保存和获取 PDF 文档元数据。"""
        from eval_agent.persistence.repositories import ResumeRepository
        repo = ResumeRepository(db_session)

        doc = ResumeDocument(
            document_id="doc_test_1",
            workspace_id="ws_test_1",
            interview_id="iv_test_1",
            original_filename="resume.pdf",
            storage_uri="/tmp/doc_test_1.pdf",
            file_size_bytes=1024,
            sha256="abc123def456",
        )
        await repo.save_document(doc)

        fetched = await repo.get_document("doc_test_1")
        assert fetched is not None
        assert fetched.original_filename == "resume.pdf"
        assert fetched.sha256 == "abc123def456"

        await db_session.execute(text("DELETE FROM resume_documents WHERE document_id = 'doc_test_1'"))
        await db_session.commit()

    @pytest.mark.asyncio
    async def test_save_and_get_profile(self, db_session):
        """保存和获取简历画像（含 JSON 序列化/反序列化）。"""
        from eval_agent.persistence.repositories import ResumeRepository
        repo = ResumeRepository(db_session)

        profile = ResumeProfile(
            profile_id="rp_test_1",
            workspace_id="ws_test_1",
            candidate_name="张三",
            interview_id="iv_test_1",
        )
        await repo.save_profile(profile, interview_id="iv_test_1")

        fetched = await repo.get_profile("rp_test_1")
        assert fetched is not None
        assert fetched.candidate_name == "张三"
        assert fetched.workspace_id == "ws_test_1"

        await db_session.execute(text("DELETE FROM resume_profiles WHERE profile_id = 'rp_test_1'"))
        await db_session.commit()


# =============================================================================
# CandidateProfileRepository 测试
# =============================================================================


class TestCandidateProfileRepository:
    """测试候选人长期画像 CRUD。"""

    @pytest.mark.asyncio
    async def test_create_and_get(self, db_session):
        """创建和获取候选人画像。"""
        from eval_agent.persistence.repositories import CandidateProfileRepository
        # 先清理上次测试失败可能残留的数据
        await db_session.execute(text("DELETE FROM candidate_profiles WHERE candidate_profile_id = 'cp_test_1'"))
        await db_session.commit()
        repo = CandidateProfileRepository(db_session)

        profile = CandidateProfile(
            candidate_profile_id="cp_test_1",
            workspace_id="ws_test_1",
            display_name="张三",
            primary_email="zhangsan@example.com",
            identity_hash="id_hash_123",
            current_summary="后端工程师，擅长系统设计",
            ability_snapshot={"system_design": 8.0, "communication": 7.5},
            tags=["后端", "强沟通"],
        )
        await repo.create(profile)

        fetched = await repo.get("cp_test_1")
        assert fetched is not None
        assert fetched.display_name == "张三"
        assert fetched.ability_snapshot["system_design"] == 8.0
        assert "后端" in fetched.tags

        await db_session.execute(text("DELETE FROM candidate_profiles WHERE candidate_profile_id = 'cp_test_1'"))
        await db_session.commit()

    @pytest.mark.asyncio
    async def test_find_by_identity_hash(self, db_session):
        """通过 identity_hash 查找已有画像（去重）。"""
        from eval_agent.persistence.repositories import CandidateProfileRepository
        repo = CandidateProfileRepository(db_session)

        profile = CandidateProfile(
            candidate_profile_id="cp_hash_test",
            workspace_id="ws_test_1",
            identity_hash="unique_hash_xyz",
        )
        await repo.create(profile)

        found = await repo.find_by_identity_hash("ws_test_1", "unique_hash_xyz")
        assert found is not None
        assert found.candidate_profile_id == "cp_hash_test"

        # 不同 workspace 找不到
        not_found = await repo.find_by_identity_hash("ws_other", "unique_hash_xyz")
        assert not_found is None

        await db_session.execute(text("DELETE FROM candidate_profiles WHERE candidate_profile_id = 'cp_hash_test'"))
        await db_session.commit()


# =============================================================================
# CandidateMemoryRepository 测试
# =============================================================================


class TestCandidateMemoryRepository:
    """测试长期记忆 CRUD。"""

    @pytest.mark.asyncio
    async def test_add_and_list_and_archive(self, db_session):
        """新增 → 列出 → 归档 的完整流程。"""
        from eval_agent.persistence.repositories import CandidateMemoryRepository
        repo = CandidateMemoryRepository(db_session)

        item = CandidateMemoryItem(
            memory_id="mem_test_1",
            workspace_id="ws_test_1",
            candidate_profile_id="cp_test_1",
            memory_type=MemoryType.STRENGTH,
            content="候选人系统设计能力突出",
            source=MemorySource.SYSTEM_GENERATED,
            source_ref="rep_001",
            confidence=0.85,
        )
        await repo.add(item)

        # 列出 active 条目
        active = await repo.list_active("cp_test_1")
        assert len(active) == 1
        assert active[0].content == "候选人系统设计能力突出"

        # 归档
        await repo.archive("mem_test_1")
        active_after = await repo.list_active("cp_test_1")
        assert len(active_after) == 0

        await db_session.execute(text("DELETE FROM candidate_memory_items WHERE memory_id = 'mem_test_1'"))
        await db_session.commit()


# =============================================================================
# Answer + Draft 测试
# =============================================================================


class TestAnswerRepository:
    """测试问答记录存储。"""

    @pytest.mark.asyncio
    async def test_append_and_list_turns(self, db_session):
        """追加回答 → 按 attempt 列出。"""
        from eval_agent.persistence.repositories import AnswerRepository
        repo = AnswerRepository(db_session)

        turn = AnswerTurn(
            turn_id="turn_test_1",
            workspace_id="ws_test_1",
            interview_id="iv_test_1",
            attempt_id="att_test_1",
            question_id="q_1",
            speaker="candidate",
            content="我认为系统设计应该从需求出发...",
        )
        await repo.append_turn(turn)

        turns = await repo.list_turns("iv_test_1", "att_test_1")
        assert len(turns) == 1
        assert turns[0].content == "我认为系统设计应该从需求出发..."

        await db_session.execute(text("DELETE FROM answer_turns WHERE turn_id = 'turn_test_1'"))
        await db_session.commit()


class TestDraftRepository:
    """测试草稿存储。"""

    @pytest.mark.asyncio
    async def test_save_and_get_draft(self, db_session):
        """保存草稿 → 获取 → 更新草稿。"""
        from eval_agent.persistence.repositories import DraftRepository
        repo = DraftRepository(db_session)

        draft = AnswerDraft(
            draft_id="dft_test_1",
            workspace_id="ws_test_1",
            interview_id="iv_test_1",
            attempt_id="att_test_1",
            question_id="q_1",
            content="草稿内容 v1",
        )
        await repo.save(draft)

        fetched = await repo.get("att_test_1", "q_1")
        assert fetched is not None
        assert fetched.content == "草稿内容 v1"

        # 更新草稿（UPSERT）
        draft2 = AnswerDraft(
            draft_id="dft_test_1",
            workspace_id="ws_test_1",
            interview_id="iv_test_1",
            attempt_id="att_test_1",
            question_id="q_1",
            content="草稿内容 v2",
        )
        await repo.save(draft2)
        fetched2 = await repo.get("att_test_1", "q_1")
        assert fetched2.content == "草稿内容 v2"

        await db_session.execute(text("DELETE FROM answer_drafts WHERE draft_id = 'dft_test_1'"))
        await db_session.commit()

    @pytest.mark.asyncio
    async def test_draft_unique_constraint(self, db_session):
        """Upsert 不产生重复行。"""
        from eval_agent.persistence.repositories import DraftRepository
        repo = DraftRepository(db_session)

        for i in range(3):
            draft = AnswerDraft(
                draft_id=f"dft_dup_{i}",
                workspace_id="ws_test_1",
                interview_id="iv_test_1",
                attempt_id="att_dup_test",
                question_id="q_dup",
                content=f"版本{i}",
            )
            await repo.save(draft)

        # 确认只有一行
        result = await db_session.execute(
            text("SELECT count(*) FROM answer_drafts WHERE attempt_id = 'att_dup_test' AND question_id = 'q_dup'")
        )
        count = result.scalar_one()
        assert count == 1

        await db_session.execute(text("DELETE FROM answer_drafts WHERE attempt_id = 'att_dup_test'"))
        await db_session.commit()


# =============================================================================
# Evidence 测试
# =============================================================================


class TestEvidenceRepository:
    """测试证据存储。"""

    @pytest.mark.asyncio
    async def test_save_and_list(self, db_session):
        """保存证据 → 按 attempt 列出。"""
        from eval_agent.persistence.repositories import EvidenceRepository
        repo = EvidenceRepository(db_session)

        ev = Evidence(
            evidence_id="ev_test_1",
            workspace_id="ws_test_1",
            interview_id="iv_test_1",
            attempt_id="att_test_1",
            dimension="technical_depth",
            polarity=EvidencePolarity.POSITIVE,
            summary="候选人清楚解释了数据流。",
            quote="我们使用了幂等事件...",
            confidence=0.9,
        )
        await repo.save(ev)

        items = await repo.list_by_attempt("att_test_1")
        assert len(items) == 1
        assert items[0].polarity == EvidencePolarity.POSITIVE

        await db_session.execute(text("DELETE FROM evidence WHERE evidence_id = 'ev_test_1'"))
        await db_session.commit()


# =============================================================================
# JD Match 测试
# =============================================================================


class TestMatchRepository:
    """测试 JD/简历匹配存储。"""

    @pytest.mark.asyncio
    async def test_save_and_get(self, db_session):
        """保存和获取匹配结果。"""
        from eval_agent.persistence.repositories import MatchRepository
        repo = MatchRepository(db_session)

        match = CandidateJDMatch(
            match_id="mh_test_1",
            workspace_id="ws_test_1",
            interview_id="iv_test_1",
        )
        await repo.save(match)

        fetched = await repo.get_by_interview("iv_test_1")
        assert fetched is not None
        assert fetched.match_id == "mh_test_1"

        await db_session.execute(text("DELETE FROM candidate_jd_matches WHERE match_id = 'mh_test_1'"))
        await db_session.commit()
