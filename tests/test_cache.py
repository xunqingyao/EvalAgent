"""
Redis 基础模块测试。

覆盖：
- RedisClientProvider 连接和关闭
- DistributedLock 获取、释放、互斥、TTL
- IdempotencyStore 首次请求、重复请求、结果缓存
- RateLimiter 限流、配额查询、重置

所有测试需要 Redis，标记为 integration。
"""

import asyncio

import pytest

from eval_agent.cache.redis import RedisClientProvider
from eval_agent.cache.locks import DistributedLock, interview_lock
from eval_agent.cache.idempotency import IdempotencyStore
from eval_agent.cache.rate_limit import RateLimiter

# =============================================================================
# 所有测试需要 Redis
# =============================================================================
pytestmark = pytest.mark.integration


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture(autouse=True)
def init_redis():
    """每个测试前初始化 Redis 连接。"""
    from eval_agent.config import init_config
    init_config(env_file=".env")
    RedisClientProvider.init()


@pytest.fixture(autouse=True)
async def cleanup_redis():
    """每个测试后清理测试过程中写入的 keys。"""
    yield
    client = RedisClientProvider.get_client()
    # 清理测试用的 keys（lock:* / idem:* / rate:*）
    for prefix in ["lock:test:", "idem:test:", "rate:test:"]:
        cursor = 0
        while True:
            cursor, keys = await client.scan(
                cursor, match=f"{prefix}*", count=100
            )
            if keys:
                await client.delete(*keys)
            if cursor == 0:
                break


# =============================================================================
# RedisClientProvider 测试
# =============================================================================


class TestRedisClientProvider:
    """测试 Redis 客户端连接管理。"""

    @pytest.mark.asyncio
    async def test_get_client_returns_valid_client(self):
        """get_client() 返回可用客户端，能 ping 通。"""
        client = RedisClientProvider.get_client()
        result = await client.ping()
        assert result is True

    @pytest.mark.asyncio
    async def test_get_client_is_singleton(self):
        """多次调用 get_client() 返回同一实例。"""
        c1 = RedisClientProvider.get_client()
        c2 = RedisClientProvider.get_client()
        assert c1 is c2

    @pytest.mark.asyncio
    async def test_set_and_get(self):
        """基本的 SET/GET 操作正常工作。"""
        client = RedisClientProvider.get_client()
        await client.set("test:key", "hello")
        value = await client.get("test:key")
        assert value.decode() == "hello"
        await client.delete("test:key")

    @pytest.mark.asyncio
    async def test_data_not_persisted_after_delete(self):
        """Redis 中的数据删除后不可再读取（证明是短期存储）。"""
        client = RedisClientProvider.get_client()
        await client.set("test:temp", "data", ex=60)
        assert await client.get("test:temp") is not None
        await client.delete("test:temp")
        assert await client.get("test:temp") is None


# =============================================================================
# DistributedLock 测试
# =============================================================================


class TestDistributedLock:
    """测试 Redis 分布式锁。"""

    @pytest.mark.asyncio
    async def test_acquire_lock_when_free(self):
        """空闲锁可以成功获取。"""
        lock = DistributedLock("test:acquire", ttl_seconds=5)
        result = await lock.acquire()
        assert result is True
        assert lock.is_held is True
        await lock.release()

    @pytest.mark.asyncio
    async def test_acquire_lock_when_held(self):
        """已被持有的锁不能被第二个实例获取。"""
        lock1 = DistributedLock("test:held", ttl_seconds=5)
        lock2 = DistributedLock("test:held", ttl_seconds=5)

        held = await lock1.acquire()
        assert held is True

        held2 = await lock2.acquire()
        assert held2 is False
        assert lock2.is_held is False

        await lock1.release()

    @pytest.mark.asyncio
    async def test_release_owned_lock(self):
        """持有者可以成功释放自己的锁。"""
        lock = DistributedLock("test:release_own", ttl_seconds=5)
        await lock.acquire()
        released = await lock.release()
        assert released is True
        assert lock.is_held is False

    @pytest.mark.asyncio
    async def test_release_unowned_lock(self):
        """非持有者不能释放别人的锁。"""
        lock1 = DistributedLock("test:release_other", ttl_seconds=5)
        lock2 = DistributedLock("test:release_other", ttl_seconds=5)

        await lock1.acquire()
        # lock2 也尝试以不同 holder_id 获取同一个锁（会失败）
        await lock2.acquire()

        # lock2 释放会失败（它不持有锁）
        released = await lock2.release()
        assert released is False

        # lock1 仍然持有锁
        assert lock1.is_held is True
        await lock1.release()

    @pytest.mark.asyncio
    async def test_lock_has_ttl(self):
        """锁必须有 TTL，过期后自动释放。"""
        lock = DistributedLock("test:ttl", ttl_seconds=1)
        await lock.acquire()
        assert lock.is_held is True

        # 等待锁过期
        await asyncio.sleep(1.5)

        # 过期后另一个人可以获取
        lock2 = DistributedLock("test:ttl", ttl_seconds=5)
        held = await lock2.acquire()
        assert held is True
        await lock2.release()

    @pytest.mark.asyncio
    async def test_lock_same_holder_reacquire(self):
        """同一持有者释放后再获取同一锁应成功。"""
        lock = DistributedLock("test:reacquire", ttl_seconds=5)
        await lock.acquire()
        await lock.release()

        # 释放后重新获取
        held = await lock.acquire()
        assert held is True
        await lock.release()

    @pytest.mark.asyncio
    async def test_async_context_manager(self):
        """async context manager 用法正常工作。"""
        async with DistributedLock("test:ctx", ttl_seconds=5) as lock:
            assert lock.is_held is True
        assert lock.is_held is False


# =============================================================================
# IdempotencyStore 测试
# =============================================================================


class TestIdempotencyStore:
    """测试幂等存储。"""

    @pytest.mark.asyncio
    async def test_first_request_is_not_duplicate(self):
        """首次请求 check_and_set 返回 True。"""
        store = IdempotencyStore()
        result = await store.check_and_set("test", "attempt_1", "key_abc")
        assert result is True

    @pytest.mark.asyncio
    async def test_second_request_is_duplicate(self):
        """重复请求 check_and_set 返回 False。"""
        store = IdempotencyStore()
        key = "turn_turn123"

        # 首次
        first = await store.check_and_set("test", "attempt_2", key)
        assert first is True

        # 重复
        second = await store.check_and_set("test", "attempt_2", key)
        assert second is False

    @pytest.mark.asyncio
    async def test_different_keys_not_duplicates(self):
        """不同 key 互不影响。"""
        store = IdempotencyStore()
        r1 = await store.check_and_set("test", "att_3", "key_a")
        r2 = await store.check_and_set("test", "att_3", "key_b")
        assert r1 is True
        assert r2 is True

    @pytest.mark.asyncio
    async def test_different_resource_ids_not_duplicates(self):
        """不同 resource_id 的同名 key 互不影响。"""
        store = IdempotencyStore()
        r1 = await store.check_and_set("test", "attempt_a", "same_key")
        r2 = await store.check_and_set("test", "attempt_b", "same_key")
        assert r1 is True
        assert r2 is True

    @pytest.mark.asyncio
    async def test_set_and_get_result(self):
        """首次请求的结果可以被缓存，重复请求可获取。"""
        store = IdempotencyStore()
        key = "submit_q1"

        # 首次
        await store.check_and_set("test", "att_4", key)
        await store.set_result("test", "att_4", key, '{"accepted": true}')

        # 获取缓存结果
        cached = await store.get_result("test", "att_4", key)
        assert cached == '{"accepted": true}'

    @pytest.mark.asyncio
    async def test_set_result_without_check_raises(self):
        """未先 check_and_set 就 set_result 应抛异常。"""
        store = IdempotencyStore()
        with pytest.raises(ValueError, match="不存在"):
            await store.set_result("test", "att_5", "no_check_key", "result")

    @pytest.mark.asyncio
    async def test_remove_idempotency_key(self):
        """remove 后该 key 不再存在。"""
        store = IdempotencyStore()
        await store.check_and_set("test", "att_6", "removable")
        await store.remove("test", "att_6", "removable")

        # remove 后再次 check 应成功
        again = await store.check_and_set("test", "att_6", "removable")
        assert again is True


# =============================================================================
# RateLimiter 测试
# =============================================================================


class TestRateLimiter:
    """测试滑动窗口速率限制。"""

    @pytest.mark.asyncio
    async def test_requests_within_limit(self):
        """请求数在限额内，全部允许。"""
        limiter = RateLimiter("test:within_limit", max_requests=5, window_seconds=60)
        await limiter.reset()

        for _ in range(5):
            result = await limiter.check()
            assert result is True

    @pytest.mark.asyncio
    async def test_requests_exceed_limit(self):
        """超过限额后请求被拒绝。"""
        limiter = RateLimiter("test:exceed", max_requests=3, window_seconds=60)
        await limiter.reset()

        # 前 3 次通过
        for _ in range(3):
            assert await limiter.check() is True
        # 第 4 次被拒绝
        assert await limiter.check() is False

    @pytest.mark.asyncio
    async def test_remaining_quota(self):
        """remaining() 返回正确的剩余配额。"""
        limiter = RateLimiter("test:remaining", max_requests=5, window_seconds=60)
        await limiter.reset()

        assert await limiter.remaining() == 5
        await limiter.check()
        assert await limiter.remaining() == 4
        await limiter.check()
        await limiter.check()
        assert await limiter.remaining() == 2

    @pytest.mark.asyncio
    async def test_reset_clears_all(self):
        """reset() 后配额恢复满额。"""
        limiter = RateLimiter("test:resetable", max_requests=3, window_seconds=60)
        await limiter.reset()

        # 消耗所有配额
        for _ in range(3):
            await limiter.check()
        assert await limiter.remaining() == 0

        # 重置
        await limiter.reset()
        assert await limiter.remaining() == 3

    @pytest.mark.asyncio
    async def test_different_keys_independent(self):
        """不同 key 的限流器互不影响。"""
        a = RateLimiter("test:key_a", max_requests=2, window_seconds=60)
        b = RateLimiter("test:key_b", max_requests=5, window_seconds=60)
        await a.reset()
        await b.reset()

        # 耗尽 a
        await a.check()
        await a.check()
        assert await a.check() is False

        # b 仍然有配额
        assert await b.check() is True
