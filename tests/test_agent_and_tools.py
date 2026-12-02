"""LangGraph Agent 状态 Reducer、工具安全红线与缓存复用单元测试。"""

from app.agent.graph import build_assistant_graph
from app.agent.state import merge_sources
from app.agent.tools.business import business_tools
from app.agent.tools.knowledge import build_knowledge_search_tool
from app.rag.llm import get_chat_model


def test_merge_sources_deduplicates_without_mutating_input():
    """并行工具写入 sources 时按 (doc_id, text) 去重合并，且不修改原列表"""

    existing = [
        {"doc_id": 1, "text": "年假需提前 3 天申请", "score": 0.91},
    ]
    incoming = [
        {"doc_id": 1, "text": "年假需提前 3 天申请", "score": 0.90},  # 重复
        {"doc_id": 2, "text": "病假需提供医院证明", "score": 0.85},  # 新增
    ]

    merged = merge_sources(existing, incoming)

    assert len(merged) == 2
    assert merged[0]["doc_id"] == 1
    assert merged[1]["doc_id"] == 2
    # 确保原列表未被原地修改
    assert len(existing) == 1


def test_tools_never_expose_sensitive_ids_to_llm():
    """安全红线：暴露给大模型的工具参数 Schema 中绝对不能包含 user_id 或 knowledge_base_id"""

    knowledge_tool = build_knowledge_search_tool()
    all_tools = [knowledge_tool, *business_tools]

    for tool_obj in all_tools:
        # tool_call_schema 才是实际下发给大模型 Function Calling 的参数定义
        schema = tool_obj.tool_call_schema.model_json_schema()
        exposed_fields = set(schema.get("properties", {}).keys())

        assert "user_id" not in exposed_fields, (
            f"工具 {tool_obj.name} 暴露了 user_id 给模型"
        )
        assert "knowledge_base_id" not in exposed_fields, (
            f"工具 {tool_obj.name} 暴露了 knowledge_base_id 给模型"
        )


def test_graph_and_chat_model_cache_reuse():
    """编译后的无状态图与多温度 ChatOpenAI 客户端均应命中 lru_cache"""

    g1 = build_assistant_graph()
    g2 = build_assistant_graph()
    assert g1 is g2

    m0 = get_chat_model(temperature=0)
    get_chat_model(temperature=0.2)
    get_chat_model(temperature=0.7)
    assert get_chat_model(temperature=0) is m0
