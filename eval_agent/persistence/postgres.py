"""
PostgreSQL 异步数据库连接管理。

使用 SQLAlchemy 2.x async + asyncpg 驱动。
提供 engine 创建、session 工厂和 FastAPI 依赖注入。
"""

from __future__ import annotations

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from eval_agent.config import get_config


def create_engine(database_url: str | None = None) -> AsyncEngine:
    """
    创建异步 SQLAlchemy Engine。

    使用 asyncpg 驱动连接 PostgreSQL。
    仅在应用启动时调用一次。

    Args:
        database_url: PostgreSQL 连接串，格式为 postgresql+asyncpg://... 。
                      不传时从全局配置读取 effective_database_url。

    Returns:
        SQLAlchemy AsyncEngine 实例。

    Raises:
        RuntimeError: 配置未初始化时抛出（由 get_config() 触发）。
    """
    if database_url is None:
        config = get_config()
        database_url = config.effective_database_url

    engine = create_async_engine(
        database_url,
        # echo=True 可以在开发时打印所有 SQL（通常由配置控制）
        echo=False,
        # pool_size: 连接池大小
        pool_size=10,
        # max_overflow: 超过 pool_size 后的最大额外连接数
        max_overflow=20,
        # pool_pre_ping: 从池中取出连接前先 ping 一次，防止拿到的连接已断开
        pool_pre_ping=True,
        # pool_recycle: 连接回收时间（秒），防止 PG 服务端断开空闲连接
        pool_recycle=3600,
    )
    return engine


def create_session_factory(
    engine: AsyncEngine | None = None,
) -> async_sessionmaker[AsyncSession]:
    """
    创建异步 session 工厂。

    Session 用于每次数据库操作的作用域，由调用方管理生命周期。
    不使用 expire_on_commit，因为在异步模式下提交后不应自动过期属性。

    Args:
        engine: AsyncEngine 实例，不传时自动创建。

    Returns:
        async_sessionmaker 实例，调用后产生 AsyncSession。
    """
    if engine is None:
        engine = create_engine()

    factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,  # 提交后属性仍可访问，适合异步模式
    )
    return factory


# =============================================================================
# 全局实例
# =============================================================================

# 应用启动时由 init_db() 初始化
_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_db(database_url: str | None = None) -> async_sessionmaker[AsyncSession]:
    """
    初始化数据库连接。

    应用启动时调用一次，创建 engine 和 session factory 全局实例。

    Args:
        database_url: PostgreSQL 连接串，不传则从配置读取。

    Returns:
        async_sessionmaker 实例，用于后续创建 session。
    """
    global _engine, _session_factory
    _engine = create_engine(database_url)
    _session_factory = create_session_factory(_engine)
    return _session_factory


async def close_db() -> None:
    """
    关闭数据库连接。

    应用关闭时调用，释放 engine 和所有连接池中的连接。
    """
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
    _session_factory = None


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI 依赖注入：为每个请求提供 AsyncSession。

    用法：
        @app.get("/items")
        async def list_items(session: AsyncSession = Depends(get_session)):
            ...

    每次请求结束后自动关闭 session，归还连接到池。
    """
    if _session_factory is None:
        raise RuntimeError(
            "数据库未初始化，请在应用启动时调用 init_db()"
        )

    async with _session_factory() as session:
        try:
            yield session
        except Exception:
            # 异常时回滚，避免脏数据留存在未提交的事务中
            await session.rollback()
            raise
        finally:
            # 确保 session 被关闭
            await session.close()
