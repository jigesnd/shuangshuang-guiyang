"""
爽爽贵阳 · FastAPI 服务入口
"""
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from config.settings import settings
from api.routes import chat, trends, itinerary


# ==================== 全局服务实例 ====================

llm_service = None
retriever = None
mcp_bridge = None
social_crawler = None
knowledge_embedder = None

_start_time = time.time()


# ==================== 生命周期 ====================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用启动/关闭时的资源管理"""
    global llm_service, retriever, mcp_bridge, social_crawler, knowledge_embedder

    logger.info("🚀 爽爽贵阳 启动中...")

    # 初始化 LLM
    from generation.llm_service import LLMService
    llm_service = LLMService()
    logger.info(f"  ✅ LLM: {settings.llm_model}")

    # 初始化 Embedding + 向量库
    from data_pipeline.knowledge_embedder import KnowledgeEmbedder
    knowledge_embedder = KnowledgeEmbedder(
        model_name=settings.embedding_model,
        device=settings.embedding_device,
    )
    logger.info(f"  ✅ Embedding: {settings.embedding_model}")

    # 初始化检索器
    from retrieval.hybrid_retriever import HybridRetriever
    from retrieval.vector_store import create_vector_store
    retriever = HybridRetriever(
        embedder=knowledge_embedder,
        vector_store=create_vector_store(),
    )
    logger.info(f"  ✅ 向量库: {settings.vector_db_type}")

    # 初始化 MCP Bridge
    from mcp_bridge.real_time_bridge import MCPRealTimeBridge
    from data_pipeline.amap_client import AMapClient
    from data_pipeline.social_crawler import SocialCrawler

    amap_client = AMapClient(settings.amap_api_key)
    social_crawler = SocialCrawler(
        weibo_cookie=settings.weibo_cookie,
        douyin_cookie=settings.douyin_cookie,
    )
    mcp_bridge = MCPRealTimeBridge(
        amap_client=amap_client,
        social_crawler=social_crawler,
    )
    mcp_bridge.register_tools()
    logger.info(f"  ✅ MCP Bridge: {len(mcp_bridge._tool_handlers)} 工具已注册")

    # 注入到路由
    chat.init_services(llm_service, retriever, mcp_bridge)
    trends.init_services(mcp_bridge, social_crawler)
    itinerary.init_services(llm_service, retriever, mcp_bridge)

    logger.info("✅ 爽爽贵阳 启动完成！")
    logger.info(f"   API 文档: http://{settings.api_host}:{settings.api_port}/docs")

    yield

    # 关闭资源
    logger.info("👋 爽爽贵阳 正在关闭...")
    if amap_client:
        await amap_client.close()
    if social_crawler:
        await social_crawler.close()


# ==================== App 实例 ====================

app = FastAPI(
    title="爽爽贵阳 · 实时文旅助手",
    description="基于 RAGFlow 的多源数据感知与时空检索增强生成系统",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境需限制
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载路由
app.include_router(chat.router)
app.include_router(trends.router)
app.include_router(itinerary.router)


# ==================== 基础接口 ====================

@app.get("/")
async def root():
    return {
        "name": "爽爽贵阳 · 实时文旅舆情与行程规划助手",
        "version": "0.1.0",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health")
async def health():
    """健康检查"""
    kb_count = 0
    if knowledge_embedder:
        try:
            kb_count = knowledge_embedder.get_collection_stats().get("count", 0)
        except Exception:
            pass

    return {
        "status": "ok",
        "version": "0.1.0",
        "uptime_seconds": round(time.time() - _start_time, 1),
        "knowledge_base_count": kb_count,
        "llm_model": settings.llm_model,
        "vector_db": settings.vector_db_type,
    }


# ==================== 启动入口 ====================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )
