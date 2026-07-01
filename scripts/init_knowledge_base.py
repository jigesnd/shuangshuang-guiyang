"""
初始化知识库脚本

将贵阳 POI 数据批量向量化并存入 ChromaDB
运行: python scripts/init_knowledge_base.py
"""
import sys
import asyncio
from pathlib import Path

# 将项目根目录加入 path
sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from data_pipeline.multi_source_loader import MultiSourceLoader
from data_pipeline.amap_client import AMapClient
from data_pipeline.knowledge_embedder import KnowledgeEmbedder
from config.settings import settings


async def main():
    logger.info("=" * 60)
    logger.info("  🏙️ 爽爽贵阳 · 知识库初始化")
    logger.info("=" * 60)

    # Step 1: 加载贵阳 POI 数据
    loader = MultiSourceLoader()
    pois = await loader.load_guiyang_pois()

    if not pois:
        logger.warning("⚠️ 未获取到 POI 数据，请检查高德 API Key 配置")
        logger.info("提示：请将 .env.example 复制为 .env 并填入高德 API Key")
        return

    logger.info(f"📦 共获取 {len(pois)} 条 POI 数据")

    # Step 2: 统计各分类数量
    from collections import Counter
    cat_counts = Counter(p.category for p in pois)
    for cat, count in cat_counts.most_common():
        logger.info(f"   {cat}: {count} 条")

    # Step 3: 向量化 + 存入 ChromaDB
    embedder = KnowledgeEmbedder(
        model_name=settings.embedding_model,
        device=settings.embedding_device,
    )

    texts = [loader._poi_to_text(p) for p in pois]
    metadatas = [
        {
            "poi_id": p.poi_id,
            "name": p.name,
            "lat": p.lat,
            "lng": p.lng,
            "category": p.category,
            "address": p.address,
            "tags": ",".join(p.tags),
            "source": p.source,
        }
        for p in pois
    ]
    ids = [p.poi_id for p in pois]

    await embedder.embed_and_store(
        texts=texts,
        metadatas=metadatas,
        ids=ids,
        collection_name="guiyang_poi",
    )

    # Step 4: 验证
    stats = embedder.get_collection_stats("guiyang_poi")
    logger.info(f"✅ 知识库初始化完成！")
    logger.info(f"   集合名: {stats['name']}")
    logger.info(f"   文档数: {stats['count']}")
    logger.info(f"   Embedding 维度: {stats['embedding_dim']}")

    # Step 5: 快速测试检索
    test_query = "贵阳有哪些适合夏天避暑的景点"
    logger.info(f"\n🔍 快速测试检索: '{test_query}'")
    results = embedder.query_similar(test_query, top_k=3)

    if results.get("documents") and results["documents"][0]:
        for i, (doc, meta, dist) in enumerate(zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        )):
            name = meta.get("name", "未知")
            logger.info(f"   {i+1}. {name} (距离: {dist:.4f})")


if __name__ == "__main__":
    asyncio.run(main())
