
from fastapi import FastAPI
from app.api.v1.router import api_router
# 创建 FastAPI 应用实例
app = FastAPI(
    title="企业级智能知识库与业务助手系统",
    description="基于 LangChain 和 LangGraph 的企业智能助手",
    version="1.0.0"
)


@app.get("/")
async def root():
    """系统首页"""
    return {
        "message": "企业级智能知识库与业务助手系统启动成功",
        "version": "1.0.0"
    }


@app.get("/health")
async def health_check():
    """健康检查接口"""
    return {
        "status": "ok",
        "message": "服务运行正常"
    }
app.include_router(api_router)