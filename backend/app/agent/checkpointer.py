import logging

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool

from app.core.config import settings

logger = logging.getLogger(__name__)

# 运行期由 FastAPI lifespan 托管的持久化 Checkpointer 与连接池
_pool: AsyncConnectionPool | None = None
_checkpointer: BaseCheckpointSaver | None = None
# 未走 lifespan（如零数据库依赖的 pytest 单测）时的内存回退实例
_memory_fallback = MemorySaver()


def _to_psycopg_dsn(database_url: str) -> str:
    """把 SQLAlchemy 的 postgresql+asyncpg:// 连接串转成 psycopg 标准 postgresql://"""

    return database_url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def init_checkpointer() -> BaseCheckpointSaver:
    """初始化 PostgreSQL 持久化 Checkpointer 并幂等建表（在 FastAPI lifespan 启动时调用）。

    autocommit=True 是 LangGraph setup() 内部建表/建索引的官方要求；
    若在受限环境（如 Windows ProactorEventLoop 或无外部库环境）初始化失败，
    记录告警并回退到内存 MemorySaver，避免阻塞应用启动。
    """

    global _pool, _checkpointer

    if _checkpointer is not None:
        return _checkpointer

    dsn = _to_psycopg_dsn(settings.DATABASE_URL)
    pool = AsyncConnectionPool(
        conninfo=dsn,
        max_size=5,
        kwargs={"autocommit": True, "prepare_threshold": 0},
        open=False,
    )
    try:
        await pool.open()
        saver = AsyncPostgresSaver(pool)
        await saver.setup()
        _pool = pool
        _checkpointer = saver
        logger.info("LangGraph AsyncPostgresSaver 初始化成功")
        return saver
    except Exception as exc:
        await pool.close()
        logger.warning(
            "AsyncPostgresSaver 初始化失败，回退至内存 MemorySaver: %s", exc
        )
        _checkpointer = _memory_fallback
        return _checkpointer


async def close_checkpointer() -> None:
    """优雅释放 Checkpointer 底层连接池（在 FastAPI lifespan 关闭时调用）"""

    global _pool, _checkpointer

    if _pool is not None:
        await _pool.close()
        _pool = None
    _checkpointer = None


def get_checkpointer() -> BaseCheckpointSaver:
    """获取当前可用的 Checkpointer：运行期返回 PostgresSaver，单测期返回 MemorySaver"""

    return _checkpointer if _checkpointer is not None else _memory_fallback
