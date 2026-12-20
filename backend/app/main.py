from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.agent.checkpointer import close_checkpointer, init_checkpointer
from app.agent.graph import build_assistant_graph
from app.api.v1.router import api_router
from app.core.redis import close_redis, init_redis
from app.db.session import engine
from app.models import Department, Employee, Role, User, UserRole

# 创建 FastAPI 应用实例


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 应用启动阶段：初始化 Redis 连接池与 LangGraph Checkpointer
    await init_redis()
    await init_checkpointer()
    # 清空图缓存，确保后续编译的 Agent 图绑定刚初始化好的 Checkpointer
    build_assistant_graph.cache_clear()
    print("应用启动，数据库引擎、Redis 与 Checkpointer 已准备")

    yield

    # 应用关闭阶段：统一释放 Redis、Checkpointer 与 SQLAlchemy 异步连接池
    await close_redis()
    await close_checkpointer()
    build_assistant_graph.cache_clear()
    await engine.dispose()
    print("应用关闭，数据库连接池、Redis 与 Checkpointer 已释放")

app = FastAPI(
    title="企业级智能知识库与业务助手系统",
    description="基于 LangChain 和 LangGraph 的企业智能助手",
    version="1.0.0",
    lifespan=lifespan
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