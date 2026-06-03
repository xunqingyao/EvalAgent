"""
Workspace 初始化和管理。

核心职责：
- 自部署模式启动时确保 default workspace 存在
- 托管服务模式按需创建 workspace
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from eval_agent.config import get_config
from eval_agent.domain.models import Workspace, new_id
from eval_agent.persistence.repositories import WorkspaceRepository


async def ensure_default_workspace(
    session: AsyncSession,
) -> Workspace:
    """
    确保 default workspace 存在。

    自部署模式启动时调用一次。
    如果 default workspace 已存在则直接返回，不存在则创建。

    Args:
        session: 数据库会话。

    Returns:
        default Workspace 实例。
    """
    config = get_config()
    repo = WorkspaceRepository(session)

    # 先查找已有的 default workspace
    existing = await repo.get_default()
    if existing is not None:
        return existing

    # 不存在则创建
    ws = Workspace(
        workspace_id=config.default_workspace_id,  # 通常是 "default"
        name="默认工作区",
        owner_user_id="system",
        deployment_mode=config.deployment_mode,
        plan="personal" if config.is_self_hosted else "team",
        public_base_url=config.public_base_url,
        allow_user_model_config=config.allow_user_model_config,
        allow_platform_model_config=config.allow_platform_model_config,
    )
    await repo.create(ws)
    return ws


async def create_workspace(
    session: AsyncSession,
    *,
    name: str,
    owner_user_id: str,
    plan: str = "personal",
    public_base_url: str = "",
) -> Workspace:
    """
    创建新 workspace（托管服务模式）。

    Args:
        session: 数据库会话。
        name: workspace 名称。
        owner_user_id: 所有者用户 ID。
        plan: 套餐级别（personal / team / enterprise）。
        public_base_url: 候选人链接域名前缀。

    Returns:
        新创建的 Workspace。
    """
    config = get_config()
    repo = WorkspaceRepository(session)

    ws = Workspace(
        workspace_id=new_id("ws"),
        name=name,
        owner_user_id=owner_user_id,
        deployment_mode=config.deployment_mode,
        plan=plan,
        public_base_url=public_base_url or config.public_base_url,
        allow_user_model_config=config.allow_user_model_config,
        allow_platform_model_config=config.allow_platform_model_config,
    )
    await repo.create(ws)
    return ws
