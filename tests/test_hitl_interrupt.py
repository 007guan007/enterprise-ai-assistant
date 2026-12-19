"""LangGraph interrupt() 人工确认（HITL）与 /chat/resume 越权拦截单元测试。"""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import Command

from app.agent.state import AgentState
from app.agent.tools.business import submit_leave_application
from app.core.dependencies import get_current_user
from app.main import app
from app.models.user import User


def _build_tool_only_graph():
    """构建仅包含 ToolNode 的最小持久化图，直接验证真实 interrupt() 挂起与 Command(resume) 恢复"""

    builder = StateGraph(AgentState)
    builder.add_node("tools", ToolNode([submit_leave_application]))
    builder.add_edge(START, "tools")
    builder.add_edge("tools", END)
    return builder.compile(checkpointer=MemorySaver())


def _leave_tool_call_state(
    *,
    user_id: int = 3,
    leave_type: str = "annual",
    start_date: str = "2026-12-22",
    end_date: str = "2026-12-23",
    reason: str = "回家探亲",
) -> dict:
    ai_msg = AIMessage(
        content="",
        tool_calls=[
            {
                "id": "call_leave_1",
                "name": "submit_leave_application",
                "args": {
                    "leave_type": leave_type,
                    "start_date": start_date,
                    "end_date": end_date,
                    "reason": reason,
                },
            }
        ],
    )
    return {
        "messages": [ai_msg],
        "intent": "business",
        "user_id": user_id,
        "knowledge_base_id": None,
        "sources": [],
    }


@pytest.mark.anyio
async def test_submit_leave_invalid_date_returns_hint_without_interrupt():
    """结束日期早于开始日期时应在 interrupt 前直接拦住，不弹无效确认卡"""

    graph = _build_tool_only_graph()
    config = {"configurable": {"thread_id": "u3_invalid_date"}}

    result = await graph.ainvoke(
        _leave_tool_call_state(start_date="2026-12-25", end_date="2026-12-20"),
        config=config,
    )
    snapshot = await graph.aget_state(config)

    assert not snapshot.interrupts
    assert "结束日期不能早于开始日期" in result["messages"][-1].content


@pytest.mark.anyio
async def test_submit_leave_interrupt_then_approve_calls_service():
    """触发 interrupt 挂起时不落库；收到 approved=True 后调用请假服务完成落库"""

    graph = _build_tool_only_graph()
    config = {"configurable": {"thread_id": "u3_approve_case"}}

    fake_session_ctx = AsyncMock()
    fake_session_ctx.__aenter__.return_value = AsyncMock()
    fake_session_ctx.__aexit__.return_value = None

    fake_application = SimpleNamespace(
        id=99,
        days=Decimal("2"),
        start_date=date(2026, 12, 22),
        end_date=date(2026, 12, 23),
    )

    with (
        patch(
            "app.agent.tools.business.AsyncSessionFactory",
            return_value=fake_session_ctx,
        ),
        patch(
            "app.agent.tools.business.leave_application_service.create_application",
            new=AsyncMock(return_value=fake_application),
        ) as mock_create,
    ):
        # 第一步：触发 interrupt() 挂起，绝不能提前写库
        await graph.ainvoke(_leave_tool_call_state(), config=config)
        snapshot = await graph.aget_state(config)

        assert len(snapshot.interrupts) == 1
        interrupt_val = snapshot.interrupts[0].value
        assert interrupt_val["action"] == "submit_leave_application"
        assert interrupt_val["payload"]["days"] == 2
        assert interrupt_val["payload"]["leave_type_label"] == "年假"
        mock_create.assert_not_called()

        # 第二步：用户点确认提交，Command(resume) 恢复并落库
        resumed = await graph.ainvoke(
            Command(resume={"approved": True}), config=config
        )
        mock_create.assert_awaited_once()
        assert "单号：#99" in resumed["messages"][-1].content


@pytest.mark.anyio
async def test_submit_leave_interrupt_then_cancel_skips_db_write():
    """用户点取消（approved=False）后不调用写库服务，返回取消提示"""

    graph = _build_tool_only_graph()
    config = {"configurable": {"thread_id": "u3_cancel_case"}}

    with patch(
        "app.agent.tools.business.leave_application_service.create_application",
        new=AsyncMock(),
    ) as mock_create:
        await graph.ainvoke(_leave_tool_call_state(), config=config)
        resumed = await graph.ainvoke(
            Command(resume={"approved": False}), config=config
        )

        mock_create.assert_not_called()
        assert "已取消" in resumed["messages"][-1].content


@pytest.mark.anyio
async def test_resume_endpoint_blocks_cross_user_thread_id_with_404(async_client):
    """用户 5 尝试恢复属于用户 3 的 thread_id 时，开流前直接返回 404 防越权"""

    async def _fake_user_5():
        return User(id=5, username="other_user", password_hash="x", status="active")

    app.dependency_overrides[get_current_user] = _fake_user_5
    try:
        response = await async_client.post(
            "/api/v1/assistant/chat/resume",
            json={
                "thread_id": "u3_belong_to_zhangsan",
                "approved": True,
                "message": "帮我请年假",
                "conversation_id": None,
            },
        )
        assert response.status_code == 404
    finally:
        app.dependency_overrides.pop(get_current_user, None)
