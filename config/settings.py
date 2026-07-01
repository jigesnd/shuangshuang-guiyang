"""
爽爽贵阳 · 全局配置管理
基于 Pydantic Settings 的统一配置中心
"""
import os
from pathlib import Path
from typing import Optional, Literal
from pydantic_settings import BaseSettings
from pydantic import Field


# --- 全局 HuggingFace 镜像（必须在任何模型加载前设置）---
if not os.environ.get("HF_ENDPOINT"):
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
    os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

# 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """应用配置 —— 自动从 .env 文件加载"""

    # ========== LLM 配置 ==========
    llm_provider: Literal["deepseek", "openai", "anthropic"] = "deepseek"
    llm_api_key: str = Field(..., alias="LLM_API_KEY")
    llm_base_url: str = Field("https://api.deepseek.com/v1", alias="LLM_BASE_URL")
    llm_model: str = Field("deepseek-chat", alias="LLM_MODEL")
    llm_temperature: float = Field(0.1, alias="LLM_TEMPERATURE")

    # ========== Embedding 配置 ==========
    embedding_model: str = Field("BAAI/bge-small-zh-v1.5", alias="EMBEDDING_MODEL")
    embedding_device: str = Field("cpu", alias="EMBEDDING_DEVICE")

    # ========== Reranker 配置 ==========
    reranker_model: str = Field("BAAI/bge-reranker-v2-m3", alias="RERANKER_MODEL")
    reranker_device: str = Field("cpu", alias="RERANKER_DEVICE")

    # ========== 高德地图 API ==========
    amap_api_key: str = Field(..., alias="AMAP_API_KEY")

    # ========== 向量数据库 ==========
    vector_db_type: Literal["chromadb", "milvus"] = Field("chromadb", alias="VECTOR_DB_TYPE")
    chroma_persist_dir: str = Field("./data/vector_store", alias="CHROMA_PERSIST_DIR")
    milvus_host: str = Field("localhost", alias="MILVUS_HOST")
    milvus_port: int = Field(19530, alias="MILVUS_PORT")

    # ========== Redis ==========
    redis_host: str = Field("localhost", alias="REDIS_HOST")
    redis_port: int = Field(6379, alias="REDIS_PORT")
    redis_db: int = Field(0, alias="REDIS_DB")

    # ========== RAGFlow ==========
    ragflow_api_url: Optional[str] = Field(None, alias="RAGFLOW_API_URL")
    ragflow_api_key: Optional[str] = Field(None, alias="RAGFLOW_API_KEY")

    # ========== 社交媒体 ==========
    weibo_cookie: Optional[str] = Field(None, alias="WEIBO_COOKIE")
    douyin_cookie: Optional[str] = Field(None, alias="DOUYIN_COOKIE")

    # ========== 服务配置 ==========
    api_host: str = Field("0.0.0.0", alias="API_HOST")
    api_port: int = Field(8000, alias="API_PORT")
    debug: bool = Field(True, alias="DEBUG")
    log_level: str = Field("INFO", alias="LOG_LEVEL")

    # ========== 贵阳地理围栏 ==========
    guiyang_lat_min: float = Field(26.18, alias="GUIYANG_LAT_MIN")
    guiyang_lat_max: float = Field(26.88, alias="GUIYANG_LAT_MAX")
    guiyang_lng_min: float = Field(106.46, alias="GUIYANG_LNG_MIN")
    guiyang_lng_max: float = Field(107.06, alias="GUIYANG_LNG_MAX")

    # ========== 检索参数 ==========
    retrieval_top_k: int = 10
    retrieval_alpha: float = 0.5   # 语义相似度权重
    retrieval_beta: float = 0.2    # 空间距离权重
    retrieval_gamma: float = 0.3   # 实时热度权重
    max_search_radius_km: float = 30.0

    # ========== 实时数据刷新间隔 (秒) ==========
    social_refresh_interval: int = 300    # 社交媒体 5 分钟
    weather_refresh_interval: int = 1800  # 天气 30 分钟
    traffic_refresh_interval: int = 120   # 交通 2 分钟

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"

    @property
    def redis_url(self) -> str:
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def is_guiyang_location(self, lat: float, lng: float) -> bool:
        """判断坐标是否在贵阳范围内"""
        return (
            self.guiyang_lat_min <= lat <= self.guiyang_lat_max
            and self.guiyang_lng_min <= lng <= self.guiyang_lng_max
        )


# 全局单例
settings = Settings()
