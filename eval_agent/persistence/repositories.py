"""
Repository 层 — 封装所有 PostgreSQL 数据访问。

每个 Repository 对应一张或一组关联表，提供 CRUD + 查询操作。
使用 SQLAlchemy async session + 原生 SQL（text()），
查询结果映射到 Pydantic 领域模型。

设计规则：
- 所有查询必须带 workspace_id（候选人 token 入口除外）
- token 入口先通过 candidate_token_hash 找 session，再进入 workspace 上下文
- Repository 不调用 LLM，不包含业务状态判断
- Repository 不直接抛出底层异常，通过 TaskError 归一化
"""

from __future__ import annotations

from datetime import datetime, UTC
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from eval_agent.domain.enums import (
    AttemptStatus,
    SessionStatus,
    TaskStatus,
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
    KnowledgeContext,
    KnowledgeRequest,
    LLMModelConfig,
    ProfileUpdateSuggestion,
    ResumeDocument,
    ResumeProfile,
    TaskFailureRecord,
    Workspace,
    new_id,
)


# =============================================================================
# 内部辅助：JSON 字段序列化
# =============================================================================


def _json_default(obj: Any) -> Any:
    """
    将 Pydantic 模型或 domain 枚举转为 JSON 可序列化的值。

    Args:
        obj: 待序列化的值。

    Returns:
        可 JSON 序列化的 Python 原生对象。
    """
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    raise TypeError(f"不可序列化的类型: {type(obj)}")


def _to_json(obj: Any) -> str:
    """将 Pydantic 模型序列化为 JSON 字符串（使用 return 而非 import 的 json 模块）。"""
    import json as _json_module
    return _json_module.dumps(obj, default=_json_default, ensure_ascii=False)


def _from_json(json_str: str | None, cls):
    """
    从 JSON 字符串反序列化为 Pydantic 模型。

    Args:
        json_str: JSON 字符串或 None。
        cls: 目标 Pydantic 类。

    Returns:
        反序列化后的模型实例或 None。
    """
    if not json_str:
        return None
    import json as _json_module
    data = _json_module.loads(json_str)
    return cls(**data)


# =============================================================================
# WorkspaceRepository
# =============================================================================


class WorkspaceRepository:
    """
    工作区数据访问。

    自部署模式下通常只有一个 default workspace。
    托管服务模式下每个用户/团队对应一个 workspace。
    """

    def __init__(self, session: AsyncSession):
        """
        Args:
            session: SQLAlchemy 异步会话。
        """
        self._s = session

    async def create(self, ws: Workspace) -> Workspace:
        """
        创建 workspace。

        Args:
            ws: Workspace 领域对象。

        Returns:
            创建后的 Workspace（含自动生成的 created_at 等）。
        """
        await self._s.execute(
            text("""
                INSERT INTO workspaces
                (workspace_id, name, owner_user_id, deployment_mode, plan,
                 public_base_url, allow_user_model_config, allow_platform_model_config)
                VALUES (:wid, :name, :oid, :dm, :plan,
                        :pbu, :aumc, :apmc)
            """),
            {
                "wid": ws.workspace_id,
                "name": ws.name,
                "oid": ws.owner_user_id,
                "dm": ws.deployment_mode,
                "plan": ws.plan,
                "pbu": ws.public_base_url,
                "aumc": ws.allow_user_model_config,
                "apmc": ws.allow_platform_model_config,
            },
        )
        await self._s.commit()
        return ws

    async def get(self, workspace_id: str) -> Workspace | None:
        """
        按 ID 查找 workspace。

        Args:
            workspace_id: workspace 唯一 ID。

        Returns:
            Workspace 或 None。
        """
        result = await self._s.execute(
            text("SELECT * FROM workspaces WHERE workspace_id = :wid"),
            {"wid": workspace_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return Workspace(**row._mapping)

    async def get_default(self) -> Workspace | None:
        """
        获取自部署模式下的 default workspace。

        自部署模式启动时应确保存在一个名为 'default' 的 workspace。

        Returns:
            Workspace 或 None（首次启动时可能不存在）。
        """
        result = await self._s.execute(
            text("""
                SELECT * FROM workspaces
                WHERE workspace_id = 'default'
                LIMIT 1
            """)
        )
        row = result.fetchone()
        if row is None:
            return None
        return Workspace(**row._mapping)


# =============================================================================
# ModelConfigRepository
# =============================================================================


class ModelConfigRepository:
    """
    模型配置数据访问。

    API Key 加密存储，查询返回时 masked_key 脱敏。
    """

    def __init__(self, session: AsyncSession):
        self._s = session

    async def create(self, config: LLMModelConfig) -> LLMModelConfig:
        """
        创建模型配置（api_key 已加密）。

        Args:
            config: LLMModelConfig 领域对象，encrypted_api_key 已填写加密值。

        Returns:
            创建后的 LLMModelConfig。
        """
        await self._s.execute(
            text("""
                INSERT INTO llm_model_configs
                (model_config_id, workspace_id, owner_user_id, display_name,
                 provider_type, config_source, base_url, model,
                 encrypted_api_key, status)
                VALUES (:mcid, :wid, :oid, :dn, :pt, :cs, :bu, :m, :eak, :st)
            """),
            {
                "mcid": config.model_config_id,
                "wid": config.workspace_id,
                "oid": config.owner_user_id,
                "dn": config.display_name,
                "pt": config.provider_type,
                "cs": config.config_source,
                "bu": config.base_url,
                "m": config.model,
                "eak": config.encrypted_api_key,
                "st": config.status,
            },
        )
        await self._s.commit()
        return config

    async def get(self, model_config_id: str) -> LLMModelConfig | None:
        """
        按 ID 查找模型配置（不校验 workspace，由调用方控制）。

        Args:
            model_config_id: 模型配置唯一 ID。

        Returns:
            LLMModelConfig 或 None。
        """
        result = await self._s.execute(
            text("SELECT * FROM llm_model_configs WHERE model_config_id = :id"),
            {"id": model_config_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return LLMModelConfig(**row._mapping)

    async def list_by_workspace(
        self, workspace_id: str
    ) -> list[LLMModelConfig]:
        """
        列出某 workspace 下所有模型配置。

        Args:
            workspace_id: workspace ID。

        Returns:
            LLMModelConfig 列表。
        """
        result = await self._s.execute(
            text("""
                SELECT * FROM llm_model_configs
                WHERE workspace_id = :wid
                ORDER BY created_at DESC
            """),
            {"wid": workspace_id},
        )
        return [LLMModelConfig(**row._mapping) for row in result.fetchall()]

    async def update_status(
        self,
        model_config_id: str,
        status: str,
        validated_at: datetime | None = None,
    ) -> None:
        """
        更新模型配置的验证状态。

        Args:
            model_config_id: 模型配置 ID。
            status: 新状态（VALID / INVALID）。
            validated_at: 验证时间戳。
        """
        await self._s.execute(
            text("""
                UPDATE llm_model_configs
                SET status = :st, last_validated_at = :va, updated_at = :now
                WHERE model_config_id = :id
            """),
            {
                "st": status,
                "va": validated_at,
                "now": datetime.now(UTC),
                "id": model_config_id,
            },
        )
        await self._s.commit()


# =============================================================================
# InterviewRepository
# =============================================================================


class InterviewRepository:
    """
    面试会话数据访问。

    InterviewSession 是面试资源的根对象。
    """

    def __init__(self, session: AsyncSession):
        self._s = session

    async def create(self, session_obj: InterviewSession) -> InterviewSession:
        """
        创建面试会话。

        Args:
            session_obj: InterviewSession 领域对象。

        Returns:
            创建后的 InterviewSession。
        """
        await self._s.execute(
            text("""
                INSERT INTO interview_sessions
                (interview_id, workspace_id, status, position_title,
                 candidate_name, duration_minutes, target_seniority,
                 candidate_profile_id, jd_profile_id, resume_profile_id,
                 model_config_id, plan_id, report_id, created_by,
                 candidate_token_hash, candidate_token_expires_at)
                VALUES (:iid, :wid, :st, :pt, :cn, :dm, :ts,
                        :cpi, :jdi, :rpi, :mci, :pi, :ri, :cb,
                        :cth, :cte)
            """),
            {
                "iid": session_obj.interview_id,
                "wid": session_obj.workspace_id,
                "st": session_obj.status,
                "pt": session_obj.position_title,
                "cn": session_obj.candidate_name,
                "dm": session_obj.duration_minutes,
                "ts": session_obj.target_seniority,
                "cpi": session_obj.candidate_profile_id,
                "jdi": session_obj.jd_profile_id,
                "rpi": session_obj.resume_profile_id,
                "mci": session_obj.model_config_id,
                "pi": session_obj.plan_id,
                "ri": session_obj.report_id,
                "cb": session_obj.created_by,
                "cth": session_obj.candidate_token_hash,
                "cte": session_obj.candidate_token_expires_at,
            },
        )
        await self._s.commit()
        return session_obj

    async def get(self, interview_id: str) -> InterviewSession | None:
        """
        按 ID 查找面试会话。

        Args:
            interview_id: 面试唯一 ID。

        Returns:
            InterviewSession 或 None。
        """
        result = await self._s.execute(
            text("SELECT * FROM interview_sessions WHERE interview_id = :id"),
            {"id": interview_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return InterviewSession(**row._mapping)

    async def get_by_token_hash(
        self, token_hash: str
    ) -> InterviewSession | None:
        """
        通过候选人 token 哈希查找面试会话。

        候选人入口唯一不需要 workspace_id 的查询路径。
        找到 session 后再进入 workspace 上下文进行后续操作。

        Args:
            token_hash: 候选人 token 的 SHA-256 哈希值。

        Returns:
            InterviewSession 或 None。
        """
        result = await self._s.execute(
            text("""
                SELECT * FROM interview_sessions
                WHERE candidate_token_hash = :hash
            """),
            {"hash": token_hash},
        )
        row = result.fetchone()
        if row is None:
            return None
        return InterviewSession(**row._mapping)

    async def list_by_workspace(
        self,
        workspace_id: str,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[InterviewSession]:
        """
        列出 workspace 下的面试会话列表。

        Args:
            workspace_id: workspace ID。
            status: 按状态筛选，None 表示全部。
            limit: 分页大小，默认 20。
            offset: 分页偏移。

        Returns:
            InterviewSession 列表。
        """
        if status:
            result = await self._s.execute(
                text("""
                    SELECT * FROM interview_sessions
                    WHERE workspace_id = :wid AND status = :st
                    ORDER BY created_at DESC
                    LIMIT :lim OFFSET :off
                """),
                {"wid": workspace_id, "st": status, "lim": limit, "off": offset},
            )
        else:
            result = await self._s.execute(
                text("""
                    SELECT * FROM interview_sessions
                    WHERE workspace_id = :wid
                    ORDER BY created_at DESC
                    LIMIT :lim OFFSET :off
                """),
                {"wid": workspace_id, "lim": limit, "off": offset},
            )
        return [InterviewSession(**row._mapping) for row in result.fetchall()]

    async def update_status(
        self, interview_id: str, status: SessionStatus
    ) -> None:
        """
        更新面试会话状态。

        Args:
            interview_id: 面试 ID。
            status: 新的 SessionStatus 值。
        """
        await self._s.execute(
            text("""
                UPDATE interview_sessions
                SET status = :st, updated_at = :now
                WHERE interview_id = :id
            """),
            {"st": status.value, "now": datetime.now(UTC), "id": interview_id},
        )
        await self._s.commit()

    async def update_plan_id(
        self, interview_id: str, plan_id: str
    ) -> None:
        """
        关联面试计划 ID。

        Args:
            interview_id: 面试 ID。
            plan_id: 计划 ID。
        """
        await self._s.execute(
            text("""
                UPDATE interview_sessions
                SET plan_id = :pi, updated_at = :now
                WHERE interview_id = :id
            """),
            {"pi": plan_id, "now": datetime.now(UTC), "id": interview_id},
        )
        await self._s.commit()

    async def update_report_id(
        self, interview_id: str, report_id: str
    ) -> None:
        """
        关联评估报告 ID。

        Args:
            interview_id: 面试 ID。
            report_id: 报告 ID。
        """
        await self._s.execute(
            text("""
                UPDATE interview_sessions
                SET report_id = :ri, updated_at = :now
                WHERE interview_id = :id
            """),
            {"ri": report_id, "now": datetime.now(UTC), "id": interview_id},
        )
        await self._s.commit()


# =============================================================================
# AttemptRepository
# =============================================================================


class AttemptRepository:
    """
    候选人作答尝试数据访问。

    每个 InterviewSession 可以有多个 attempt，
    但同时只能有一个 is_active=true 的 attempt。
    """

    def __init__(self, session: AsyncSession):
        self._s = session

    async def create(self, attempt: InterviewAttempt) -> InterviewAttempt:
        """
        创建 attempt。

        Args:
            attempt: InterviewAttempt 领域对象。

        Returns:
            创建后的 InterviewAttempt。
        """
        await self._s.execute(
            text("""
                INSERT INTO interview_attempts
                (attempt_id, workspace_id, interview_id, attempt_no, status,
                 is_active, ended_early, expires_at)
                VALUES (:aid, :wid, :iid, :ano, :st, :ia, :ee, :exp)
            """),
            {
                "aid": attempt.attempt_id,
                "wid": attempt.workspace_id,
                "iid": attempt.interview_id,
                "ano": attempt.attempt_no,
                "st": attempt.status.value,
                "ia": attempt.is_active,
                "ee": attempt.ended_early,
                "exp": attempt.expires_at,
            },
        )
        await self._s.commit()
        return attempt

    async def get(self, attempt_id: str) -> InterviewAttempt | None:
        """
        按 ID 查找 attempt。

        Args:
            attempt_id: attempt 唯一 ID。

        Returns:
            InterviewAttempt 或 None。
        """
        result = await self._s.execute(
            text("SELECT * FROM interview_attempts WHERE attempt_id = :id"),
            {"id": attempt_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return InterviewAttempt(**row._mapping)

    async def get_active(
        self, interview_id: str
    ) -> InterviewAttempt | None:
        """
        获取 interview 当前 active 的 attempt。

        利用部分唯一索引保证最多一个结果。

        Args:
            interview_id: 面试 ID。

        Returns:
            InterviewAttempt 或 None。
        """
        result = await self._s.execute(
            text("""
                SELECT * FROM interview_attempts
                WHERE interview_id = :iid AND is_active = true
            """),
            {"iid": interview_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return InterviewAttempt(**row._mapping)

    async def list_by_interview(
        self, interview_id: str
    ) -> list[InterviewAttempt]:
        """
        列出某面试的所有 attempt（含已废弃的）。

        Args:
            interview_id: 面试 ID。

        Returns:
            InterviewAttempt 列表，按 attempt_no 升序。
        """
        result = await self._s.execute(
            text("""
                SELECT * FROM interview_attempts
                WHERE interview_id = :iid
                ORDER BY attempt_no ASC
            """),
            {"iid": interview_id},
        )
        return [InterviewAttempt(**row._mapping) for row in result.fetchall()]

    async def update_status(
        self, attempt_id: str, status: AttemptStatus, **extra_fields
    ) -> None:
        """
        更新 attempt 状态，同时可更新额外字段。

        Args:
            attempt_id: attempt ID。
            status: 新的 AttemptStatus 值。
            **extra_fields: 额外要更新的字段名→值映射。
        """
        # 构建 SET 子句
        set_parts = ["status = :st", "updated_at = :now"]
        params: dict[str, Any] = {
            "st": status.value,
            "now": datetime.now(UTC),
            "aid": attempt_id,
        }
        for key, val in extra_fields.items():
            param_key = f"extra_{key}"
            set_parts.append(f"{key} = :{param_key}")
            params[param_key] = val

        query = f"""
            UPDATE interview_attempts
            SET {', '.join(set_parts)}
            WHERE attempt_id = :aid
        """
        await self._s.execute(text(query), params)
        await self._s.commit()

    async def deactivate(
        self, attempt_id: str, reason: str
    ) -> None:
        """
        将 active attempt 置为非 active（重开场景）。

        同时设置 abandoned_reason。

        Args:
            attempt_id: attempt ID。
            reason: 废弃原因。
        """
        await self._s.execute(
            text("""
                UPDATE interview_attempts
                SET is_active = false,
                    abandoned_reason = :reason,
                    status = :st,
                    updated_at = :now
                WHERE attempt_id = :aid
            """),
            {
                "reason": reason,
                "st": AttemptStatus.ABANDONED.value,
                "now": datetime.now(UTC),
                "aid": attempt_id,
            },
        )
        await self._s.commit()

    async def get_next_attempt_no(self, interview_id: str) -> int:
        """
        获取下一个 attempt_no（当前最大 + 1）。

        Args:
            interview_id: 面试 ID。

        Returns:
            下一个可用的 attempt 序号。
        """
        result = await self._s.execute(
            text("""
                SELECT COALESCE(MAX(attempt_no), 0) + 1
                FROM interview_attempts
                WHERE interview_id = :iid
            """),
            {"iid": interview_id},
        )
        return result.scalar_one()


# =============================================================================
# TaskRepository
# =============================================================================


class TaskRepository:
    """
    任务执行状态数据访问。

    每个 InterviewAttempt 对应一个 InterviewTask。
    """

    def __init__(self, session: AsyncSession):
        self._s = session

    async def create(self, task: InterviewTask) -> InterviewTask:
        """
        创建 task。

        Args:
            task: InterviewTask 领域对象。

        Returns:
            创建后的 InterviewTask。
        """
        await self._s.execute(
            text("""
                INSERT INTO interview_tasks
                (task_id, workspace_id, interview_id, attempt_id, status,
                 progress, retry_count, max_retries)
                VALUES (:tid, :wid, :iid, :aid, :st, :prog, :rc, :mr)
            """),
            {
                "tid": task.task_id,
                "wid": task.workspace_id,
                "iid": task.interview_id,
                "aid": task.attempt_id,
                "st": task.status.value,
                "prog": task.progress,
                "rc": task.retry_count,
                "mr": task.max_retries,
            },
        )
        await self._s.commit()
        return task

    async def get(self, task_id: str) -> InterviewTask | None:
        """
        按 ID 查找 task。

        Args:
            task_id: task 唯一 ID。

        Returns:
            InterviewTask 或 None。
        """
        result = await self._s.execute(
            text("SELECT * FROM interview_tasks WHERE task_id = :id"),
            {"id": task_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return InterviewTask(**row._mapping)

    async def get_by_attempt(self, attempt_id: str) -> InterviewTask | None:
        """
        按 attempt_id 查找关联的 task。

        Args:
            attempt_id: attempt ID。

        Returns:
            InterviewTask 或 None。
        """
        result = await self._s.execute(
            text("SELECT * FROM interview_tasks WHERE attempt_id = :aid"),
            {"aid": attempt_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return InterviewTask(**row._mapping)

    async def update_status(
        self,
        task_id: str,
        status: TaskStatus,
        *,
        current_step: str | None = None,
        progress: float | None = None,
    ) -> None:
        """
        更新 task 状态和进度。

        Args:
            task_id: task ID。
            status: 新的 TaskStatus。
            current_step: 当前步骤名。
            progress: 进度值 0.0-1.0。
        """
        set_parts = ["status = :st", "updated_at = :now"]
        params: dict[str, Any] = {
            "st": status.value,
            "now": datetime.now(UTC),
            "tid": task_id,
        }
        if current_step is not None:
            set_parts.append("current_step = :cs")
            params["cs"] = current_step
        if progress is not None:
            set_parts.append("progress = :p")
            params["p"] = progress

        await self._s.execute(
            text(f"""
                UPDATE interview_tasks
                SET {', '.join(set_parts)}
                WHERE task_id = :tid
            """),
            params,
        )
        await self._s.commit()

    async def mark_failed(
        self,
        task_id: str,
        status: str,
        failed_step_id: str | None,
        error_code: str,
        error_message: str,
        error_detail_json: dict[str, object] | None = None,
    ) -> None:
        """
        标记 task 进入失败状态。

        Args:
            task_id: task ID。
            status: 失败后状态（FAILED 或 PARTIAL_FAILED）。
            failed_step_id: 失败的 step ID。
            error_code: 统一错误码。
            error_message: 用户可见错误信息。
            error_detail_json: 安全错误详情 JSON。
        """
        import json
        await self._s.execute(
            text("""
                UPDATE interview_tasks
                SET status = :st,
                    failed_step_id = :fsi,
                    error_code = :ec,
                    error_message = :em,
                    error_detail_json = :edj,
                    last_error_at = :now,
                    updated_at = :now
                WHERE task_id = :tid
            """),
            {
                "st": status,
                "fsi": failed_step_id,
                "ec": error_code,
                "em": error_message,
                "edj": json.dumps(error_detail_json) if error_detail_json else None,
                "now": datetime.now(UTC),
                "tid": task_id,
            },
        )
        await self._s.commit()

    async def clear_failure(self, task_id: str) -> None:
        """
        清除 task 上的错误信息（重试成功后）。

        Args:
            task_id: task ID。
        """
        await self._s.execute(
            text("""
                UPDATE interview_tasks
                SET failed_step_id = NULL,
                    error_code = NULL,
                    error_message = NULL,
                    error_detail_json = NULL,
                    updated_at = :now
                WHERE task_id = :tid
            """),
            {"now": datetime.now(UTC), "tid": task_id},
        )
        await self._s.commit()

    async def increment_retry(self, task_id: str) -> int:
        """
        递增 task 重试计数并返回新值。

        Args:
            task_id: task ID。

        Returns:
            递增后的 retry_count 值。
        """
        result = await self._s.execute(
            text("""
                UPDATE interview_tasks
                SET retry_count = retry_count + 1,
                    updated_at = :now
                WHERE task_id = :tid
                RETURNING retry_count
            """),
            {"now": datetime.now(UTC), "tid": task_id},
        )
        return result.scalar_one()

    # ---- TaskStep ----

    async def append_step(self, step: InterviewTaskStep) -> None:
        """
        追加 task step 记录。

        Args:
            step: InterviewTaskStep 领域对象。
        """
        import json
        await self._s.execute(
            text("""
                INSERT INTO interview_task_steps
                (step_id, workspace_id, task_id, step_type, status,
                 error_code, error_category, error_message, error_detail_json,
                 output_ref)
                VALUES (:sid, :wid, :tid, :stp, :st,
                        :ec, :ecat, :em, :edj, :oref)
            """),
            {
                "sid": step.step_id,
                "wid": step.workspace_id,
                "tid": step.task_id,
                "stp": step.step_type.value if step.step_type else "",
                "st": step.status.value,
                "ec": step.error_code,
                "ecat": step.error_category,
                "em": step.error_message,
                "edj": json.dumps(step.error_detail_json) if step.error_detail_json else None,
                "oref": step.output_ref,
            },
        )
        await self._s.commit()

    async def update_step(self, step: InterviewTaskStep) -> None:
        """
        更新 step 状态。

        Args:
            step: 已修改的 InterviewTaskStep 实例。
        """
        await self._s.execute(
            text("""
                UPDATE interview_task_steps
                SET status = :st,
                    started_at = :sa,
                    completed_at = :ca,
                    retry_count = :rc,
                    error_code = :ec,
                    error_category = :ecat,
                    error_message = :em,
                    output_ref = :oref
                WHERE step_id = :sid
            """),
            {
                "st": step.status.value,
                "sa": step.started_at,
                "ca": step.completed_at,
                "rc": step.retry_count,
                "ec": step.error_code,
                "ecat": step.error_category,
                "em": step.error_message,
                "oref": step.output_ref,
                "sid": step.step_id,
            },
        )
        await self._s.commit()

    async def list_steps(self, task_id: str) -> list[InterviewTaskStep]:
        """
        列出某 task 的所有步骤。

        Args:
            task_id: task ID。

        Returns:
            InterviewTaskStep 列表。
        """
        result = await self._s.execute(
            text("""
                SELECT * FROM interview_task_steps
                WHERE task_id = :tid
                ORDER BY started_at ASC NULLS FIRST
            """),
            {"tid": task_id},
        )
        return [InterviewTaskStep(**row._mapping) for row in result.fetchall()]


# =============================================================================
# TaskFailureRepository
# =============================================================================


class TaskFailureRepository:
    """
    任务失败记录数据访问。

    每次失败创建一条新记录，重试失败不覆盖旧记录。
    """

    def __init__(self, session: AsyncSession):
        self._s = session

    async def append(self, failure: TaskFailureRecord) -> TaskFailureRecord:
        """
        追加失败记录。

        Args:
            failure: TaskFailureRecord 领域对象。

        Returns:
            创建后的 TaskFailureRecord。
        """
        await self._s.execute(
            text("""
                INSERT INTO task_failure_records
                (failure_id, workspace_id, task_id, step_id,
                 interview_id, attempt_id, step_type,
                 error_code, error_category, user_message, technical_message,
                 retryable, recover_action, raw_error_ref,
                 task_status_before, task_status_after,
                 retry_of_failure_id)
                VALUES (:fid, :wid, :tid, :sid,
                        :iid, :aid, :stp,
                        :ec, :ecat, :um, :tm,
                        :retry, :ra, :rer,
                        :tsb, :tsa, :rofi)
            """),
            {
                "fid": failure.failure_id,
                "wid": failure.workspace_id,
                "tid": failure.task_id,
                "sid": failure.step_id,
                "iid": failure.interview_id,
                "aid": failure.attempt_id,
                "stp": failure.step_type,
                "ec": failure.error_code.value,
                "ecat": failure.error_category.value,
                "um": failure.user_message,
                "tm": failure.technical_message,
                "retry": failure.retryable,
                "ra": failure.recover_action.value if failure.recover_action else None,
                "rer": failure.raw_error_ref,
                "tsb": failure.task_status_before,
                "tsa": failure.task_status_after,
                "rofi": failure.retry_of_failure_id,
            },
        )
        await self._s.commit()
        return failure

    async def get(self, failure_id: str) -> TaskFailureRecord | None:
        """
        按 ID 查找失败记录。

        Args:
            failure_id: failure ID。

        Returns:
            TaskFailureRecord 或 None。
        """
        result = await self._s.execute(
            text("SELECT * FROM task_failure_records WHERE failure_id = :id"),
            {"id": failure_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return TaskFailureRecord(**row._mapping)

    async def list_by_task(
        self, task_id: str
    ) -> list[TaskFailureRecord]:
        """
        列出某 task 的所有失败记录。

        Args:
            task_id: task ID。

        Returns:
            TaskFailureRecord 列表，按创建时间升序。
        """
        result = await self._s.execute(
            text("""
                SELECT * FROM task_failure_records
                WHERE task_id = :tid
                ORDER BY created_at ASC
            """),
            {"tid": task_id},
        )
        return [TaskFailureRecord(**row._mapping) for row in result.fetchall()]

    async def list_by_attempt(
        self, attempt_id: str
    ) -> list[TaskFailureRecord]:
        """
        列出某 attempt 的所有失败记录。

        Args:
            attempt_id: attempt ID。

        Returns:
            TaskFailureRecord 列表。
        """
        result = await self._s.execute(
            text("""
                SELECT * FROM task_failure_records
                WHERE attempt_id = :aid
                ORDER BY created_at ASC
            """),
            {"aid": attempt_id},
        )
        return [TaskFailureRecord(**row._mapping) for row in result.fetchall()]

    async def mark_resolved(
        self,
        failure_id: str,
        resolution: str,
    ) -> None:
        """
        标记失败记录已解决。

        Args:
            failure_id: failure ID。
            resolution: 解决方案描述。
        """
        await self._s.execute(
            text("""
                UPDATE task_failure_records
                SET resolved_at = :now, resolution = :res
                WHERE failure_id = :fid
            """),
            {
                "now": datetime.now(UTC),
                "res": resolution,
                "fid": failure_id,
            },
        )
        await self._s.commit()


# =============================================================================
# ResumeRepository
# =============================================================================


class ResumeRepository:
    """
    简历文档和画像数据访问。
    """

    def __init__(self, session: AsyncSession):
        self._s = session

    async def save_document(self, doc: ResumeDocument) -> ResumeDocument:
        """保存 PDF 简历文档元数据。"""
        await self._s.execute(
            text("""
                INSERT INTO resume_documents
                (document_id, workspace_id, interview_id, original_filename,
                 storage_uri, mime_type, file_size_bytes, sha256,
                 text_extract_status, extracted_text, page_count)
                VALUES (:did, :wid, :iid, :ofn, :suri, :mt, :fsb, :sha,
                        :tes, :et, :pc)
            """),
            {
                "did": doc.document_id,
                "wid": doc.workspace_id,
                "iid": doc.interview_id,
                "ofn": doc.original_filename,
                "suri": doc.storage_uri,
                "mt": doc.mime_type,
                "fsb": doc.file_size_bytes,
                "sha": doc.sha256,
                "tes": doc.text_extract_status,
                "et": doc.extracted_text,
                "pc": doc.page_count,
            },
        )
        await self._s.commit()
        return doc

    async def get_document(
        self, document_id: str
    ) -> ResumeDocument | None:
        """按 ID 查找 PDF 文档。"""
        result = await self._s.execute(
            text("SELECT * FROM resume_documents WHERE document_id = :id"),
            {"id": document_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return ResumeDocument(**row._mapping)

    async def save_profile(
        self,
        profile: ResumeProfile,
        *,
        interview_id: str = "",
    ) -> ResumeProfile:
        """
        保存简历画像（profile_json 存完整 JSON）。

        Args:
            profile: ResumeProfile 领域对象（无 interview_id 字段）。
            interview_id: 关联的面试 ID，需显式传入。
        """
        import json
        await self._s.execute(
            text("""
                INSERT INTO resume_profiles
                (profile_id, workspace_id, interview_id,
                 candidate_profile_id, candidate_name, profile_json)
                VALUES (:pid, :wid, :iid, :cpi, :cn, :pj)
            """),
            {
                "pid": profile.profile_id,
                "wid": profile.workspace_id,
                "iid": interview_id,
                "cpi": profile.candidate_profile_id,
                "cn": profile.candidate_name,
                "pj": json.dumps(profile.model_dump(mode="json"), ensure_ascii=False),
            },
        )
        await self._s.commit()
        return profile

    async def get_profile(self, profile_id: str) -> ResumeProfile | None:
        """按 ID 查找简历画像（从 profile_json 反序列化）。"""
        import json
        result = await self._s.execute(
            text("SELECT * FROM resume_profiles WHERE profile_id = :id"),
            {"id": profile_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        data = row._mapping
        profile_json_str = data.get("profile_json")
        if isinstance(profile_json_str, str):
            profile_data = json.loads(profile_json_str)
            return ResumeProfile(**profile_data)
        return ResumeProfile(**data)


# =============================================================================
# JDRepository
# =============================================================================


class JDRepository:
    """JD 画像数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def save(self, jd: JDProfile) -> JDProfile:
        """保存 JD 画像。"""
        import json
        await self._s.execute(
            text("""
                INSERT INTO jd_profiles
                (jd_profile_id, workspace_id, interview_id,
                 raw_jd_text, profile_json)
                VALUES (:jdi, :wid, :iid, :rjt, :pj)
            """),
            {
                "jdi": jd.jd_profile_id,
                "wid": jd.workspace_id,
                "iid": "",  # JD 可独立于 interview 存在
                "rjt": "",  # 原始文本不重复存储（profile_json 中有）
                "pj": json.dumps(jd.model_dump(mode="json"), ensure_ascii=False),
            },
        )
        await self._s.commit()
        return jd

    async def get(self, jd_profile_id: str) -> JDProfile | None:
        """按 ID 查找 JD 画像。"""
        import json
        result = await self._s.execute(
            text("SELECT * FROM jd_profiles WHERE jd_profile_id = :id"),
            {"id": jd_profile_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        data = row._mapping
        pj = data.get("profile_json")
        if isinstance(pj, str):
            return JDProfile(**json.loads(pj))
        return JDProfile(**data)


# =============================================================================
# CandidateProfileRepository
# =============================================================================


class CandidateProfileRepository:
    """候选人长期画像数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def create(self, profile: CandidateProfile) -> CandidateProfile:
        """创建候选人画像。"""
        import json
        await self._s.execute(
            text("""
                INSERT INTO candidate_profiles
                (candidate_profile_id, workspace_id, display_name,
                 primary_email, primary_phone, identity_hash,
                 current_summary, ability_snapshot_json,
                 tags_json, risk_flags_json, interview_count)
                VALUES (:cpi, :wid, :dn, :pe, :pp, :ih,
                        :cs, :asj, :tj, :rfj, :ic)
            """),
            {
                "cpi": profile.candidate_profile_id,
                "wid": profile.workspace_id,
                "dn": profile.display_name,
                "pe": profile.primary_email,
                "pp": profile.primary_phone,
                "ih": profile.identity_hash,
                "cs": profile.current_summary,
                "asj": json.dumps(profile.ability_snapshot),
                "tj": json.dumps(profile.tags),
                "rfj": json.dumps(profile.risk_flags),
                "ic": profile.interview_count,
            },
        )
        await self._s.commit()
        return profile

    async def get(
        self, candidate_profile_id: str
    ) -> CandidateProfile | None:
        """按 ID 查找候选人画像。"""
        import json
        result = await self._s.execute(
            text("""
                SELECT * FROM candidate_profiles
                WHERE candidate_profile_id = :id
            """),
            {"id": candidate_profile_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        data = dict(row._mapping)
        # JSON 字段反序列化：asyncpg 可能返回 Python dict 或 JSON 字符串
        for field in ["ability_snapshot_json", "tags_json", "risk_flags_json"]:
            raw = data.pop(field, None)
            if raw is None:
                continue
            target = field.replace("_json", "")
            if isinstance(raw, str):
                data[target] = json.loads(raw)
            elif isinstance(raw, (dict, list)):
                data[target] = raw  # 已经是 Python 对象
        return CandidateProfile(**data)

    async def find_by_identity_hash(
        self, workspace_id: str, identity_hash: str
    ) -> CandidateProfile | None:
        """
        通过身份哈希查找候选人画像（去重）。

        Args:
            workspace_id: workspace ID。
            identity_hash: 邮箱或手机号归一化后的哈希值。

        Returns:
            CandidateProfile 或 None。
        """
        import json
        result = await self._s.execute(
            text("""
                SELECT * FROM candidate_profiles
                WHERE workspace_id = :wid AND identity_hash = :ih
                LIMIT 1
            """),
            {"wid": workspace_id, "ih": identity_hash},
        )
        row = result.fetchone()
        if row is None:
            return None
        data = dict(row._mapping)
        for field in ["ability_snapshot_json", "tags_json", "risk_flags_json"]:
            raw = data.pop(field, None)
            if raw is None:
                continue
            target = field.replace("_json", "")
            if isinstance(raw, str):
                data[target] = json.loads(raw)
            elif isinstance(raw, (dict, list)):
                data[target] = raw
        return CandidateProfile(**data)

    async def update(self, profile: CandidateProfile) -> None:
        """更新候选人画像。"""
        import json
        await self._s.execute(
            text("""
                UPDATE candidate_profiles
                SET display_name = :dn,
                    current_summary = :cs,
                    ability_snapshot_json = :asj,
                    tags_json = :tj,
                    risk_flags_json = :rfj,
                    interview_count = :ic,
                    last_interview_at = :lia,
                    updated_at = :now
                WHERE candidate_profile_id = :cpi
            """),
            {
                "dn": profile.display_name,
                "cs": profile.current_summary,
                "asj": json.dumps(profile.ability_snapshot),
                "tj": json.dumps(profile.tags),
                "rfj": json.dumps(profile.risk_flags),
                "ic": profile.interview_count,
                "lia": profile.last_interview_at,
                "now": datetime.now(UTC),
                "cpi": profile.candidate_profile_id,
            },
        )
        await self._s.commit()


# =============================================================================
# CandidateMemoryRepository
# =============================================================================


class CandidateMemoryRepository:
    """候选人长期记忆数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def add(self, item: CandidateMemoryItem) -> CandidateMemoryItem:
        """新增记忆条目。"""
        await self._s.execute(
            text("""
                INSERT INTO candidate_memory_items
                (memory_id, workspace_id, candidate_profile_id, memory_type,
                 content, source, source_ref, confidence, status, created_by)
                VALUES (:mid, :wid, :cpi, :mt, :c, :src, :sr, :conf, :st, :cb)
            """),
            {
                "mid": item.memory_id,
                "wid": item.workspace_id,
                "cpi": item.candidate_profile_id,
                "mt": item.memory_type,
                "c": item.content,
                "src": item.source,
                "sr": item.source_ref,
                "conf": item.confidence,
                "st": item.status,
                "cb": item.created_by,
            },
        )
        await self._s.commit()
        return item

    async def update(self, item: CandidateMemoryItem) -> None:
        """修改记忆条目。"""
        await self._s.execute(
            text("""
                UPDATE candidate_memory_items
                SET content = :c, confidence = :conf, status = :st,
                    source = :src, updated_at = :now
                WHERE memory_id = :mid
            """),
            {
                "c": item.content,
                "conf": item.confidence,
                "st": item.status,
                "src": item.source,
                "now": datetime.now(UTC),
                "mid": item.memory_id,
            },
        )
        await self._s.commit()

    async def list_active(
        self, candidate_profile_id: str
    ) -> list[CandidateMemoryItem]:
        """列出生效中的记忆条目。"""
        result = await self._s.execute(
            text("""
                SELECT * FROM candidate_memory_items
                WHERE candidate_profile_id = :cpi AND status = 'active'
                ORDER BY confidence DESC, created_at DESC
            """),
            {"cpi": candidate_profile_id},
        )
        return [CandidateMemoryItem(**row._mapping) for row in result.fetchall()]

    async def archive(self, memory_id: str) -> None:
        """归档记忆条目。"""
        await self._s.execute(
            text("""
                UPDATE candidate_memory_items
                SET status = 'archived', updated_at = :now
                WHERE memory_id = :mid
            """),
            {"now": datetime.now(UTC), "mid": memory_id},
        )
        await self._s.commit()


# =============================================================================
# PlanRepository & QuestionRepository
# =============================================================================


class PlanRepository:
    """面试计划数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def save(self, plan: InterviewPlan) -> InterviewPlan:
        """保存面试计划。"""
        import json
        await self._s.execute(
            text("""
                INSERT INTO interview_plans
                (plan_id, workspace_id, interview_id, plan_json)
                VALUES (:pid, :wid, :iid, :pj)
            """),
            {
                "pid": plan.plan_id,
                "wid": plan.workspace_id,
                "iid": plan.interview_id,
                "pj": json.dumps(plan.model_dump(mode="json"), ensure_ascii=False),
            },
        )
        await self._s.commit()
        return plan

    async def get_by_interview(self, interview_id: str) -> InterviewPlan | None:
        """获取面试计划。"""
        import json
        result = await self._s.execute(
            text("""
                SELECT * FROM interview_plans WHERE interview_id = :iid
                ORDER BY created_at DESC LIMIT 1
            """),
            {"iid": interview_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        data = row._mapping
        pj = data.get("plan_json")
        if isinstance(pj, str):
            return InterviewPlan(**json.loads(pj))
        return InterviewPlan(**data)


class QuestionRepository:
    """面试问题数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def save(self, question: InterviewQuestion) -> InterviewQuestion:
        """保存单个问题。"""
        import json
        await self._s.execute(
            text("""
                INSERT INTO interview_questions
                (question_id, workspace_id, interview_id, track_id,
                 order_index, question_json)
                VALUES (:qid, :wid, :iid, :tid, :oi, :qj)
            """),
            {
                "qid": question.question_id,
                "wid": "",  # 问题不直接绑定 workspace，通过 interview 间接归属
                "iid": "",
                "tid": question.track_id,
                "oi": 0,
                "qj": json.dumps(question.model_dump(mode="json"), ensure_ascii=False),
            },
        )
        await self._s.commit()
        return question

    async def save_batch(
        self, questions: list[InterviewQuestion]
    ) -> list[InterviewQuestion]:
        """批量保存问题。"""
        for i, q in enumerate(questions):
            import json
            await self._s.execute(
                text("""
                    INSERT INTO interview_questions
                    (question_id, workspace_id, interview_id, track_id,
                     order_index, question_json)
                    VALUES (:qid, :wid, :iid, :tid, :oi, :qj)
                """),
                {
                    "qid": q.question_id,
                    "wid": "",
                    "iid": "",
                    "tid": q.track_id,
                    "oi": i + 1,
                    "qj": json.dumps(q.model_dump(mode="json"), ensure_ascii=False),
                },
            )
        await self._s.commit()
        return questions

    async def list_by_interview(
        self, interview_id: str
    ) -> list[InterviewQuestion]:
        """获取面试的所有问题。"""
        import json
        result = await self._s.execute(
            text("""
                SELECT * FROM interview_questions
                WHERE interview_id = :iid
                ORDER BY order_index ASC
            """),
            {"iid": interview_id},
        )
        questions = []
        for row in result.fetchall():
            data = row._mapping
            qj = data.get("question_json")
            if isinstance(qj, str):
                questions.append(InterviewQuestion(**json.loads(qj)))
            else:
                questions.append(InterviewQuestion(**data))
        return questions


# =============================================================================
# AnswerRepository & DraftRepository
# =============================================================================


class AnswerRepository:
    """问答记录数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def append_turn(self, turn: AnswerTurn) -> AnswerTurn:
        """追加回答记录。"""
        await self._s.execute(
            text("""
                INSERT INTO answer_turns
                (turn_id, workspace_id, interview_id, attempt_id,
                 question_id, parent_turn_id, speaker, content)
                VALUES (:tid, :wid, :iid, :aid, :qid, :pti, :sp, :c)
            """),
            {
                "tid": turn.turn_id,
                "wid": turn.workspace_id,
                "iid": turn.interview_id,
                "aid": turn.attempt_id,
                "qid": turn.question_id,
                "pti": turn.parent_turn_id,
                "sp": turn.speaker,
                "c": turn.content,
            },
        )
        await self._s.commit()
        return turn

    async def list_turns(
        self, interview_id: str, attempt_id: str
    ) -> list[AnswerTurn]:
        """获取某次 attempt 的所有问答记录。"""
        result = await self._s.execute(
            text("""
                SELECT * FROM answer_turns
                WHERE interview_id = :iid AND attempt_id = :aid
                ORDER BY created_at ASC
            """),
            {"iid": interview_id, "aid": attempt_id},
        )
        return [AnswerTurn(**row._mapping) for row in result.fetchall()]


class DraftRepository:
    """回答草稿数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def save(self, draft: AnswerDraft) -> AnswerDraft:
        """
        保存或更新草稿（UPSERT）。

        同一 attempt + question 只有一份草稿。
        """
        await self._s.execute(
            text("""
                INSERT INTO answer_drafts
                (draft_id, workspace_id, interview_id, attempt_id,
                 question_id, content, updated_at)
                VALUES (:did, :wid, :iid, :aid, :qid, :c, :now)
                ON CONFLICT (attempt_id, question_id)
                DO UPDATE SET content = :c2, updated_at = :now2
            """),
            {
                "did": draft.draft_id,
                "wid": draft.workspace_id,
                "iid": draft.interview_id,
                "aid": draft.attempt_id,
                "qid": draft.question_id,
                "c": draft.content,
                "now": datetime.now(UTC),
                "c2": draft.content,
                "now2": datetime.now(UTC),
            },
        )
        await self._s.commit()
        return draft

    async def get(
        self, attempt_id: str, question_id: str
    ) -> AnswerDraft | None:
        """获取指定 attempt + question 的草稿。"""
        result = await self._s.execute(
            text("""
                SELECT * FROM answer_drafts
                WHERE attempt_id = :aid AND question_id = :qid
            """),
            {"aid": attempt_id, "qid": question_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return AnswerDraft(**row._mapping)


# =============================================================================
# EvidenceRepository & MatchRepository
# =============================================================================


class EvidenceRepository:
    """证据数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def save(self, evidence: Evidence) -> Evidence:
        """保存证据条目。"""
        await self._s.execute(
            text("""
                INSERT INTO evidence
                (evidence_id, workspace_id, interview_id, attempt_id,
                 question_id, dimension, polarity, summary, quote,
                 source_turn_id, confidence)
                VALUES (:eid, :wid, :iid, :aid, :qid, :dim, :pol,
                        :sum, :quote, :stid, :conf)
            """),
            {
                "eid": evidence.evidence_id,
                "wid": evidence.workspace_id,
                "iid": evidence.interview_id,
                "aid": evidence.attempt_id,
                "qid": evidence.question_id,
                "dim": evidence.dimension,
                "pol": evidence.polarity.value,
                "sum": evidence.summary,
                "quote": evidence.quote,
                "stid": evidence.source_turn_id,
                "conf": evidence.confidence,
            },
        )
        await self._s.commit()
        return evidence

    async def list_by_attempt(
        self, attempt_id: str
    ) -> list[Evidence]:
        """获取某次 attempt 的所有证据。"""
        result = await self._s.execute(
            text("""
                SELECT * FROM evidence
                WHERE attempt_id = :aid
                ORDER BY created_at ASC
            """),
            {"aid": attempt_id},
        )
        return [Evidence(**row._mapping) for row in result.fetchall()]

    async def save_batch(self, items: list[Evidence]) -> list[Evidence]:
        """批量保存证据。"""
        for ev in items:
            await self.save(ev)
        return items


class MatchRepository:
    """JD/简历匹配数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def save(self, match: CandidateJDMatch) -> CandidateJDMatch:
        """保存匹配分析结果。"""
        import json
        await self._s.execute(
            text("""
                INSERT INTO candidate_jd_matches
                (match_id, workspace_id, interview_id, match_json)
                VALUES (:mid, :wid, :iid, :mj)
            """),
            {
                "mid": match.match_id,
                "wid": match.workspace_id,
                "iid": match.interview_id,
                "mj": json.dumps(match.model_dump(mode="json"), ensure_ascii=False),
            },
        )
        await self._s.commit()
        return match

    async def get_by_interview(
        self, interview_id: str
    ) -> CandidateJDMatch | None:
        """获取面试的匹配分析结果。"""
        import json
        result = await self._s.execute(
            text("""
                SELECT * FROM candidate_jd_matches
                WHERE interview_id = :iid
                ORDER BY created_at DESC LIMIT 1
            """),
            {"iid": interview_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        data = row._mapping
        mj = data.get("match_json")
        if isinstance(mj, str):
            return CandidateJDMatch(**json.loads(mj))
        return CandidateJDMatch(**data)


# =============================================================================
# ReportRepository & EventRepository
# =============================================================================


class ReportRepository:
    """评估报告数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def save(self, report: EvaluationReport) -> EvaluationReport:
        """保存评估报告。"""
        import json
        await self._s.execute(
            text("""
                INSERT INTO evaluation_reports
                (report_id, workspace_id, interview_id, attempt_id,
                 candidate_profile_id, overall_score, recommendation,
                 ended_early, report_json, generated_at)
                VALUES (:rid, :wid, :iid, :aid, :cpi, :os, :rec,
                        :ee, :rj, :now)
            """),
            {
                "rid": report.report_id,
                "wid": report.workspace_id,
                "iid": report.interview_id,
                "aid": report.attempt_id,
                "cpi": report.candidate_profile_id,
                "os": report.overall_score,
                "rec": report.recommendation.value,
                "ee": report.ended_early,
                "rj": json.dumps(report.model_dump(mode="json"), ensure_ascii=False),
                "now": datetime.now(UTC),
            },
        )
        await self._s.commit()
        return report

    async def get_by_interview(
        self, interview_id: str
    ) -> EvaluationReport | None:
        """获取面试的评估报告。"""
        import json
        result = await self._s.execute(
            text("""
                SELECT * FROM evaluation_reports
                WHERE interview_id = :iid
                ORDER BY generated_at DESC LIMIT 1
            """),
            {"iid": interview_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        data = row._mapping
        rj = data.get("report_json")
        if isinstance(rj, str):
            return EvaluationReport(**json.loads(rj))
        return EvaluationReport(**data)


class EventRepository:
    """
    审计事件数据访问。

    接受两种事件对象：
    - BaseEvent (来自 eval_agent.domain.events 工厂函数，dataclass)
    - AgentEvent (来自 eval_agent.domain.models, Pydantic model)
    """

    def __init__(self, session: AsyncSession):
        self._s = session

    async def append(self, event) -> AgentEvent:
        """
        追加审计事件。

        Args:
            event: BaseEvent 或 AgentEvent，统一处理。

        Returns:
            创建后的 AgentEvent。
        """
        import json

        # 统一两种事件类型的字段提取
        eid = event.event_id
        wid = event.workspace_id
        iid = event.interview_id
        aid = event.attempt_id
        # event_type: BaseEvent 存枚举值，AgentEvent 存字符串
        et = event.event_type.value if hasattr(event.event_type, "value") else event.event_type
        actor = event.actor
        # payload: BaseEvent 用 payload, AgentEvent 用 payload_json
        payload = getattr(event, "payload", None) or getattr(event, "payload_json", None) or {}

        await self._s.execute(
            text("""
                INSERT INTO agent_events
                (event_id, workspace_id, interview_id, attempt_id,
                 event_type, actor, payload_json)
                VALUES (:eid, :wid, :iid, :aid, :et, :actor, :pj)
            """),
            {
                "eid": eid,
                "wid": wid,
                "iid": iid,
                "aid": aid,
                "et": et,
                "actor": actor,
                "pj": json.dumps(payload, ensure_ascii=False) if isinstance(payload, dict) else str(payload),
            },
        )
        await self._s.commit()
        return AgentEvent(
            event_id=eid,
            workspace_id=wid,
            interview_id=iid or "",
            attempt_id=aid,
            event_type=et,
            actor=actor,
            payload_json=payload if isinstance(payload, dict) else {},
        )

    async def list_by_interview(
        self,
        interview_id: str,
        attempt_id: str | None = None,
    ) -> list[AgentEvent]:
        """获取面试的事件记录列表。"""
        if attempt_id:
            result = await self._s.execute(
                text("""
                    SELECT * FROM agent_events
                    WHERE interview_id = :iid AND attempt_id = :aid
                    ORDER BY created_at ASC
                """),
                {"iid": interview_id, "aid": attempt_id},
            )
        else:
            result = await self._s.execute(
                text("""
                    SELECT * FROM agent_events
                    WHERE interview_id = :iid
                    ORDER BY created_at ASC
                """),
                {"iid": interview_id},
            )
        return [AgentEvent(**row._mapping) for row in result.fetchall()]


# =============================================================================
# KnowledgeQueryRepository & ProfileRevisionRepository
# =============================================================================


class KnowledgeQueryRepository:
    """知识查询记录数据访问（即使 Noop 也可记录）。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def record(
        self,
        query_id: str,
        workspace_id: str,
        interview_id: str,
        purpose: str,
        request: KnowledgeRequest,
        response: KnowledgeContext,
        provider_name: str = "noop",
    ) -> None:
        """记录一次 knowledge 查询。"""
        import json
        await self._s.execute(
            text("""
                INSERT INTO knowledge_queries
                (query_id, workspace_id, interview_id, purpose,
                 request_json, response_json, provider_name)
                VALUES (:qid, :wid, :iid, :pur, :reqj, :resj, :pn)
            """),
            {
                "qid": query_id,
                "wid": workspace_id,
                "iid": interview_id,
                "pur": purpose,
                "reqj": json.dumps(request.model_dump(mode="json"), ensure_ascii=False),
                "resj": json.dumps(response.model_dump(mode="json"), ensure_ascii=False),
                "pn": provider_name,
            },
        )
        await self._s.commit()


class ProfileSuggestionRepository:
    """画像更新建议数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def save(
        self, suggestion: ProfileUpdateSuggestion
    ) -> ProfileUpdateSuggestion:
        """保存画像更新建议。"""
        import json
        await self._s.execute(
            text("""
                INSERT INTO profile_update_suggestions
                (suggestion_id, workspace_id, candidate_profile_id,
                 interview_id, attempt_id, report_id, suggestion_json, status)
                VALUES (:sid, :wid, :cpi, :iid, :aid, :rid, :sj, :st)
            """),
            {
                "sid": suggestion.suggestion_id,
                "wid": suggestion.workspace_id,
                "cpi": suggestion.candidate_profile_id,
                "iid": suggestion.interview_id,
                "aid": suggestion.attempt_id,
                "rid": suggestion.report_id,
                "sj": json.dumps(suggestion.model_dump(mode="json"), ensure_ascii=False),
                "st": suggestion.status,
            },
        )
        await self._s.commit()
        return suggestion


class ProfileRevisionRepository:
    """画像修订记录数据访问。"""

    def __init__(self, session: AsyncSession):
        self._s = session

    async def append(
        self, revision: CandidateProfileRevision
    ) -> CandidateProfileRevision:
        """追加修订记录。"""
        import json
        await self._s.execute(
            text("""
                INSERT INTO candidate_profile_revisions
                (revision_id, workspace_id, candidate_profile_id,
                 target_type, target_id, before_json, after_json,
                 edited_by, edit_reason)
                VALUES (:rid, :wid, :cpi, :tt, :tid, :bj, :aj, :eb, :er)
            """),
            {
                "rid": revision.revision_id,
                "wid": revision.workspace_id,
                "cpi": revision.candidate_profile_id,
                "tt": revision.target_type,
                "tid": revision.target_id,
                "bj": json.dumps(revision.before_json) if revision.before_json else None,
                "aj": json.dumps(revision.after_json, ensure_ascii=False),
                "eb": revision.edited_by,
                "er": revision.edit_reason,
            },
        )
        await self._s.commit()
        return revision

    async def list_by_profile(
        self, candidate_profile_id: str
    ) -> list[CandidateProfileRevision]:
        """列出某候选人画像的所有修订记录。"""
        import json
        result = await self._s.execute(
            text("""
                SELECT * FROM candidate_profile_revisions
                WHERE candidate_profile_id = :cpi
                ORDER BY created_at DESC
            """),
            {"cpi": candidate_profile_id},
        )
        revisions = []
        for row in result.fetchall():
            data = dict(row._mapping)
            for field in ["before_json", "after_json"]:
                if isinstance(data.get(field), str):
                    data[field] = json.loads(data[field])
            revisions.append(CandidateProfileRevision(**data))
        return revisions
