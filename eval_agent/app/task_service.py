"""
TaskService — 任务状态机编排层。

负责 InterviewTask 和 InterviewTaskStep 的生命周期管理、失败记录和重试。
是 Service 层最核心的组件之一。

职责：
- 步骤开始(start_step)：校验当前状态，创建 step，更新 task 进度
- 步骤完成(complete_step)：标记 step 成功，更新 task 进度
- 步骤失败(fail_step)：标记失败，区分关键/非关键步骤，写入 TaskFailureRecord
- 步骤重试(retry_step)：显式重试，不覆盖旧 failure record
- 失败解决(resolve_failure)：管理员确认问题已解决

规则（来自设计文档 §7.3.2）：
- 关键步骤失败 → task 进入 FAILED
- 非关键步骤失败 → task 进入 PARTIAL_FAILED
- 重试必须先进入 RETRYING，成功后回到失败前所处阶段
- 每次失败创建一条新 TaskFailureRecord，不覆盖旧记录
- 所有状态变化写入 AgentEvent
"""

from __future__ import annotations

from datetime import datetime, UTC
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from eval_agent.domain.enums import (
    ErrorCode,
    EventType,
    StepType,
    TaskStatus,
    TaskStepStatus,
    is_key_step,
)
from eval_agent.domain.errors import TaskError
from eval_agent.domain.events import (
    task_failed,
    task_failure_resolved,
    task_partial_failed,
    task_retry_failed,
    task_retry_started,
    task_retry_succeeded,
    task_step_completed,
    task_step_failed,
    task_step_started,
)
from eval_agent.domain.models import (
    AgentEvent,
    InterviewTask,
    InterviewTaskStep,
    TaskFailureRecord,
    new_id,
)
from eval_agent.persistence.repositories import (
    EventRepository,
    TaskFailureRepository,
    TaskRepository,
)


class TaskService:
    """
    任务状态机服务。

    管理 InterviewTask + InterviewTaskStep 的完整生命周期。
    所有状态变更必须通过此服务，不能由 Controller 或 Agent 直接操作。

    用法：
        service = TaskService(db_session)
        step = await service.start_step("task_123", StepType.PLAN_GENERATE)
        try:
            # 执行业务逻辑...
            await service.complete_step("task_123", step.step_id, output_ref="plan_456")
        except Exception as e:
            error = planning_failed(str(e))  # 映射为 TaskError
            await service.fail_step("task_123", step.step_id, error)
    """

    def __init__(self, session: AsyncSession):
        """
        初始化 TaskService。

        Args:
            session: SQLAlchemy 异步会话，由调用方管理事务边界。
        """
        self._session = session
        self._task_repo = TaskRepository(session)
        self._failure_repo = TaskFailureRepository(session)
        self._event_repo = EventRepository(session)

    # =========================================================================
    # start_step: 开始执行一个步骤
    # =========================================================================

    async def start_step(
        self,
        task_id: str,
        step_type: StepType,
    ) -> InterviewTaskStep:
        """
        开始执行指定 task 的一个步骤。

        流程：
        1. 校验 task 存在且不在终止状态
        2. 创建 InterviewTaskStep（状态 RUNNING）
        3. 更新 task 的 current_step 和 status（根据 step_type 所属阶段设置）
        4. 写入 AgentEvent（task_step_started）

        Args:
            task_id: 所属 task ID。
            step_type: 步骤类型枚举值。

        Returns:
            新创建的 InterviewTaskStep 实例（status=RUNNING）。

        Raises:
            ValueError: task 不存在或已终止。
        """
        # Step 1: 校验 task 存在且可继续
        task = await self._task_repo.get(task_id)
        if task is None:
            raise ValueError(f"Task 不存在: {task_id}")

        # 终止状态的 task 不能再开始新步骤
        from eval_agent.domain.enums import TERMINAL_TASK_STATUSES, is_key_step
        if task.status in TERMINAL_TASK_STATUSES:
            raise ValueError(
                f"Task 已终止 (status={task.status.value})，不能开始新步骤"
            )

        # Step 2: 创建 step 并立即置为 RUNNING 状态
        # step 在创建的同时就开始执行，没有单独的 "创建后等待" 阶段
        step = InterviewTaskStep(
            step_id=new_id("step"),
            workspace_id=task.workspace_id,
            task_id=task_id,
            step_type=step_type,
            status=TaskStepStatus.RUNNING,
            started_at=datetime.now(UTC),
        )
        await self._task_repo.append_step(step)

        # Step 3: 更新 task 的 current_step 和 status
        # 根据步骤类型确定 task 应处于的阶段
        task_status = self._task_status_for_step(step_type)
        await self._task_repo.update_status(
            task_id,
            status=task_status,
            current_step=step_type.value,
        )

        # Step 4: 写入审计事件（不包含业务敏感信息）
        event = task_step_started(
            event_id=new_id("evt"),
            workspace_id=task.workspace_id,
            interview_id=task.interview_id,
            attempt_id=task.attempt_id,
            task_id=task_id,
            step_id=step.step_id,
            step_type=step_type.value,
        )
        await self._event_repo.append(event)

        return step

    @staticmethod
    def _task_status_for_step(step_type: StepType) -> TaskStatus:
        """
        根据步骤类型决定 task 应进入的阶段状态。

        准备类步骤 → PREPARING
        面试类步骤 → RUNNING
        评估类步骤 → EVALUATING
        画像更新步骤 → 不改变状态（保持 EVALUATING）

        Args:
            step_type: 步骤类型。

        Returns:
            对应的 TaskStatus。
        """
        # 准备阶段步骤
        preparing_steps = {
            StepType.MODEL_CONFIG_VALIDATE,
            StepType.RESUME_PARSE,
            StepType.JD_PARSE,
            StepType.CANDIDATE_MATCH,
            StepType.PLAN_GENERATE,
        }
        if step_type in preparing_steps:
            return TaskStatus.PREPARING

        # 面试阶段步骤
        interviewing_steps = {
            StepType.ANSWER_ANALYZE,
            StepType.FOLLOWUP_GENERATE,
            StepType.EVIDENCE_COLLECT,
        }
        if step_type in interviewing_steps:
            return TaskStatus.RUNNING

        # 评估阶段步骤
        if step_type in (StepType.EVALUATION, StepType.REPORT_GENERATE):
            return TaskStatus.EVALUATING

        # profile_memory_update 等非关键步骤，不改变 task 当前阶段
        return TaskStatus.EVALUATING

    # =========================================================================
    # complete_step: 标记步骤成功完成
    # =========================================================================

    async def complete_step(
        self,
        task_id: str,
        step_id: str,
        output_ref: str | None = None,
    ) -> None:
        """
        标记一个步骤成功完成。

        流程：
        1. 检查 step 当前状态是否为 RUNNING（不允许跨状态标记）
        2. 更新 step 状态为 SUCCEEDED，记录完成时间和产出引用
        3. 如果 task 的 failed_step_id 与此 step 相同，清除失败标记
        4. 写入 AgentEvent（task_step_completed）

        Args:
            task_id: 所属 task ID。
            step_id: 要完成的 step ID。
            output_ref: 步骤产出的引用 key（如 plan_id / report_id），可选。
        """
        # Step 1: 获取 task 和 step
        task = await self._task_repo.get(task_id)
        if task is None:
            raise ValueError(f"Task 不存在: {task_id}")

        steps = await self._task_repo.list_steps(task_id)
        step = next((s for s in steps if s.step_id == step_id), None)
        if step is None:
            raise ValueError(f"Step 不存在: {step_id}")

        if step.status != TaskStepStatus.RUNNING:
            raise ValueError(
                f"Step 当前状态为 {step.status.value}，不能标记为完成"
            )

        # Step 2: 更新 step 状态
        step.status = TaskStepStatus.SUCCEEDED
        step.completed_at = datetime.now(UTC)
        step.output_ref = output_ref
        await self._task_repo.update_step(step)

        # Step 3: 如果 task 之前记录的失败 step 就是这个 step，重试成功后清除
        if task.failed_step_id == step_id:
            await self._task_repo.clear_failure(task_id)

        # Step 4: 写入审计事件
        elapsed_ms = (
            int((step.completed_at - step.started_at).total_seconds() * 1000)
            if step.completed_at and step.started_at
            else 0
        )
        event = task_step_completed(
            event_id=new_id("evt"),
            workspace_id=task.workspace_id,
            interview_id=task.interview_id,
            attempt_id=task.attempt_id,
            task_id=task_id,
            step_id=step_id,
            step_type=step.step_type.value,
            output_ref=output_ref,
            elapsed_ms=elapsed_ms,
        )
        await self._event_repo.append(event)

    # =========================================================================
    # fail_step: 标记步骤失败
    # =========================================================================

    async def fail_step(
        self,
        task_id: str,
        step_id: str | None,
        error: TaskError,
    ) -> TaskFailureRecord:
        """
        标记一个步骤失败。

        这是 TaskService 最核心的方法，因为涉及状态判断逻辑：
        - 关键步骤 → task 进入 FAILED
        - 非关键步骤 → task 进入 PARTIAL_FAILED
        - 更新 step 状态为 FAILED
        - 创建 TaskFailureRecord
        - 写入 AgentEvent

        流程：
        1. 获取 task，记录失败前的状态
        2. 判断是否为关键步骤
        3. 更新 step 状态为 FAILED（如果 step_id 有效）
        4. 更新 task：设置 error_code/error_message/failed_step_id/status
        5. 创建 TaskFailureRecord（新增，不覆盖旧记录）
        6. 写入 AgentEvent

        Args:
            task_id: 所属 task ID。
            step_id: 失败的 step ID（可选，如果没有具体 step 可传 None）。
            error: 归一化后的 TaskError（包含错误码、分类、可重试性）。

        Returns:
            新创建的 TaskFailureRecord。

        Raises:
            ValueError: task 不存在或已终止。
        """
        # Step 1: 获取 task，记录失败前状态
        task = await self._task_repo.get(task_id)
        if task is None:
            raise ValueError(f"Task 不存在: {task_id}")

        if task.status in (TaskStatus.ABANDONED, TaskStatus.EXPIRED, TaskStatus.CANCELLED):
            raise ValueError(
                f"Task 已终止 (status={task.status.value})，不能记录失败"
            )

        task_status_before = task.status.value

        # Step 2: 判断步骤是否为关键步骤
        # 确定 step_type：优先从 step 记录中获取，其次从参数
        step_type = None
        if step_id:
            steps = await self._task_repo.list_steps(task_id)
            step = next((s for s in steps if s.step_id == step_id), None)
            if step:
                step_type = step.step_type
                # 更新 step 状态为 FAILED
                step.status = TaskStepStatus.FAILED
                step.error_code = error.error_code.value
                step.error_category = error.error_category.value
                step.error_message = error.user_message
                await self._task_repo.update_step(step)

        # 根据 step_type 判断是关键还是非关键失败
        is_critical = step_type is not None and is_key_step(step_type)
        # 如果没有 step_type（step_id 无效），默认按关键失败处理
        if step_type is None:
            is_critical = True

        new_task_status = TaskStatus.FAILED if is_critical else TaskStatus.PARTIAL_FAILED

        task_status_after = new_task_status.value

        # Step 3: 更新 task 的失败信息
        await self._task_repo.mark_failed(
            task_id=task_id,
            status=new_task_status.value,
            failed_step_id=step_id,
            error_code=error.error_code.value,
            error_message=error.user_message,
            error_detail_json=error.safe_detail_json,
        )

        # Step 4: 创建 TaskFailureRecord
        failure = TaskFailureRecord(
            failure_id=new_id("fail"),
            workspace_id=task.workspace_id,
            task_id=task_id,
            step_id=step_id,
            interview_id=task.interview_id,
            attempt_id=task.attempt_id,
            step_type=step_type.value if step_type else None,
            error_code=error.error_code,
            error_category=error.error_category,
            user_message=error.user_message,
            technical_message=error.technical_message,
            retryable=error.retryable,
            recover_action=error.recover_action,
            raw_error_ref=error.raw_error_ref,
            task_status_before=task_status_before,
            task_status_after=task_status_after,
        )
        await self._failure_repo.append(failure)

        # Step 5: 写入 AgentEvent
        # 区分关键失败和非关键失败的事件类型
        if is_critical:
            event = task_failed(
                event_id=new_id("evt"),
                workspace_id=task.workspace_id,
                interview_id=task.interview_id,
                attempt_id=task.attempt_id,
                task_id=task_id,
                error_code=error.error_code.value,
            )
        else:
            event = task_partial_failed(
                event_id=new_id("evt"),
                workspace_id=task.workspace_id,
                interview_id=task.interview_id,
                attempt_id=task.attempt_id,
                task_id=task_id,
                error_code=error.error_code.value,
            )
        await self._event_repo.append(event)

        # 同时写入 step_failed 事件（更细粒度）
        event_detail = task_step_failed(
            event_id=new_id("evt"),
            workspace_id=task.workspace_id,
            interview_id=task.interview_id,
            attempt_id=task.attempt_id,
            task_id=task_id,
            step_id=step_id,
            step_type=step_type.value if step_type else None,
            failure_id=failure.failure_id,
            error_code=error.error_code.value,
            error_category=error.error_category.value,
            retryable=error.retryable,
            task_status_before=task_status_before,
            task_status_after=task_status_after,
        )
        await self._event_repo.append(event_detail)

        return failure

    # =========================================================================
    # retry_step: 重试失败步骤
    # =========================================================================

    async def retry_step(
        self,
        task_id: str,
        step_id: str,
        requested_by: str,
    ) -> InterviewTask:
        """
        重试一个失败的步骤。

        流程：
        1. 校验 task 处于 FAILED 或 PARTIAL_FAILED 状态
        2. 校验 retry_count < max_retries
        3. 递增 retry_count
        4. 将 task 状态设为 RETRYING
        5. 将 step 状态设为 RETRYING
        6. 写入 AgentEvent（task_retry_started）

        注意：此方法只做「准备重试」的动作，不实际执行业务逻辑。
        调用方拿到返回的 task 后，应根据 task.status 回到失败前所处阶段重新执行业务逻辑。

        Args:
            task_id: task ID。
            step_id: 要重试的 step ID。
            requested_by: 重试发起者（admin_user_id 或 "system"）。

        Returns:
            更新后的 InterviewTask。

        Raises:
            ValueError: task 不在可重试状态或超过最大重试次数。
        """
        # Step 1: 校验 task
        task = await self._task_repo.get(task_id)
        if task is None:
            raise ValueError(f"Task 不存在: {task_id}")

        if not task.can_retry:
            if task.retry_count >= task.max_retries:
                raise ValueError(
                    f"已达到最大重试次数 ({task.max_retries})，无法重试"
                )
            raise ValueError(
                f"Task 当前状态为 {task.status.value}，不能重试"
            )

        # Step 2: 确定要重试的步骤类型
        steps = await self._task_repo.list_steps(task_id)
        step = next((s for s in steps if s.step_id == step_id), None)
        if step is None:
            raise ValueError(f"Step 不存在: {step_id}")

        step_type = step.step_type

        # Step 3: 递增重试计数并更新 task 状态为 RETRYING
        new_retry_count = await self._task_repo.increment_retry(task_id)
        await self._task_repo.update_status(
            task_id,
            status=TaskStatus.RETRYING,
            current_step=step_type.value if step_type else "",
        )

        # Step 4: 更新 step 状态为 RETRYING
        step.status = TaskStepStatus.RETRYING
        step.retry_count += 1
        # 清除上次的错误信息，准备重新执行
        step.error_code = None
        step.error_category = None
        step.error_message = None
        await self._task_repo.update_step(step)

        # Step 5: 写入审计事件
        event = task_retry_started(
            event_id=new_id("evt"),
            workspace_id=task.workspace_id,
            interview_id=task.interview_id,
            attempt_id=task.attempt_id,
            task_id=task_id,
            step_id=step_id,
            step_type=step_type.value if step_type else "",
            requested_by=requested_by,
        )
        await self._event_repo.append(event)

        # 重新获取更新后的 task
        return await self._task_repo.get(task_id)

    async def retry_succeeded(
        self,
        task_id: str,
        step_id: str,
    ) -> None:
        """
        标记重试成功。

        在业务逻辑成功执行后调用此方法，恢复 task 到可继续状态。

        流程：
        1. 将 step 状态从 RETRYING 改为 SUCCEEDED
        2. 将 task 状态恢复到失败前所处阶段（清除 FAILED 状态）
        3. 清除 task 上的 failed_step_id、error_code、error_message
        4. 将对应的 TaskFailureRecord 标记为 resolved
        5. 写入 AgentEvent（task_retry_succeeded）

        Args:
            task_id: task ID。
            step_id: 重试成功的 step ID。
        """
        task = await self._task_repo.get(task_id)
        if task is None:
            raise ValueError(f"Task 不存在: {task_id}")

        steps = await self._task_repo.list_steps(task_id)
        step = next((s for s in steps if s.step_id == step_id), None)
        if step is None:
            raise ValueError(f"Step 不存在: {step_id}")

        # 恢复 step 状态
        step.status = TaskStepStatus.SUCCEEDED
        step.completed_at = datetime.now(UTC)
        await self._task_repo.update_step(step)

        # 恢复 task：清除失败状态，回到 current_step 对应阶段
        await self._task_repo.clear_failure(task_id)
        step_type = step.step_type
        recovery_status = (
            self._task_status_for_step(step_type) if step_type else TaskStatus.RUNNING
        )
        await self._task_repo.update_status(
            task_id,
            status=recovery_status,
            current_step=step_type.value if step_type else "",
        )

        # 标记最近的 failure record 为 resolved
        failures = await self._failure_repo.list_by_task(task_id)
        # 找到最近一条与这个 step 相关的未 resolve 的 failure record
        unresolved = [
            f for f in failures
            if f.step_id == step_id and f.resolved_at is None
        ]
        if unresolved:
            latest = unresolved[-1]  # 最近一条
            await self._failure_repo.mark_resolved(
                latest.failure_id,
                resolution=f"重试成功 (retried by system, retry #{task.retry_count})",
            )

        # 写入事件
        event = task_retry_succeeded(
            event_id=new_id("evt"),
            workspace_id=task.workspace_id,
            interview_id=task.interview_id,
            attempt_id=task.attempt_id,
            task_id=task_id,
            step_id=step_id,
            step_type=step_type.value if step_type else "",
        )
        await self._event_repo.append(event)

    async def retry_failed(
        self,
        task_id: str,
        step_id: str,
        error: TaskError,
    ) -> TaskFailureRecord:
        """
        标记重试失败。

        重试失败不等同于初次失败：
        - 要记录新 failure record，并设置 retry_of_failure_id 指向之前的 failure
        - task 重新回到 FAILED / PARTIAL_FAILED 状态

        Args:
            task_id: task ID。
            step_id: 重试失败的 step ID。
            error: 新的错误信息。

        Returns:
            新创建的 TaskFailureRecord。
        """
        task = await self._task_repo.get(task_id)
        if task is None:
            raise ValueError(f"Task 不存在: {task_id}")

        # 找到最近的未 resolve 的 failure record（当前正在重试的目标）
        failures = await self._failure_repo.list_by_task(task_id)
        previous_failure_id = None
        unresolved = [f for f in failures if f.resolved_at is None]
        if unresolved:
            previous_failure_id = unresolved[-1].failure_id

        task_status_before = TaskStatus.RETRYING.value

        # 判断关键/非关键
        steps = await self._task_repo.list_steps(task_id)
        step = next((s for s in steps if s.step_id == step_id), None)
        step_type = step.step_type if step else None
        is_critical = step_type is not None and is_key_step(step_type)
        new_task_status = TaskStatus.FAILED if is_critical else TaskStatus.PARTIAL_FAILED

        # 更新 task 状态
        await self._task_repo.mark_failed(
            task_id=task_id,
            status=new_task_status.value,
            failed_step_id=step_id,
            error_code=error.error_code.value,
            error_message=error.user_message,
        )

        # 更新 step 状态
        if step:
            step.status = TaskStepStatus.FAILED
            step.error_code = error.error_code.value
            step.error_message = error.user_message
            await self._task_repo.update_step(step)

        # 创建新的 failure record（通过 retry_of_failure_id 关联旧记录）
        failure = TaskFailureRecord(
            failure_id=new_id("fail"),
            workspace_id=task.workspace_id,
            task_id=task_id,
            step_id=step_id,
            interview_id=task.interview_id,
            attempt_id=task.attempt_id,
            step_type=step_type.value if step_type else None,
            error_code=error.error_code,
            error_category=error.error_category,
            user_message=error.user_message,
            technical_message=error.technical_message,
            retryable=error.retryable,
            recover_action=error.recover_action,
            raw_error_ref=error.raw_error_ref,
            task_status_before=task_status_before,
            task_status_after=new_task_status.value,
            retry_of_failure_id=previous_failure_id,  # 关联旧 failure record
        )
        await self._failure_repo.append(failure)

        # 写入事件
        event = task_retry_failed(
            event_id=new_id("evt"),
            workspace_id=task.workspace_id,
            interview_id=task.interview_id,
            attempt_id=task.attempt_id,
            task_id=task_id,
            step_id=step_id,
            step_type=step_type.value if step_type else "",
            failure_id=failure.failure_id,
        )
        await self._event_repo.append(event)

        return failure

    # =========================================================================
    # resolve_failure: 管理员手动解决失败
    # =========================================================================

    async def resolve_failure(
        self,
        failure_id: str,
        resolution: str,
        resolved_by: str,
    ) -> None:
        """
        管理员手动标记一条失败记录为已解决。

        用于：
        - 管理员修改模型配置后无需重试（直接重新创建面试）
        - 管理员确认非关键步骤可忽略
        - 管理员通过其他方式解决了问题

        流程：
        1. 获取 failure record
        2. 标记 resolved_at 和 resolution
        3. 写入 AgentEvent

        Args:
            failure_id: 要解决的 failure ID。
            resolution: 解决方案描述。
            resolved_by: 解决者（admin_user_id）。
        """
        failure = await self._failure_repo.get(failure_id)
        if failure is None:
            raise ValueError(f"Failure record 不存在: {failure_id}")

        await self._failure_repo.mark_resolved(failure_id, resolution)

        event = task_failure_resolved(
            event_id=new_id("evt"),
            workspace_id=failure.workspace_id,
            interview_id=failure.interview_id,
            attempt_id=failure.attempt_id,
            task_id=failure.task_id,
            failure_id=failure_id,
            resolution=resolution,
            resolved_by=resolved_by,
        )
        await self._event_repo.append(event)
