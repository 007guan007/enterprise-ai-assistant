import re

from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

# 中文制度文档常见章节/小节边界（行首“一、”“二、”或“1.1 ”“1.2 ”），
# 优先按语义小节切开，避免把不同主题和表格硬凑进同一个 500 字块中造成主题稀释
_SECTION_BOUNDARY = re.compile(
    r"\n(?=(?:[一二三四五六七八九十]+、|\d+\.\d+\s))"
)

# 中文友好的分隔符，优先级从高到低：
# 先按空行（段落）切，再按单换行、中文句号/问号/感叹号/分号/逗号，
# 最后才按空格和单个字符硬切，尽量保证语义完整
CHINESE_SEPARATORS = ["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""]

# Markdown 要识别的标题层级，切出来的标题会写进每块的元数据
MARKDOWN_HEADERS = [
    ("#", "h1"),
    ("##", "h2"),
    ("###", "h3"),
]

# 元数据里可能出现的标题键：从上面派生，写入和读取两端共用，
# 以后增删标题层级只改 MARKDOWN_HEADERS 一处，读写自动同步
HEADER_LEVELS = tuple(level for _, level in MARKDOWN_HEADERS)

# 每个文本块的字符数：约一个完整段落，检索粒度与上下文完整性的平衡点
CHUNK_SIZE = 500

# 相邻块的重叠字符数：防止关键句正好被切在边界上、两边都残缺
CHUNK_OVERLAP = 50


def split_document(pages: list[dict], file_type: str) -> list[dict]:
    """把按页文本切成小段，返回带元数据的块列表。

    每块形如：
        {"text": 块内容, "page": 页码或 None, "chunk_index": 全局序号,
         "headers": {"h1": "...", "h2": "..."} 或 {}}

    Markdown 走标题感知切分，其余（PDF/TXT）走递归字符切分。
    """

    if file_type == "md":
        return _split_markdown(pages)

    return _split_recursive(pages)


def _split_recursive(pages: list[dict]) -> list[dict]:
    """章节感知 + 递归字符切分：PDF/TXT 适用。

    先按中文制度常见章节/小节边界（如“一、”“1.2 ”）分节，
    单节不超过 CHUNK_SIZE 时完整保留（防止表格被拦腰切碎或主题稀释），
    超长小节再交给递归切分器按中文标点细分。
    """

    splitter = _build_recursive_splitter()
    chunks: list[dict] = []

    # 逐页处理，这样每个块都能记住来源页码
    for page in pages:
        sections = _SECTION_BOUNDARY.split(page["text"])
        for section in sections:
            section_text = section.strip()
            if not section_text:
                continue

            for piece in splitter.split_text(section_text):
                text = piece.strip()
                if not text:
                    continue

                chunks.append(
                    {
                        "text": text,
                        "page": page.get("page"),
                        "chunk_index": len(chunks),  # 全局递增序号，从 0 开始
                        "headers": {},
                    }
                )

    return chunks


def _split_markdown(pages: list[dict]) -> list[dict]:
    """Markdown 标题感知切分：先按 #/##/### 分出章节，再细分超长章节"""

    # Markdown 由纯文本加载，loader 只会返回一段；空文档由 service 层在调用前拦截
    full_text = pages[0]["text"]

    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=MARKDOWN_HEADERS
    )
    # 切出的每个 section 都是 Document，metadata 里带 h1/h2/h3 标题
    sections = header_splitter.split_text(full_text)

    splitter = _build_recursive_splitter()
    chunks: list[dict] = []

    for section in sections:
        # 单个章节可能仍然超长，再用递归切分器细分
        for piece in splitter.split_text(section.page_content):
            text = piece.strip()
            if not text:
                continue

            chunks.append(
                {
                    "text": text,
                    "page": None,  # Markdown 没有页码
                    "chunk_index": len(chunks),
                    "headers": section.metadata,  # 如 {"h1": "员工手册", "h2": "请假制度"}
                }
            )

    return chunks


def _build_recursive_splitter() -> RecursiveCharacterTextSplitter:
    """构造递归切分器，中文分隔符 + 按字符计长度"""

    return RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=CHINESE_SEPARATORS,
        length_function=len,  # 按字符数计算，不依赖特定 tokenizer
    )
