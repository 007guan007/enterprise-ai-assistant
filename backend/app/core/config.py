from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录：backend/app/core/config.py 向上三级
BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    # 基础配置
    APP_NAME: str = "企业级智能知识库与业务助手系统"
    DEBUG: bool = False
    PORT: int = 8000

    # PostgreSQL 异步连接串，格式：postgresql+asyncpg://用户:密码@主机:端口/库名
    DATABASE_URL: str

    # JWT 登录认证：签名密钥、签名算法、令牌有效期（分钟）
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    # AI 模型接入配置（留空不阻塞启动，调用 AI 功能前需在 .env 中配置）
    # DeepSeek：负责对话、生成回答
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL: str = "deepseek-flash"
    # 阿里云百炼：负责把文本转成向量（Embedding）与重排（Rerank）
    ALIYUN_API_KEY: str = ""
    ALIYUN_BASE_URL: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    EMBEDDING_MODEL: str = "text-embedding-v1"

    # RAG 混合检索与 Rerank 精排配置（支持开关切换，便于离线评测对比优化前后效果）
    ENABLE_HYBRID_SEARCH: bool = True
    HYBRID_RECALL_K: int = 15
    ENABLE_RERANK: bool = True
    RERANK_MODEL: str = "gte-rerank-v2"
    RERANK_API_URL: str = (
        "https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank"
    )
    RERANK_SCORE_THRESHOLD: float = 0.18

    # Milvus 向量库配置（共享实例，仅使用项目专属 Database 与 Collection）
    MILVUS_HOST: str = "localhost"
    MILVUS_PORT: int = 19530
    MILVUS_DATABASE: str = "enterprise_ai_assistant"  # 项目专属库，与其他项目隔离
    MILVUS_COLLECTION: str = "eaa_knowledge_chunks"   # 项目前缀 eaa_，避免与其他项目重名

    # Redis 缓存与限流配置（均有默认值；Docker Compose 中由环境变量覆盖为容器内地址）
    REDIS_URL: str = "redis://localhost:6379/0"
    AUTH_CACHE_TTL_SECONDS: int = 900
    AI_RATE_LIMIT_REQUESTS: int = 20
    AI_RATE_LIMIT_WINDOW_SECONDS: int = 60

    # 从项目根目录的 .env 加载配置；用绝对路径，避免依赖运行时的工作目录
    # extra="ignore" 表示忽略 .env 里没在类中声明的字段
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()