from functools import lru_cache

from langchain_openai import OpenAIEmbeddings

from app.core.config import settings

# 阿里云百炼 text-embedding-v1 输出向量维度
EMBEDDING_DIM = 1536


@lru_cache(maxsize=1)
def get_embedding_model() -> OpenAIEmbeddings:
    """获取百炼向量模型实例（通过 OpenAI 兼容协议接入）。"""
    if not settings.ALIYUN_API_KEY:
        raise RuntimeError("未配置 ALIYUN_API_KEY，请在 .env 中填写后再调用向量模型")

    return OpenAIEmbeddings(
        model=settings.EMBEDDING_MODEL,    # 模型名：text-embedding-v1
        api_key=settings.ALIYUN_API_KEY,   # 百炼 API Key，从 .env 读取
        base_url=settings.ALIYUN_BASE_URL, # 百炼的 OpenAI 兼容接口地址
        # 关闭按 OpenAI tokenizer 做的长度校验，百炼模型不适用这套规则
        check_embedding_ctx_length=False,
        # 每次请求最多提交 10 条文本，百炼 embedding 单次上限是 25 条
        chunk_size=10,
    )
