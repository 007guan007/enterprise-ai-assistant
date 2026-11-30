from functools import lru_cache

from langchain_openai import ChatOpenAI

from app.core.config import settings

@lru_cache(maxsize=8)
def get_chat_model(temperature: float = 0.7) -> ChatOpenAI:
    """获取 DeepSeek 对话模型实例。

    用 lru_cache 缓存，重复调用复用同一个客户端，避免每次新建连接。
    temperature 越低回答越稳定，越高越发散。
    """
    if not settings.DEEPSEEK_API_KEY:
        raise RuntimeError("未配置 DEEPSEEK_API_KEY，请在 .env 中填写后再调用对话模型")

    # DeepSeek 兼容 OpenAI 协议，所以直接用 langchain-openai 的 ChatOpenAI，
    # 只需要把接口地址和模型名换成 DeepSeek 的即可
    return ChatOpenAI(
        model=settings.DEEPSEEK_MODEL,        # 模型名：deepseek-flash
        api_key=settings.DEEPSEEK_API_KEY,    # 接口密钥，从 .env 读取
        base_url=settings.DEEPSEEK_BASE_URL,  # DeepSeek 的 OpenAI 兼容地址
        temperature=temperature,              # 采样温度，控制回答随机性
    )
