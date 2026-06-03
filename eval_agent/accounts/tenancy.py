"""
Workspace 租户上下文解析。

提供 FastAPI 中间件和依赖注入函数，从 HTTP 请求中解析 workspace 上下文。

解析策略：
- 管理员 API：从请求头 `X-Workspace-Id` 或路径参数中获取 workspace_id
- 候选人 API：从路径中的 interview_id 和查询参数中的 token 获取
- 自部署模式：默认注入 default workspace
- 托管服务模式：必须提供有效的 workspace 标识

候选人 token 接口不要求管理员登录，但必须校验 token hash。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from eval_agent.config import get_config


@dataclass(slots=True)
class WorkspaceContext:
    """
    解析完成的 Workspace 上下文。

    每个 HTTP 请求对应一个 WorkspaceContext 实例，
    在中间件中创建，通过 request.state 传递给后续处理。

    Attributes:
        workspace_id: 解析出的 workspace ID。
        is_admin: 是否为管理员请求。
        is_candidate: 是否为候选人请求（通过 token 验证）。
        user_id: 管理员用户 ID（候选人请求为空）。
        source: 上下文来源说明（header / path / default / token）。
    """

    workspace_id: str
    is_admin: bool = False
    is_candidate: bool = False
    user_id: str = ""
    source: str = "default"


# =============================================================================
# FastAPI 中间件：解析 workspace 上下文
# =============================================================================


class TenancyMiddleware(BaseHTTPMiddleware):
    """
    Workspace 租户解析中间件。

    每个 HTTP 请求进入时，按以下优先级解析 workspace_id：
    1. 请求头 `X-Workspace-Id`（管理端 API 使用）
    2. URL 路径中的 `interview_id` → 查 session 得到 workspace_id（候选人 API 使用）
    3. 自部署模式：使用 default workspace
    4. 托管服务模式：请求必须提供 workspace 标识（否则返回 400）

    解析结果写入 `request.state.workspace_ctx`。
    """

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """
        中间件入口：解析 workspace 上下文并传递给下游。

        Args:
            request: Starlette HTTP 请求对象。
            call_next: 下一个中间件或路由处理器。

        Returns:
            HTTP 响应。
        """
        config = get_config()

        # Step 1: 尝试从请求头获取
        workspace_id = request.headers.get("X-Workspace-Id", "")
        source = "header" if workspace_id else ""

        # Step 2: 候选人 API —— 从路径参数获取 interview_id
        # 候选人接口路径: /api/interviews/{interview_id}/*
        # 注意：中间件执行时路径参数还未解析，通过 URL 前缀判断
        if not workspace_id:
            path = request.url.path
            if "/api/interviews/" in path and "/api/admin/" not in path:
                # 候选人请求 —— workspace_id 在后续路由中通过 token 解析
                # 这里暂不设置，由 CandidateAuth 依赖注入处理
                source = "token"
                workspace_id = "__candidate__"  # 占位符

        # Step 3: 自部署模式使用默认 workspace
        if not workspace_id and config.is_self_hosted:
            workspace_id = config.default_workspace_id
            source = "default"

        # Step 4: 托管服务模式必须提供 workspace
        if not workspace_id and config.is_hosted_service:
            workspace_id = ""  # 留空，后续校验层会拒绝

        # 构建上下文对象
        ctx = WorkspaceContext(
            workspace_id=workspace_id,
            is_admin="/api/admin/" in request.url.path,
            is_candidate=(
                "/api/interviews/" in request.url.path
                and "/api/admin/" not in request.url.path
            ),
            source=source,
        )

        # 注入到 request.state
        request.state.workspace_ctx = ctx

        # 继续处理请求
        response = await call_next(request)
        return response


# =============================================================================
# FastAPI 依赖注入：获取 workspace 上下文
# =============================================================================


def get_workspace_context(request: Request) -> WorkspaceContext:
    """
    FastAPI 依赖注入：获取当前请求的 workspace 上下文。

    用法：
        @app.get("/api/admin/interviews")
        async def list_interviews(
            ctx: WorkspaceContext = Depends(get_workspace_context)
        ):
            ...

    如果 TenancyMiddleware 未安装，返回一个空上下文（初始状态）。

    Args:
        request: FastAPI/Starlette Request 对象。

    Returns:
        WorkspaceContext 实例。
    """
    ctx = getattr(request.state, "workspace_ctx", None)
    if ctx is None:
        # 中间件未安装或配置未初始化时的降级
        config = get_config()
        ctx = WorkspaceContext(
            workspace_id=config.default_workspace_id,
            source="fallback",
        )
    return ctx
