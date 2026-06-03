"""
API 认证和授权工具。

提供：
- 候选人 token 校验（从 URL 参数中读取 token，比对 hash）
- 管理员用户认证（后续阶段扩展为 JWT）
- FastAPI Depends 注入函数
"""

from __future__ import annotations

import hashlib

from fastapi import Depends, HTTPException, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from eval_agent.accounts.permissions import Permission, has_permission
from eval_agent.accounts.tenancy import WorkspaceContext, get_workspace_context
from eval_agent.accounts.users import DEFAULT_ADMIN, User, UserRole
from eval_agent.persistence.postgres import get_session
from eval_agent.persistence.repositories import InterviewRepository


# =============================================================================
# 候选人 token 校验
# =============================================================================


def _hash_token(token: str) -> str:
    """
    对候选人 token 做 SHA-256 哈希。

    数据库只保存 hash，不保存明文 token。
    校验时对传入 token 做同样哈希后比对。

    Args:
        token: 候选人 token 明文。

    Returns:
        SHA-256 哈希的十六进制字符串。
    """
    return hashlib.sha256(token.encode()).hexdigest()


async def _get_interview_by_token(
    token: str,
    session: AsyncSession,
) -> tuple[str, str]:
    """
    通过候选人 token 查找面试 session。

    Args:
        token: 候选人 token 明文（来自 URL 参数）。
        session: 数据库会话。

    Returns:
        (interview_id, workspace_id) 元组。

    Raises:
        HTTPException: token 无效或面试不存在。
    """
    token_hash = _hash_token(token)
    repo = InterviewRepository(session)
    interview = await repo.get_by_token_hash(token_hash)

    if interview is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="面试不存在或链接已过期",
        )

    return interview.interview_id, interview.workspace_id


# =============================================================================
# FastAPI Depends 注入函数
# =============================================================================


async def get_current_admin(
    ctx: WorkspaceContext = Depends(get_workspace_context),
) -> User:
    """
    获取当前管理员用户（自部署模式简化版）。

    后续阶段替换为 JWT 解析。

    Args:
        ctx: workspace 上下文。

    Returns:
        User 实例。

    Raises:
        HTTPException 401: 非管理员请求。
    """
    if not ctx.is_admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="需要管理员权限",
        )
    return DEFAULT_ADMIN


async def validate_candidate_token(
    token: str = Query(..., description="候选人访问 token"),
    session: AsyncSession = Depends(get_session),
) -> tuple[str, str]:
    """
    校验候选人 token，返回 interview_id 和 workspace_id。

    候选人 API 入口的认证依赖注入。
    不要求管理员登录，只校验 token hash。

    Args:
        token: URL 查询参数中的 token 明文。
        session: 数据库会话。

    Returns:
        (interview_id, workspace_id) 元组。
    """
    return await _get_interview_by_token(token, session)


def require_permission(permission: Permission):
    """
    权限校验依赖工厂。

    用法：
        @app.get("/api/admin/reports")
        async def list_reports(
            user: User = Depends(require_permission(Permission.REPORT_LIST))
        ):
            ...

    Args:
        permission: 需要的权限。

    Returns:
        FastAPI 依赖函数。
    """

    async def _check(
        user: User = Depends(get_current_admin),
    ) -> User:
        if not has_permission(user.role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"缺少权限: {permission.value}",
            )
        return user

    return _check
