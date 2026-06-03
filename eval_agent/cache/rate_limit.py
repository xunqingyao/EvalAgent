"""
Redis 速率限制（Rate Limiter）。

使用滑动窗口算法限制操作频率，防止滥用。

使用场景（按设计文档 §21 / §6）：
- 模型验证限流：rate:model_validate:{workspace_id}
- 候选人链接访问限流：rate:candidate_link:{token_hash}
- 回答提交限流：rate:answer_submit:{attempt_id}
- LLM 调用重试节流：rate:llm_retry:{task_id}:{step_id}

设计要点：
- 使用 Redis sorted set 实现滑动窗口
- 不依赖 Redis 持久化（RDB/AOF 可能丢失），漏桶状态下限流器自动恢复
- 限流仅用于保护系统，不替代业务权限校验
"""

from __future__ import annotations

import time

import redis.asyncio as redis

from eval_agent.cache.redis import RedisClientProvider


class RateLimiter:
    """
    滑动窗口速率限制器。

    使用 Redis sorted set 存储每次请求的时间戳。
    每次检查时先清理窗口外的旧记录，再判断窗口内剩余配额。

    用法：
        limiter = RateLimiter("model_validate:ws_123", max_requests=10, window_seconds=60)
        if await limiter.check():
            # 执行操作
            ...
        else:
            raise HTTPException(status_code=429)
    """

    def __init__(
        self,
        resource_key: str,
        max_requests: int = 10,
        window_seconds: int = 60,
        *,
        redis_client: redis.Redis | None = None,
    ):
        """
        初始化限流器。

        Args:
            resource_key: 被限流的资源标识，会加前缀 "rate:" 作为 Redis key。
                          格式建议 "rate:{resource_type}:{resource_id}"。
            max_requests: 窗口内最大请求数。
            window_seconds: 滑动窗口时长（秒）。
            redis_client: Redis 客户端，不传则从 RedisClientProvider 获取。
        """
        # 统一加 rate: 前缀
        self._key = (
            f"rate:{resource_key}"
            if not resource_key.startswith("rate:")
            else resource_key
        )
        self._max = max_requests
        self._window = window_seconds
        self._redis = redis_client

    @property
    def _client(self) -> redis.Redis:
        """延迟获取 Redis 客户端。"""
        return self._redis or RedisClientProvider.get_client()

    async def check(self) -> bool:
        """
        检查当前时间窗口内是否还有剩余配额。

        内部流程：
        1. 计算当前窗口起点时间
        2. 移除窗口外的旧记录（清理过期时间戳）
        3. 统计窗口内的请求数
        4. 如果未超限，记录当前请求时间戳

        Returns:
            True 表示未超限，请求被允许。
            False 表示已超限，请求被拒绝。
        """
        now_ms = int(time.time() * 1000)
        # 窗口起点：当前时间 - 窗口时长（毫秒）
        window_start_ms = now_ms - (self._window * 1000)

        # Lua 脚本：原子执行清理、计数、记录三步操作
        lua_script = """
        local key = KEYS[1]
        local now = tonumber(ARGV[1])
        local window_start = tonumber(ARGV[2])
        local max_requests = tonumber(ARGV[3])
        local ttl = tonumber(ARGV[4])

        -- 1. 清理窗口外的旧记录
        redis.call("ZREMRANGEBYSCORE", key, 0, window_start)

        -- 2. 统计窗口内的请求数
        local count = redis.call("ZCARD", key)

        -- 3. 如果未超限，记录当前请求
        if count < max_requests then
            redis.call("ZADD", key, now, now .. "-" .. count)
            -- 设置 key 过期时间（窗口时长 + 缓冲）
            redis.call("EXPIRE", key, ttl)
            return 1
        else
            return 0
        end
        """

        result = await self._client.eval(
            lua_script,
            1,  # KEYS 数量
            self._key,  # KEYS[1]
            now_ms,  # ARGV[1]
            window_start_ms,  # ARGV[2]
            self._max,  # ARGV[3]
            self._window + 10,  # ARGV[4]: TTL = 窗口时长 + 10s 缓冲
        )
        return bool(result)

    async def remaining(self) -> int:
        """
        查询当前窗口内的剩余配额数量。

        Returns:
            剩余可请求次数。
        """
        now_ms = int(time.time() * 1000)
        window_start_ms = now_ms - (self._window * 1000)

        # 先清理过期数据
        await self._client.zremrangebyscore(
            self._key, 0, window_start_ms
        )
        # 统计窗口内请求数
        count = await self._client.zcard(self._key)
        remaining = self._max - count
        return max(0, remaining)

    async def reset(self) -> None:
        """
        重置限流器，清除所有记录。

        用于管理员手动重置限流，或测试场景。
        """
        await self._client.delete(self._key)
