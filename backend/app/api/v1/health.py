from fastapi import APIRouter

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