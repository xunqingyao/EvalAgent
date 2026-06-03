"""
Redis 分布式锁。

使用 Redis SET NX EX 原子命令实现分布式锁，
用于控制同一 interview_id 的 active attempt 创建、重开、任务协调等并发操作。

设计要点：
- 锁必须有 TTL，避免死锁
- 释放锁时校验持有者身份（Lua 脚本），避免误删他人锁
- 锁不是长期事实来源，持久化状态在 PostgreSQL 中
"""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

import redis.asyncio as redis

from eval_agent.cache.redis import RedisClientProvider

# =============================================================================
# 释放锁的 Lua 脚本
# 原子操作：只有 value 匹配时才删除 key，避免误删其他持有者的锁
# =============================================================================
_RELEASE_LOCK_SCRIPT = """
if redis.call("GET", KEYS[1]) == ARGV[1] then
    return redis.call("DEL", KEYS[1])
else
    return 0
end
"""


class DistributedLock:
    """
    Redis 分布式锁。

    用法：
        lock = DistributedLock("interview:iv_123:attempt")
        if await lock.acquire():
            try:
                # 临界区代码
                ...
            finally:
                await lock.release()

    或使用 async context manager：
        async with DistributedLock("interview:iv_123:attempt") as held:
            if held:
                ...
    """

    def __init__(
        self,
        name: str,
        ttl_seconds: int = 30,
        *,
        redis_client: redis.Redis | None = None,
    ):
        """
        初始化锁实例。

        Args:
            name: 锁名称，建议格式 "lock:{resource_type}:{resource_id}"。
                  例如 "lock:interview:iv_123:attempt"
            ttl_seconds: 锁的存活时间（秒），超时自动释放，避免死锁。
                         根据临界区操作时长设置，默认 30 秒。
            redis_client: Redis 客户端，不传则从 RedisClientProvider 获取。
        """
        self._name = f"lock:{name}" if not name.startswith("lock:") else name
        self._ttl = ttl_seconds
        # 锁持有者标识：用随机 UUID 确保释放时校验身份
        self._holder_id = uuid.uuid4().hex
        self._redis = redis_client
        self._acquired = False

    @property
    def name(self) -> str:
        """锁的完整 key 名称。"""
        return self._name

    @property
    def is_held(self) -> bool:
        """当前锁是否被本实例持有。"""
        return self._acquired

    async def acquire(self) -> bool:
        """
        尝试获取锁。

        使用 SET key value NX EX ttl 原子命令。
        NX: 仅当 key 不存在时 set
        EX: 设置过期时间（秒）

        Returns:
            True 表示获取成功，False 表示锁已被他人持有。
        """
        client = self._redis or RedisClientProvider.get_client()

        # SET key value NX EX ttl 是原子操作
        result = await client.set(
            self._name,
            self._holder_id,
            nx=True,  # Not eXists: 只在 key 不存在时设置
            ex=self._ttl,  # EXpire: 设置 TTL
        )
        self._acquired = bool(result)
        return self._acquired

    async def extend(self, additional_seconds: int | None = None) -> bool:
        """
        延长锁的 TTL。

        只有锁的当前持有者才能延长。使用 Lua 脚本保证原子性。

        Args:
            additional_seconds: 额外的秒数，不传则重置为初始 ttl。

        Returns:
            True 表示延长成功，False 表示锁已不属于当前持有者或已过期。
        """
        if not self._acquired:
            return False

        client = self._redis or RedisClientProvider.get_client()
        new_ttl = additional_seconds if additional_seconds else self._ttl

        # 先检查锁是否仍属于当前持有者，是则延长 TTL
        extend_script = """
        if redis.call("GET", KEYS[1]) == ARGV[1] then
            return redis.call("EXPIRE", KEYS[1], ARGV[2])
        else
            return 0
        end
        """
        result = await client.eval(
            extend_script, 1, self._name, self._holder_id, new_ttl
        )
        return bool(result)

    async def release(self) -> bool:
        """
        释放锁。

        使用 Lua 脚本确保只有持有者才能释放锁（防止误删他人锁）。
        即使锁已过期被 Redis 自动删除，release 也不会抛异常。

        Returns:
            True 表示成功释放，False 表示锁不属于当前持有者（可能已过期）。
        """
        if not self._acquired:
            return False

        client = self._redis or RedisClientProvider.get_client()

        # Lua 脚本原子检查 + 删除
        result = await client.eval(
            _RELEASE_LOCK_SCRIPT,
            1,  # KEYS 数量
            self._name,  # KEYS[1]
            self._holder_id,  # ARGV[1]
        )
        self._acquired = False
        return bool(result)

    async def __aenter__(self) -> DistributedLock:
        """async context manager 入口：尝试获取锁。"""
        await self.acquire()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """async context manager 出口：释放锁。"""
        await self.release()


@asynccontextmanager
async def interview_lock(
    interview_id: str,
    purpose: str = "default",
    ttl_seconds: int = 30,
) -> AsyncIterator[DistributedLock]:
    """
    面试操作分布式锁的便捷 context manager。

    自动生成锁名称、获取锁、释放锁。

    Args:
        interview_id: 面试 ID。
        purpose: 锁用途标识，例如 "attempt_create", "restart"。
        ttl_seconds: 锁 TTL。

    Yields:
        DistributedLock 实例，可通过 lock.is_held 判断是否获取成功。
    """
    lock = DistributedLock(
        f"lock:interview:{interview_id}:{purpose}",
        ttl_seconds=ttl_seconds,
    )
    await lock.acquire()
    try:
        yield lock
    finally:
        await lock.release()
