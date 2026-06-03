"""
EvalAgent FastAPI 应用入口。

初始化 FastAPI 实例、注册中间件、挂载路由。
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from eval_agent.accounts.tenancy import TenancyMiddleware
from eval_agent.api.workspace_routes import router as workspace_router
from eval_agent.cache.redis import RedisClientProvider
from eval_agent.config import init_config, get_config
from eval_agent.persistence.postgres import init_db, close_db


# =============================================================================
# 应用生命周期
# =============================================================================


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI 应用生命周期管理。

    startup: 初始化配置、数据库连接池、Redis 连接池。
    shutdown: 关闭数据库连接池、Redis 连接池。
    """
    # ---- startup ----
    config = init_config(env_file=".env")
    init_db(config.effective_database_url)
    RedisClientProvider.init(config.redis_url)

    # 自部署模式启动时确保 default workspace 存在（需要数据库连接）
    from eval_agent.accounts.workspaces import ensure_default_workspace
    from eval_agent.persistence.postgres import _session_factory
    if config.is_self_hosted and _session_factory is not None:
        async with _session_factory() as session:
            await ensure_default_workspace(session)

    yield
    # ---- shutdown ----
    await close_db()
    await RedisClientProvider.close()


# =============================================================================
# FastAPI 实例
# =============================================================================

app = FastAPI(
    title="EvalAgent",
    description="JD + PDF 简历驱动的技术面试评估系统",
    version="3.0.0",
    lifespan=lifespan,
)

# =============================================================================
# 中间件注册
# =============================================================================

# CORS 中间件（开发阶段允许所有来源，生产环境需限制）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Workspace 租户解析中间件（必须在 CORS 之后）
app.add_middleware(TenancyMiddleware)

# =============================================================================
# 路由注册
# =============================================================================

app.include_router(workspace_router)


# =============================================================================
# 健康检查
# =============================================================================


@app.get("/api/health", tags=["system"])
async def health_check():
    """
    健康检查端点。

    返回服务状态、数据库连接、Redis 连接等信息。
    """
    config = get_config()
    db_status = "unknown"
    redis_status = "unknown"

    # 检查数据库连接
    try:
        from eval_agent.persistence.postgres import _session_factory
        if _session_factory is not None:
            async with _session_factory() as session:
                await session.execute(
                    __import__("sqlalchemy").text("SELECT 1")
                )
            db_status = "ok"
    except Exception:
        db_status = "error"

    # 检查 Redis 连接
    try:
        client = RedisClientProvider.get_client()
        await client.ping()
        redis_status = "ok"
    except Exception:
        redis_status = "error"

    return {
        "status": "ok",
        "app_env": config.app_env,
        "deployment_mode": config.deployment_mode,
        "database": db_status,
        "redis": redis_status,
    }
