"""
Redis 连接管理。

提供全局 Redis 客户端提供者，支持：
- 连接池管理
- 异步操作
- 自动重连
- 优雅关闭

Redis 中的数据都是短期缓存，持久化真相始终在 PostgreSQL。
Redis 数据丢失后系统可以从 PostgreSQL 恢复真实状态。
"""

from __future__ import annotations

import redis.asyncio as redis
from redis.asyncio import ConnectionPool

from eval_agent.config import get_config


class RedisClientProvider:
    """
    Redis 异步客户端提供者。

    应用启动时调用 init() 初始化连接池。
    通过 get_client() 获取 Redis 实例执行操作。
    应用关闭时调用 close() 释放连接。

    使用方式：
        # 启动时
        RedisClientProvider.init()

        # 业务代码中
        redis = RedisClientProvider.get_client()
        await redis.set("key", "value")

        # 关闭时
        await RedisClientProvider.close()
    """

    _pool: ConnectionPool | None = None
    """全局连接池，所有客户端共享。"""

    _client: redis.Redis | None = None
    """全局客户端实例缓存。"""

    @classmethod
    def init(cls, redis_url: str | None = None, **kwargs) -> None:
        """
        初始化 Redis 连接池。

        应用启动时调用一次。重复调用会先关闭已有连接再重新初始化。

        Args:
            redis_url: Redis 连接串，格式 redis://host:port/db。
                       不传时从全局配置读取 redis_url。
            **kwargs: 传递给 redis.from_url() 的额外参数，
                      例如 decode_responses=True。
        """
        # 先关闭已有连接（如果存在）
        if cls._pool is not None:
            cls._pool = None
        cls._client = None

        # 从配置中读取默认 Redis URL
        if redis_url is None:
            config = get_config()
            redis_url = config.redis_url

        # 创建连接池
        cls._pool = ConnectionPool.from_url(
            redis_url,
            max_connections=20,  # 最大连接数
            # socket_keepalive=True 保持 TCP 长连接
            socket_keepalive=True,
            # 连接超时（秒）
            socket_connect_timeout=5,
            # 自动重连
            retry_on_timeout=True,
            # 健康检查：从池中取出连接时先 ping
            health_check_interval=30,
        )
        cls._client = redis.Redis(connection_pool=cls._pool, **kwargs)

    @classmethod
    def get_client(cls) -> redis.Redis:
        """
        获取 Redis 客户端实例。

        如果连接池尚未初始化，会使用默认配置自动初始化。

        Returns:
            redis.Redis 异步客户端实例。

        Raises:
            RuntimeError: 连接池初始化失败时抛出。
        """
        if cls._client is None:
            cls.init()
        return cls._client  # type: ignore[return-value]

    @classmethod
    async def close(cls) -> None:
        """
        关闭 Redis 连接池。

        应用关闭时调用，释放所有连接。
        """
        if cls._client is not None:
            await cls._client.close()
            cls._client = None
        cls._pool = None
