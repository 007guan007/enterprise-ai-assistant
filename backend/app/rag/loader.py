from pathlib import Path

from pypdf import PdfReader


def load_document(file_path: Path, file_type: str) -> list[dict]:
    """读取文档，返回按页组织的文本。

    返回列表每项形如 {"page": 页码或 None, "text": 该页文字}。
    按页拆开是为了后面切块时能记下来源页码，回答可以溯源到第几页。
    """

    if file_type == "pdf":
        return _load_pdf(file_path)

    # TXT 和 Markdown 都是纯文本，没有页的概念
    return _load_plain_text(file_path)


def _load_pdf(file_path: Path) -> list[dict]:
    """用 pypdf 逐页提取 PDF 文本，跳过没有文字的页（如纯图片页）"""

    reader = PdfReader(str(file_path))

    pages: list[dict] = []
    # start=1：页码从 1 开始，符合用户阅读习惯
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""

        # 空白页不返回，避免生成空块
        if text.strip():
            pages.append({"page": page_number, "text": text})

    return pages


def _load_plain_text(file_path: Path) -> list[dict]:
    """读取 TXT / Markdown 文本文件"""

    # errors="ignore"：遇到个别非法编码字符直接跳过，不让整个文档解析失败
    text = file_path.read_text(encoding="utf-8", errors="ignore")

    if not text.strip():
        return []

    # 纯文本没有页码，page 记为 None
    return [{"page": None, "text": text}]
