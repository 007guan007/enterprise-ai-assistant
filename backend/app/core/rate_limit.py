import logging
import time
import uuid

from fastapi import Depends, HTTPException
from starlette import status

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.core.redis import get_redis_client
from app.models.user import User

logger = logging.getLogger(__name__)


async def check_ai_rate_limit(
    user_id: int,
    *,
    max_requests: int | None = None,
    window_seconds: int | None = None,
) -> tuple[bool, int]:
    """基于 Redis ZSet（有序集合）的滑动窗口限流。

    核心步骤（使用 redis.asyncio 的 pipeline 批量发送减少网络往返）：
    1. zremrangebyscore：清理窗口之外（早于 now - window_seconds）的旧请求记录；
    2. zcard：统计当前滑动窗口内的请求数；若已达上限直接拒绝（不把被拒请求记入窗口）；
    3. zadd + expire：放行并记录本次请求时间戳，同时刷新 Key 过期时间避免冷数据常驻内存。

    当 Redis 未启用或临时不可用时，记录告警并放行（平滑降级，不阻断主业务）。
    返回 (是否放行, 当前窗口内请求数)。
    """

    client = get_redis_client()
    if client is None:
        return True, 0

    limit = (
        settings.AI_RATE_LIMIT_REQUESTS
        if max_requests is None
        else max_requests
    )
    window = (
        settings.AI_RATE_LIMIT_WINDOW_SECONDS
        if window_seconds is None
        else window_seconds
    )

    key = f"ratelimit:ai:{user_id}"
    # time.time() (Python 标准库)：获取当前秒级时间戳（浮点，精确到毫秒）
    now = time.time()
    window_start = now - window

    try:
        # 第 1 组管道：清理过期记录 + 统计当前窗口内次数
        async with client.pipeline(transaction=True) as pipe:
            pipe.zremrangebyscore(key, 0, window_start)
            pipe.zcard(key)
            _, current_count = await pipe.execute()

        if int(current_count) >= limit:
            return False, int(current_count)

        # 第 2 组管道：未超限时记入本次请求（加随机后缀防同毫秒并发覆盖）并刷新 TTL
        member = f"{now}:{uuid.uuid4().hex[:8]}"
        async with client.pipeline(transaction=True) as pipe:
            pipe.zadd(key, {member: now})
            pipe.expire(key, window)
            await pipe.execute()

        return True, int(current_count) + 1

    except Exception as exc:
        logger.warning("Redis 限流检查异常，自动降级放行: %s", exc)
        return True, 0


async def rate_limit_assistant(
    current_user: User = Depends(get_current_user),
) -> User:
    """FastAPI 路由依赖：先完成 JWT 鉴权，再对当前用户执行 AI 对话滑动窗口限流。

    超限时返回标准 HTTP 429 Too Many Requests，保护 DeepSeek / 百炼 Token 额度。
    """

    allowed, _ = await check_ai_rate_limit(current_user.id)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"提问过于频繁，每 {settings.AI_RATE_LIMIT_WINDOW_SECONDS} 秒"
                f"最多允许 {settings.AI_RATE_LIMIT_REQUESTS} 次，请稍后再试"
            ),
        )
    return current_user
