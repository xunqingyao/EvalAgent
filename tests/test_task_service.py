"""
TaskService 状态机测试。

覆盖：
- start_step / complete_step 正常流程
- fail_step 关键步骤 → FAILED
- fail_step 非关键步骤 → PARTIAL_FAILED
- retry_step → RETRYING → retry_succeeded → 恢复
- retry_step → RETRYING → retry_failed → 新 failure record 关联旧记录
- resolve_failure 管理员手动解决
- 禁止对终止状态 task 操作
- 每次失败创建新 failure record（不覆盖旧记录）
"""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from eval_agent.domain.enums import (
    ErrorCategory,
    ErrorCode,
    StepType,
    TaskStatus,
    TaskStepStatus,
    RecoverAction,
)
from eval_agent.domain.errors import TaskError
from eval_agent.domain.models import (
    InterviewTask,
    new_id,
)
from eval_agent.app.task_service import TaskService

pytestmark = pytest.mark.integration


# =============================================================================
# 辅助：创建测试用 task
# =============================================================================


async def _create_test_task(db_session: AsyncSession, **overrides) -> InterviewTask:
    """在数据库创建测试 task 并返回。"""
    task = InterviewTask(
        task_id=overrides.pop("task_id", new_id("task")),
        workspace_id="ws_test",
        interview_id="iv_test",
        attempt_id="att_test",
        **overrides,
    )
    await db_session.execute(
        text("""
            INSERT INTO interview_tasks
            (task_id, workspace_id, interview_id, attempt_id, status,
             progress, retry_count, max_retries)
            VALUES (:tid, :wid, :iid, :aid, :st, :p, :rc, :mr)
        """),
        {
            "tid": task.task_id,
            "wid": task.workspace_id,
            "iid": task.interview_id,
            "aid": task.attempt_id,
            "st": task.status.value,
            "p": task.progress,
            "rc": task.retry_count,
            "mr": task.max_retries,
        },
    )
    await db_session.commit()
    return task


async def _cleanup_task(db_session: AsyncSession, task_id: str) -> None:
    """清理测试 task 及其关联数据。"""
    for table in ["task_failure_records", "interview_task_steps", "agent_events", "interview_tasks"]:
        await db_session.execute(
            text(f"DELETE FROM {table} WHERE task_id = :tid" if table == "interview_task_steps" else
                 f"DELETE FROM {table} WHERE task_id = :tid" if table != "agent_events" else
                 "DELETE FROM agent_events WHERE payload_json->>'task_id' = :tid"),
            {"tid": task_id},
        )
    await db_session.execute(text("DELETE FROM interview_tasks WHERE task_id = :tid"), {"tid": task_id})
    await db_session.commit()


# =============================================================================
# Fixture
# =============================================================================


@pytest.fixture
async def db_session():
    from eval_agent.config import init_config
    from eval_agent.persistence.postgres import init_db, close_db
    init_config(env_file=".env")
    session_factory = init_db()
    async with session_factory() as session:
        yield session
    await close_db()


# =============================================================================
# start_step + complete_step 正常流程
# =============================================================================


class TestStartAndComplete:
    """测试步骤的开始和完成。"""

    @pytest.mark.asyncio
    async def test_start_step_creates_step_and_updates_task(self, db_session):
        """start_step 创建 step，task 进入 PREPARING。"""
        service = TaskService(db_session)
        task = await _create_test_task(db_session, task_id="task_s1", status=TaskStatus.TASK_CREATED)
        try:
            step = await service.start_step(task.task_id, StepType.PLAN_GENERATE)
            assert step.step_id.startswith("step_")
            assert step.status == TaskStepStatus.RUNNING
            assert step.step_type == StepType.PLAN_GENERATE

            # task 应更新为 PREPARING
            from eval_agent.persistence.repositories import TaskRepository
            trepo = TaskRepository(db_session)
            updated = await trepo.get(task.task_id)
            assert updated.status == TaskStatus.PREPARING
            assert updated.current_step == StepType.PLAN_GENERATE.value
        finally:
            await _cleanup_task(db_session, task.task_id)

    @pytest.mark.asyncio
    async def test_complete_step_marks_succeeded(self, db_session):
        """complete_step 将 step 标记为 SUCCEEDED。"""
        service = TaskService(db_session)
        task = await _create_test_task(db_session, task_id="task_s2")
        try:
            step = await service.start_step(task.task_id, StepType.PLAN_GENERATE)
            await service.complete_step(task.task_id, step.step_id, output_ref="plan_123")

            from eval_agent.persistence.repositories import TaskRepository
            trepo = TaskRepository(db_session)
            steps = await trepo.list_steps(task.task_id)
            updated_step = next(s for s in steps if s.step_id == step.step_id)
            assert updated_step.status == TaskStepStatus.SUCCEEDED
            assert updated_step.output_ref == "plan_123"
            assert updated_step.completed_at is not None
        finally:
            await _cleanup_task(db_session, task.task_id)

    @pytest.mark.asyncio
    async def test_cannot_start_step_on_terminal_task(self, db_session):
        """终止状态的 task 不能开始新步骤。"""
        service = TaskService(db_session)
        task = await _create_test_task(
            db_session, task_id="task_term", status=TaskStatus.COMPLETED
        )
        try:
            with pytest.raises(ValueError, match="已终止"):
                await service.start_step(task.task_id, StepType.PLAN_GENERATE)
        finally:
            await _cleanup_task(db_session, task.task_id)

    @pytest.mark.asyncio
    async def test_interview_step_status_is_running(self, db_session):
        """面试类步骤（如 answer_analyze）task 进入 RUNNING。"""
        service = TaskService(db_session)
        task = await _create_test_task(db_session, task_id="task_s3", status=TaskStatus.WAITING_CANDIDATE)
        try:
            await service.start_step(task.task_id, StepType.ANSWER_ANALYZE)
            from eval_agent.persistence.repositories import TaskRepository
            trepo = TaskRepository(db_session)
            updated = await trepo.get(task.task_id)
            assert updated.status == TaskStatus.RUNNING
        finally:
            await _cleanup_task(db_session, task.task_id)


# =============================================================================
# fail_step 测试
# =============================================================================


class TestFailStep:
    """测试失败处理逻辑。"""

    @pytest.mark.asyncio
    async def test_key_step_failure_enters_failed(self, db_session):
        """关键步骤失败 → task 进入 FAILED。"""
        service = TaskService(db_session)
        task = await _create_test_task(db_session, task_id="task_f1")
        try:
            step = await service.start_step(task.task_id, StepType.PLAN_GENERATE)
            error = TaskError(
                error_code=ErrorCode.PLAN_GENERATION_FAILED,
                error_category=ErrorCategory.PLANNING,
                user_message="计划生成失败",
                retryable=True,
                recover_action=RecoverAction.RETRY_STEP,
            )
            failure = await service.fail_step(task.task_id, step.step_id, error)

            # task 进入 FAILED
            from eval_agent.persistence.repositories import TaskRepository
            trepo = TaskRepository(db_session)
            updated = await trepo.get(task.task_id)
            assert updated.status == TaskStatus.FAILED
            assert updated.error_code == ErrorCode.PLAN_GENERATION_FAILED.value

            # failure record 被创建
            assert failure.failure_id.startswith("fail_")
            assert failure.retryable is True
        finally:
            await _cleanup_task(db_session, task.task_id)

    @pytest.mark.asyncio
    async def test_non_key_step_enters_partial_failed(self, db_session):
        """非关键步骤失败 → task 进入 PARTIAL_FAILED。"""
        service = TaskService(db_session)
        task = await _create_test_task(db_session, task_id="task_f2")
        try:
            step = await service.start_step(task.task_id, StepType.PROFILE_MEMORY_UPDATE)
            error = TaskError(
                error_code=ErrorCode.PROFILE_UPDATE_FAILED,
                error_category=ErrorCategory.PROFILE_MEMORY,
                user_message="画像更新失败",
                retryable=True,
                recover_action=RecoverAction.RETRY_STEP,
            )
            failure = await service.fail_step(task.task_id, step.step_id, error)

            from eval_agent.persistence.repositories import TaskRepository
            trepo = TaskRepository(db_session)
            updated = await trepo.get(task.task_id)
            assert updated.status == TaskStatus.PARTIAL_FAILED
        finally:
            await _cleanup_task(db_session, task.task_id)

    @pytest.mark.asyncio
    async def test_multiple_failures_create_separate_records(self, db_session):
        """多次失败 → 多条 failure record，互不覆盖。"""
        service = TaskService(db_session)
        task = await _create_test_task(db_session, task_id="task_f3")
        try:
            step = await service.start_step(task.task_id, StepType.PLAN_GENERATE)
            e1 = TaskError(
                error_code=ErrorCode.PLAN_GENERATION_FAILED,
                error_category=ErrorCategory.PLANNING,
                user_message="第一次失败",
                retryable=True,
                recover_action=RecoverAction.RETRY_STEP,
            )
            await service.fail_step(task.task_id, step.step_id, e1)

            # 重试
            await service.retry_step(task.task_id, step.step_id, "admin")
            e2 = TaskError(
                error_code=ErrorCode.MODEL_SCHEMA_INVALID,
                error_category=ErrorCategory.LLM_SCHEMA,
                user_message="第二次失败(schema)",
                retryable=True,
                recover_action=RecoverAction.RETRY_STEP,
            )
            await service.retry_failed(task.task_id, step.step_id, e2)

            from eval_agent.persistence.repositories import TaskFailureRepository
            frepo = TaskFailureRepository(db_session)
            failures = await frepo.list_by_task(task.task_id)
            # 应有 2 条记录
            assert len(failures) == 2
            # 第二条关联第一条
            assert failures[1].retry_of_failure_id == failures[0].failure_id
        finally:
            await _cleanup_task(db_session, task.task_id)


# =============================================================================
# retry_step 测试
# =============================================================================


class TestRetryStep:
    """测试重试逻辑。"""

    @pytest.mark.asyncio
    async def test_retry_sets_retrying_status(self, db_session):
        """retry_step 将 task 设为 RETRYING。"""
        service = TaskService(db_session)
        task = await _create_test_task(db_session, task_id="task_r1")
        try:
            step = await service.start_step(task.task_id, StepType.PLAN_GENERATE)
            error = TaskError(
                error_code=ErrorCode.PLAN_GENERATION_FAILED,
                error_category=ErrorCategory.PLANNING,
                user_message="失败",
                retryable=True,
                recover_action=RecoverAction.RETRY_STEP,
            )
            await service.fail_step(task.task_id, step.step_id, error)

            # 重试
            updated = await service.retry_step(task.task_id, step.step_id, "admin")
            assert updated.status == TaskStatus.RETRYING
            assert updated.retry_count == 1
        finally:
            await _cleanup_task(db_session, task.task_id)

    @pytest.mark.asyncio
    async def test_retry_succeeded_restores_task(self, db_session):
        """retry_succeeded 将 task 恢复为可继续状态。"""
        service = TaskService(db_session)
        task = await _create_test_task(db_session, task_id="task_r2")
        try:
            step = await service.start_step(task.task_id, StepType.PLAN_GENERATE)
            error = TaskError(
                error_code=ErrorCode.PLAN_GENERATION_FAILED,
                error_category=ErrorCategory.PLANNING,
                user_message="失败",
                retryable=True,
                recover_action=RecoverAction.RETRY_STEP,
            )
            await service.fail_step(task.task_id, step.step_id, error)
            await service.retry_step(task.task_id, step.step_id, "admin")
            await service.retry_succeeded(task.task_id, step.step_id)

            from eval_agent.persistence.repositories import TaskRepository, TaskFailureRepository
            trepo = TaskRepository(db_session)
            updated = await trepo.get(task.task_id)
            # 恢复为 PREPARING（plan_generate 属于准备阶段）
            assert updated.status == TaskStatus.PREPARING
            # error 信息已清除
            assert updated.error_code is None

            # failure record 已 resolved
            frepo = TaskFailureRepository(db_session)
            failures = await frepo.list_by_task(task.task_id)
            assert failures[-1].resolved_at is not None
        finally:
            await _cleanup_task(db_session, task.task_id)

    @pytest.mark.asyncio
    async def test_cannot_retry_exceeded_limit(self, db_session):
        """超过最大重试次数后不能重试（直接测试 retry_step 拒绝逻辑）。"""
        service = TaskService(db_session)
        # 先创建 task，正常开始和失败
        task = await _create_test_task(db_session, task_id="task_r3", status=TaskStatus.TASK_CREATED)
        try:
            step = await service.start_step(task.task_id, StepType.PLAN_GENERATE)
            error = TaskError(
                error_code=ErrorCode.PLAN_GENERATION_FAILED,
                error_category=ErrorCategory.PLANNING,
                user_message="失败",
                retryable=True,
                recover_action=RecoverAction.RETRY_STEP,
            )
            await service.fail_step(task.task_id, step.step_id, error)
            # 手动把 retry_count 提到上限
            from eval_agent.persistence.repositories import TaskRepository
            trepo = TaskRepository(db_session)
            for _ in range(task.max_retries):
                await trepo.increment_retry(task.task_id)
            # 现在 retry_count >= max_retries, can_retry 返回 False
            with pytest.raises(ValueError, match="最大重试次数"):
                await service.retry_step(task.task_id, step.step_id, "admin")
        finally:
            await _cleanup_task(db_session, task.task_id)


# =============================================================================
# resolve_failure 测试
# =============================================================================


class TestResolveFailure:
    """测试管理员手动解决失败。"""

    @pytest.mark.asyncio
    async def test_resolve_failure_marks_resolved(self, db_session):
        """resolve_failure 标记 resolved_at 和 resolution。"""
        service = TaskService(db_session)
        task = await _create_test_task(db_session, task_id="task_res1")
        try:
            step = await service.start_step(task.task_id, StepType.PLAN_GENERATE)
            error = TaskError(
                error_code=ErrorCode.PLAN_GENERATION_FAILED,
                error_category=ErrorCategory.PLANNING,
                user_message="失败",
                retryable=False,
                recover_action=RecoverAction.EDIT_MODEL_CONFIG,
            )
            failure = await service.fail_step(task.task_id, step.step_id, error)

            await service.resolve_failure(
                failure.failure_id,
                resolution="修改了模型配置，重新创建了面试",
                resolved_by="admin_1",
            )

            from eval_agent.persistence.repositories import TaskFailureRepository
            frepo = TaskFailureRepository(db_session)
            resolved = await frepo.get(failure.failure_id)
            assert resolved.resolved_at is not None
            assert "修改了模型配置" in (resolved.resolution or "")
        finally:
            await _cleanup_task(db_session, task.task_id)
