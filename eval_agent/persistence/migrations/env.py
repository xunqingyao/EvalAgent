"""
Alembic 迁移环境配置。

使用异步 PostgreSQL 驱动 (asyncpg)。
数据库连接串从应用配置模块读取（环境变量 / .env 注入），
而不是从 alembic.ini 硬编码。

在线模式：创建异步 engine，在连接上运行迁移。
离线模式：直接使用 URL 生成 SQL 脚本。
"""

import asyncio
import os
import sys
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context

# 将项目根目录加入 path，以便导入 eval_agent 配置模块
# alembic 命令从项目根目录运行，所以添加当前目录即可
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from eval_agent.config import load_config

# =============================================================================
# Alembic Config 对象，提供对 alembic.ini 中值的访问
# =============================================================================
config = context.config

# =============================================================================
# 日志配置：从 alembic.ini 的 [loggers] 段读取
# =============================================================================
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# =============================================================================
# 加载应用配置，获取数据库连接串
# =============================================================================
# 不在 alembic.ini 中硬编码 sqlalchemy.url，而是从环境变量读取
_app_config = load_config(env_file=".env")
DATABASE_URL = _app_config.effective_database_url

# 设置 alembic 的 sqlalchemy.url 供迁移使用
config.set_main_option("sqlalchemy.url", DATABASE_URL)

# =============================================================================
# target_metadata:
# 当前不使用 SQLAlchemy ORM models，迁移脚本直接手写 DDL。
# 后续引入 ORM Base 后，可在此设置 target_metadata = Base.metadata
# 以支持 autogenerate。
# =============================================================================
target_metadata = None


# =============================================================================
# 离线模式：生成 SQL 脚本，不连接数据库
# =============================================================================


def run_migrations_offline() -> None:
    """
    以离线模式运行迁移（生成 SQL 脚本）。

    用于 CI/CD 审查迁移 SQL，或在不连接数据库时预览变更。
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,  # 将参数值字面化到生成的 SQL 中
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


# =============================================================================
# 在线模式：连接数据库，执行迁移
# =============================================================================


def do_run_migrations(connection: Connection) -> None:
    """
    在给定的同步连接上配置并运行迁移。

    Args:
        connection: SQLAlchemy 同步连接（由异步连接的 run_sync 提供）。
    """
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """
    创建异步 engine 并运行迁移。

    使用 NullPool 避免迁移连接被池化（迁移是短期 CLI 操作）。
    """
    connectable = create_async_engine(
        DATABASE_URL,
        poolclass=pool.NullPool,  # 不使用连接池
    )

    async with connectable.connect() as connection:
        # run_sync 在异步连接上提供同步接口，供 do_run_migrations 使用
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """
    以在线模式运行迁移（连接数据库执行 DDL）。
    """
    # asyncio.run 创建事件循环并执行异步迁移
    asyncio.run(run_async_migrations())


# =============================================================================
# 选择模式并运行
# =============================================================================
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
