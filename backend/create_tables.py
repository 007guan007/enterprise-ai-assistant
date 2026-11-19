import asyncio

import app.models  # noqa: F401  导入全部模型，确保注册到 Base.metadata
from app.models import Base
from app.db.session import engine


async def create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    print("数据库表创建完成！")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(create_tables())
