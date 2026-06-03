"""
Redis 幂等存储。

用于：
- 回答提交去重（重复 turn_id 或重复 answer submit）
- 请求合并（同一操作短时间内多次请求只执行一次）
- 短期幂等键占位

使用场景（按设计文档 §6.5）：
- 回答提交幂等：idem:answer:{attempt_id}:{idempotency_key}
- start_interview 幂等：idem:start:{attempt_id}
- 重开 attempt 幂等：idem:restart:{interview_id}:{from_attempt_id}

原则：
- Redis 用于短期幂等键占位和并发请求合并
- PostgreSQL 唯一约束用于最终一致性保护
"""

from __future__ import annotations

import hashlib
from typing import Any

import redis.asyncio as redis

from eval_agent.cache.redis import RedisClientProvider


class IdempotencyStore:
    """
    幂等存储。

    使用 Redis SET NX EX 记录已处理的请求 key。
    如果 key 已存在，说明是重复请求，应直接返回已有结果。
    """

    # 默认幂等键过期时间（秒）
    # 幂等键不需要永久保留，只需覆盖短时间内的重复提交窗口
    DEFAULT_TTL_SECONDS = 300  # 5 分钟

    def __init__(
        self,
        redis_client: redis.Redis | None = None,
        default_ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ):
        """
        初始化幂等存储。

        Args:
            redis_client: Redis 客户端，不传则从 RedisClientProvider 获取。
            default_ttl_seconds: 幂等键默认过期时间（秒）。
        """
        self._redis = redis_client
        self._default_ttl = default_ttl_seconds

    @property
    def _client(self) -> redis.Redis:
        """延迟获取 Redis 客户端。"""
        return self._redis or RedisClientProvider.get_client()

    @staticmethod
    def _make_key(resource_type: str, resource_id: str, key: str) -> str:
        """
        构造幂等键的 Redis key。

        命名规则：idem:{resource_type}:{resource_id}:{key_hash}

        Args:
            resource_type: 资源类型，例如 "answer", "start", "restart"。
            resource_id: 资源 ID，例如 attempt_id。
            key: 幂等键原始值。

        Returns:
            格式化的 Redis key。
        """
        # 对 key 做 sha256 取前 16 位，防止 key 太长且隐藏原始值
        key_hash = hashlib.sha256(key.encode()).hexdigest()[:16]
        return f"idem:{resource_type}:{resource_id}:{key_hash}"

    async def check_and_set(
        self,
        resource_type: str,
        resource_id: str,
        key: str,
        ttl_seconds: int | None = None,
    ) -> bool:
        """
        检查并设置幂等键。

        原子操作：如果 key 不存在则设置并返回 True（首次请求）；
        如果 key 已存在则返回 False（重复请求）。

        Args:
            resource_type: 资源类型标识。
            resource_id: 资源 ID。
            key: 幂等键原始值，例如 "turn_id:turn_abc123"。
            ttl_seconds: 过期时间（秒），不传使用默认值。

        Returns:
            True 表示首次请求（key 不存在，已成功设置）。
            False 表示重复请求（key 已存在）。
        """
        redis_key = self._make_key(resource_type, resource_id, key)
        ttl = ttl_seconds if ttl_seconds is not None else self._default_ttl

        # SET key value NX EX ttl — 原子操作
        result = await self._client.set(
            redis_key,
            "1",  # value 不用于业务，仅标记已处理
            nx=True,  # 仅当 key 不存在
            ex=ttl,  # TTL
        )
        return bool(result)

    async def get_result(
        self,
        resource_type: str,
        resource_id: str,
        key: str,
    ) -> str | None:
        """
        获取已缓存的幂等结果。

        对于重复请求，返回之前缓存的结果而不是重新执行。
        当前简单实现使用占位符 "1"，后续可扩展为存储序列化的响应。

        Args:
            resource_type: 资源类型。
            resource_id: 资源 ID。
            key: 幂等键原始值。

        Returns:
            缓存的结果字符串，不存在则返回 None。
        """
        redis_key = self._make_key(resource_type, resource_id, key)
        result = await self._client.get(redis_key)
        return result.decode() if result else None

    async def set_result(
        self,
        resource_type: str,
        resource_id: str,
        key: str,
        result: str,
        ttl_seconds: int | None = None,
    ) -> None:
        """
        存储幂等结果。

        首次请求完成后，将结果缓存到 Redis 中，
        后续重复请求通过 get_result() 获取已缓存的结果。

        Args:
            resource_type: 资源类型。
            resource_id: 资源 ID。
            key: 幂等键原始值。
            result: 序列化后的结果字符串（如 JSON）。
            ttl_seconds: 过期时间（秒）。

        Raises:
            ValueError: 如果 idempotency key 尚未被 check_and_set 注册。
        """
        redis_key = self._make_key(resource_type, resource_id, key)
        ttl = ttl_seconds if ttl_seconds is not None else self._default_ttl

        # 检查 key 是否已被 check_and_set 创建
        exists = await self._client.exists(redis_key)
        if not exists:
            raise ValueError(
                f"幂等键 {redis_key} 不存在，请先调用 check_and_set()"
            )

        # 更新 value 为实际结果
        await self._client.setex(redis_key, ttl, result)

    async def remove(
        self,
        resource_type: str,
        resource_id: str,
        key: str,
    ) -> None:
        """
        删除幂等键。

        用于需要撤销幂等性的场景（例如重试操作）。

        Args:
            resource_type: 资源类型。
            resource_id: 资源 ID。
            key: 幂等键原始值。
        """
        redis_key = self._make_key(resource_type, resource_id, key)
        await self._client.delete(redis_key)
