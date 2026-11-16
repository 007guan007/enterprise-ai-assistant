from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
router = APIRouter(
    prefix="/health",
    tags=["系统管理"]
)


@router.get("")
async def health_check():
    return {
        "status": "ok",
        "message": "服务运行正常"
    }

@router.get("/database")
async def database_health_check(
        db:AsyncSession=Depends(get_db)
):
    result = await db.execute(text("SELECT 1;"))

    return {"status": "ok", "database":  result.scalar_one()}