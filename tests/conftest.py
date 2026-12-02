"""pytest 公共配置：把 backend/ 加入导入路径，并提供异步 HTTP 客户端夹具。"""

import sys
from pathlib import Path

import httpx
import pytest

# 允许在项目根目录直接运行 pytest 时导入 backend 下的 app.*
BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


@pytest.fixture
def anyio_backend() -> str:
    """固定使用 asyncio 跑异步测试，不触发 trio 后端"""

    return "asyncio"


@pytest.fixture
async def async_client():
    """进程内 FastAPI 异步测试客户端，无需单独启动 uvicorn"""

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as client:
        yield client
