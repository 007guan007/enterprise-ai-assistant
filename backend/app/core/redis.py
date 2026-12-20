import json
import logging

import redis.asyncio as aioredis

from app.core.config import settings

logger = logging.getLogger(__name__)

# 模块级异步 Redis 客户端（内部自带连接池），由 FastAPI lifespan 托管生命周期
_redis_client: aioredis.Redis | None = None


def auth_cache_key(user_id: int) -> str:
    """统一生成用户鉴权与角色缓存的 Redis Key"""

    return f"user:auth:{user_id}"


async def init_redis() -> aioredis.Redis | None:
    """初始化异步 Redis 连接池并探活（在 FastAPI lifespan 启动时调用）。

    - aioredis.from_url (来自 redis.asyncio)：按连接串创建带连接池的异步客户端；
      decode_responses=True 让读出的值自动为 str 而不是 bytes。
    - client.ping() (来自 redis.asyncio)：探活确认 Redis 可达；
      若连不上（如本地未启 Redis），平滑降级为 None，不阻塞应用启动。
    """

    global _redis_client

    if _redis_client is not None:
        return _redis_client

    client = aioredis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    try:
        await client.ping()
        _redis_client = client
        logger.info("Redis 异步客户端初始化成功")
        return client
    except Exception as exc:
        await client.aclose()
        logger.warning("Redis 连接不可用，缓存与限流将自动平滑降级: %s", exc)
        _redis_client = None
        return None


async def close_redis() -> None:
    """应用关闭时释放 Redis 异步连接池（client.aclose 来自 redis.asyncio）"""

    global _redis_client

    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


def get_redis_client() -> aioredis.Redis | None:
    """获取当前可用的异步 Redis 客户端；不可用时返回 None"""

    return _redis_client


async def get_cached_user_auth(user_id: int) -> dict | None:
    """读取用户状态与角色缓存（Cache-Aside 读路径）；未命中或异常返回 None"""

    client = get_redis_client()
    if client is None:
        return None

    try:
        # client.get (来自 redis.asyncio)：按 Key 读取字符串，不存在返回 None
        raw = await client.get(auth_cache_key(user_id))
        if not raw:
            return None
        return json.loads(raw)
    except Exception as exc:
        logger.warning("读取 Redis 鉴权缓存失败，回退查库: %s", exc)
        return None


async def set_cached_user_auth(
    user_id: int,
    username: str,
    status: str,
    role_codes: list[str],
) -> None:
    """回写用户状态与角色缓存，并设置 TTL 自动过期（Cache-Aside 回填路径）"""

    client = get_redis_client()
    if client is None:
        return

    payload = json.dumps(
        {
            "id": user_id,
            "username": username,
            "status": status,
            "role_codes": role_codes,
        },
        ensure_ascii=False,
    )
    try:
        # client.set(..., ex=TTL) (来自 redis.asyncio)：写入字符串并设过期秒数
        await client.set(
            auth_cache_key(user_id),
            payload,
            ex=settings.AUTH_CACHE_TTL_SECONDS,
        )
    except Exception as exc:
        logger.warning("写入 Redis 鉴权缓存失败（不影响主流程）: %s", exc)


async def invalidate_user_auth_cache(user_id: int) -> None:
    """主动删除用户鉴权缓存（管理员禁用账号或调整角色时调用，保证零延迟生效）"""

    client = get_redis_client()
    if client is None:
        return

    try:
        # client.delete (来自 redis.asyncio)：立即删除指定 Key
        await client.delete(auth_cache_key(user_id))
    except Exception as exc:
        logger.warning("删除 Redis 鉴权缓存失败: %s", exc)
