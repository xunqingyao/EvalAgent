"""
Workspace 应用服务。

封装 workspace 相关的业务逻辑：
- 获取 workspace 详情
- 更新 workspace 配置
- 托管服务模式下的 workspace 创建
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from eval_agent.accounts.workspaces import create_workspace as _create_workspace
from eval_agent.domain.models import Workspace
from eval_agent.persistence.repositories import WorkspaceRepository


class WorkspaceService:
    """
    Workspace 应用服务。

    操作 workspace 的业务入口，不直接操作数据库。
    所有 workspace 管理功能通过此服务进行。
    """

    def __init__(self, session: AsyncSession):
        """
        Args:
            session: 数据库会话。
        """
        self._session = session
        self._repo = WorkspaceRepository(session)

    async def get(self, workspace_id: str) -> Workspace | None:
        """
        获取 workspace 详情。

        Args:
            workspace_id: workspace ID。

        Returns:
            Workspace 或 None。
        """
        return await self._repo.get(workspace_id)

    async def get_default(self) -> Workspace | None:
        """
        获取默认 workspace。

        Returns:
            default Workspace 或 None。
        """
        return await self._repo.get_default()

    async def create(
        self,
        *,
        name: str,
        owner_user_id: str,
        plan: str = "personal",
        public_base_url: str = "",
    ) -> Workspace:
        """
        创建新 workspace（托管服务模式使用）。

        Args:
            name: workspace 名称。
            owner_user_id: 所有者用户 ID。
            plan: 套餐级别。
            public_base_url: 候选人链接域名。

        Returns:
            新创建的 Workspace。
        """
        return await _create_workspace(
            self._session,
            name=name,
            owner_user_id=owner_user_id,
            plan=plan,
            public_base_url=public_base_url,
        )
