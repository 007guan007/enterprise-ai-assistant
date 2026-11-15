from fastapi import APIRouter

router=APIRouter(prefix="/auth",tags=["用户认证"])

@router.get("/code")
async def get_code():
    return {
        "messages":"获取验证码成功"
    }

@router.post("/login")
async def login():
    return {
        "message": "登录接口正常"
    }
