"""RAG 文档切分器单元测试：中文递归切分与 Markdown 标题感知切分。"""

from app.rag.splitter import CHUNK_SIZE, split_document


def test_split_recursive_preserves_page_and_chunk_size():
    """PDF/TXT 按页切分：保留来源页码，递增全局 chunk_index，且块长受控"""

    long_paragraph = "公司员工每年享有带薪年假，请假需提前在系统提交申请。" * 30
    pages = [
        {"page": 1, "text": long_paragraph},
        {"page": 2, "text": "报销需在费用发生后 30 日内提交发票。"},
    ]

    chunks = split_document(pages, file_type="pdf")

    assert len(chunks) >= 3
    assert chunks[0]["page"] == 1
    assert chunks[-1]["page"] == 2
    # 全局 chunk_index 从 0 连续递增
    assert [c["chunk_index"] for c in chunks] == list(range(len(chunks)))
    # 每块长度不超过 CHUNK_SIZE
    assert all(len(c["text"]) <= CHUNK_SIZE for c in chunks)


def test_split_markdown_extracts_header_hierarchy():
    """Markdown 标题感知切分：把 #/##/### 标题层级写入 metadata.headers，且 page 为 None"""

    md_text = (
        "# 员工手册\n\n"
        "## 考勤与休假\n\n"
        "### 年假规定\n\n"
        "工作满 1 年不满 10 年的员工享有 5 天带薪年假。\n\n"
        "## 费用报销\n\n"
        "差旅报销需附行程单与电子发票。\n"
    )
    chunks = split_document([{"page": None, "text": md_text}], file_type="md")

    assert len(chunks) == 2
    assert chunks[0]["page"] is None
    assert chunks[0]["headers"] == {
        "h1": "员工手册",
        "h2": "考勤与休假",
        "h3": "年假规定",
    }
    assert chunks[1]["headers"] == {
        "h1": "员工手册",
        "h2": "费用报销",
    }
