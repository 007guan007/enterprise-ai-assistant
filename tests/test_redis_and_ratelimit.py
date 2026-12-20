"""Redis 鉴权缓存（Cache-Aside）与 ZSet 滑动窗口限流单元测试（零外部 Redis 依赖）。"""

from unittest.mock import AsyncMock, patch

import pytest

from app.core.dependencies import get_current_user
from app.core.rate_limit import check_ai_rate_limit
from app.core.redis import (
    auth_cache_key,
    get_cached_user_auth,
    invalidate_user_auth_cache,
    set_cached_user_auth,
)
from app.core.security import create_access_token
from app.main import app
from app.models.user import User


class _FakePipeline:
    """模拟 redis.asyncio.pipeline，支持 ZSet 滑动窗口命令的批量执行"""

    def __init__(self, store: "_FakeRedis"):
        self._store = store
        self._ops: list[tuple] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    def zremrangebyscore(self, key: str, min_score: float, max_score: float):
        self._ops.append(("zremrangebyscore", key, min_score, max_score))
        return self

    def zcard(self, key: str):
        self._ops.append(("zcard", key))
        return self

    def zadd(self, key: str, mapping: dict[str, float]):
        self._ops.append(("zadd", key, mapping))
        return self

    def expire(self, key: str, seconds: int):
        self._ops.append(("expire", key, seconds))
        return self

    async def execute(self) -> list:
        results = []
        for op in self._ops:
            name = op[0]
            if name == "zremrangebyscore":
                _, key, min_s, max_s = op
                zset = self._store.zsets.setdefault(key, {})
                to_del = [m for m, s in zset.items() if min_s <= s <= max_s]
                for m in to_del:
                    del zset[m]
                results.append(len(to_del))
            elif name == "zcard":
                _, key = op
                results.append(len(self._store.zsets.get(key, {})))
            elif name == "zadd":
                _, key, mapping = op
                zset = self._store.zsets.setdefault(key, {})
                zset.update(mapping)
                results.append(len(mapping))
            elif name == "expire":
                results.append(True)
        self._ops.clear()
        return results


class _FakeRedis:
    """进程内轻量假 Redis：覆盖 String 与 ZSet 核心接口"""

    def __init__(self):
        self.kv: dict[str, str] = {}
        self.zsets: dict[str, dict[str, float]] = {}

    async def get(self, key: str) -> str | None:
        return self.kv.get(key)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self.kv[key] = value
        return True

    async def delete(self, key: str) -> int:
        return 1 if self.kv.pop(key, None) is not None else 0

    def pipeline(self, transaction: bool = True) -> _FakePipeline:
        return _FakePipeline(self)


@pytest.mark.anyio
async def test_auth_cache_set_get_and_invalidate():
    """验证 Cache-Aside 写入、读取与主动删除缓存闭环"""

    fake = _FakeRedis()
    with patch("app.core.redis.get_redis_client", return_value=fake):
        assert await get_cached_user_auth(3) is None

        await set_cached_user_auth(3, "zhangsan", "active", ["EMPLOYEE"])
        cached = await get_cached_user_auth(3)
        assert cached is not None
        assert cached["username"] == "zhangsan"
        assert cached["role_codes"] == ["EMPLOYEE"]

        await invalidate_user_auth_cache(3)
        assert auth_cache_key(3) not in fake.kv
        assert await get_cached_user_auth(3) is None


@pytest.mark.anyio
async def test_auth_cache_hit_skips_database_query(async_client):
    """命中 Redis 鉴权缓存时，/api/v1/auth/me 鉴权阶段不应再查 users 表"""

    fake = _FakeRedis()
    token = create_access_token(user_id=3)

    with (
        patch("app.core.redis.get_redis_client", return_value=fake),
        patch(
            "app.core.dependencies.user_repository.get_by_id_with_roles",
            new=AsyncMock(),
        ) as mock_db_user,
    ):
        await set_cached_user_auth(3, "zhangsan", "disabled", ["EMPLOYEE"])

        # 缓存中标记为 disabled → 直接 401，且不查数据库
        resp = await async_client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 401
        mock_db_user.assert_not_called()


@pytest.mark.anyio
async def test_rate_limit_sliding_window_blocks_and_returns_429(async_client):
    """滑动窗口达到阈值后应拦截后续请求，并在 AI 对话接口返回 HTTP 429"""

    fake = _FakeRedis()
    with patch("app.core.rate_limit.get_redis_client", return_value=fake):
        ok1, c1 = await check_ai_rate_limit(3, max_requests=2, window_seconds=60)
        ok2, c2 = await check_ai_rate_limit(3, max_requests=2, window_seconds=60)
        ok3, c3 = await check_ai_rate_limit(3, max_requests=2, window_seconds=60)

        assert (ok1, c1) == (True, 1)
        assert (ok2, c2) == (True, 2)
        assert (ok3, c3) == (False, 2)

    async def _fake_user_3():
        return User(id=3, username="zhangsan", password_hash="x", status="active")

    app.dependency_overrides[get_current_user] = _fake_user_3
    try:
        with (
            patch("app.core.rate_limit.get_redis_client", return_value=fake),
            patch("app.core.rate_limit.settings.AI_RATE_LIMIT_REQUESTS", 2),
        ):
            resp = await async_client.post(
                "/api/v1/assistant/chat",
                json={"message": "你好"},
            )
            assert resp.status_code == 429
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.mark.anyio
async def test_rate_limit_degrades_gracefully_when_redis_unavailable():
    """Redis 不可用时限流检查应平滑降级放行，不阻断正常请求"""

    with patch("app.core.rate_limit.get_redis_client", return_value=None):
        allowed, count = await check_ai_rate_limit(3, max_requests=1, window_seconds=60)
        assert allowed is True
        assert count == 0
