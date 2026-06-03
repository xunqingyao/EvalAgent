"""
Workspace 管理 API 路由。

提供 workspace 的 CRUD 接口。
管理端接口，需要 admin 权限。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from eval_agent.accounts.permissions import Permission
from eval_agent.accounts.tenancy import WorkspaceContext, get_workspace_context
from eval_agent.accounts.users import User
from eval_agent.api.auth import get_current_admin, require_permission
from eval_agent.api.schemas import (
    CreateWorkspaceRequest,
    WorkspaceResponse,
)
from eval_agent.app.workspace_service import WorkspaceService
from eval_agent.config import get_config
from eval_agent.persistence.postgres import get_session

# =============================================================================
# 路由定义
# =============================================================================

router = APIRouter(prefix="/api/admin/workspaces", tags=["workspaces"])


@router.get("/default", response_model=WorkspaceResponse)
async def get_default_workspace(
    user: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceResponse:
    """
    获取默认 workspace（自部署模式）。

    需要 admin 权限。
    """
    service = WorkspaceService(session)
    ws = await service.get_default()
    if ws is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="默认 workspace 不存在，请检查应用是否已初始化",
        )
    return WorkspaceResponse(**ws.model_dump())


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: str,
    user: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceResponse:
    """
    获取指定 workspace 详情。

    需要 admin 权限。
    """
    service = WorkspaceService(session)
    ws = await service.get(workspace_id)
    if ws is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workspace 不存在: {workspace_id}",
        )
    return WorkspaceResponse(**ws.model_dump())


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    body: CreateWorkspaceRequest,
    user: User = Depends(get_current_admin),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceResponse:
    """
    创建新 workspace（托管服务模式使用）。

    需要 admin 权限。
    """
    config = get_config()
    if config.is_self_hosted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="自部署模式下不支持创建新 workspace",
        )

    service = WorkspaceService(session)
    ws = await service.create(
        name=body.name,
        owner_user_id=body.owner_user_id,
        plan=body.plan,
        public_base_url=body.public_base_url,
    )
    return WorkspaceResponse(**ws.model_dump())
