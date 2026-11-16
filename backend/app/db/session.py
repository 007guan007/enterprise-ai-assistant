from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.core.config import settings


# 创建异步数据库引擎
engine = create_async_engine(
    url=settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_size=10,
    max_overflow=20,
    pool_timeout=10,
    pool_recycle=3600,
    pool_pre_ping=True,
)
AsyncSessionFactory=async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
)


async def get_db()->AsyncGenerator[AsyncSession,None]:
    async with AsyncSessionFactory()as session:
        yield session