"""
知识向量化模块
文本 → Embedding → 向量库（ChromaDB）
"""
import os
import asyncio
from typing import Dict, List, Optional, Any

# 设置 HuggingFace 镜像（必须在导入 sentence_transformers 之前）
if not os.environ.get("HF_ENDPOINT"):
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer
from loguru import logger

from config.settings import settings


class KnowledgeEmbedder:
    """
    文本 Embedding + ChromaDB 存储

    使用 BGE-large-zh-v1.5 作为默认 Embedding 模型，
    支持批量向量化与增量更新。
    """

    def __init__(self, model_name: str = "BAAI/bge-large-zh-v1.5", device: str = "cpu"):
        logger.info(f"📦 加载 Embedding 模型: {model_name}")
        self.model = SentenceTransformer(model_name, device=device)
        self.embedding_dim = self.model.get_embedding_dimension()
        logger.info(f"   Embedding 维度: {self.embedding_dim}")

        # 初始化 ChromaDB（持久化模式）
        import os
        persist_dir = os.path.abspath(settings.chroma_persist_dir)
        os.makedirs(persist_dir, exist_ok=True)

        self.chroma_client = chromadb.PersistentClient(
            path=persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )

    # ========== Embedding 生成 ==========

    def embed(self, texts: List[str], batch_size: int = 32) -> List[List[float]]:
        """
        批量文本向量化

        Args:
            texts: 待向量化的文本列表
            batch_size: 批大小

        Returns:
            向量列表 (dim=1024 for bge-large)
        """
        # BGE 模型建议对 query 加前缀以提升效果
        # 这里处理的是 passage/document
        embeddings = self.model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=True,
            normalize_embeddings=True,
        )
        return embeddings.tolist()

    def embed_query(self, query: str) -> List[float]:
        """
        查询向量化（单条）

        BGE 模型对 query 建议加 "为这个句子生成表示以用于检索相关文章：" 前缀
        """
        # 单条查询不需要批量前缀处理
        embedding = self.model.encode(
            query,
            normalize_embeddings=True,
        )
        return embedding.tolist()

    def embed_query_with_instruction(self, query: str) -> List[float]:
        """
        带 instruction 前缀的 query embedding（BGE 特有）
        详见: https://hf.co/BAAI/bge-large-zh-v1.5
        """
        instruction = "为这个句子生成表示以用于检索相关文章："
        return self.embed_query(instruction + query)

    # ========== ChromaDB 操作 ==========

    async def embed_and_store(
        self,
        texts: List[str],
        metadatas: List[Dict[str, Any]],
        ids: List[str],
        collection_name: str = "guiyang_poi",
        batch_size: int = 100,
    ) -> str:
        """
        向量化 + 存入 ChromaDB

        Args:
            texts: 文档文本列表
            metadatas: 元数据列表（需包含 lat/lng/category 等）
            ids: 文档 ID 列表
            collection_name: 集合名称
            batch_size: 批次大小

        Returns:
            collection_name
        """
        # 获取或创建 collection
        collection = self.chroma_client.get_or_create_collection(
            name=collection_name,
            metadata={"description": "贵阳文旅 POI 知识库", "hnsw:space": "cosine"},
        )

        # 分批写入
        total = len(texts)
        for i in range(0, total, batch_size):
            batch_texts = texts[i : i + batch_size]
            batch_metadatas = metadatas[i : i + batch_size]
            batch_ids = ids[i : i + batch_size]

            # 生成向量
            embeddings = self.embed(batch_texts)

            # 写入 ChromaDB
            collection.add(
                embeddings=embeddings,
                documents=batch_texts,
                metadatas=batch_metadatas,
                ids=batch_ids,
            )

            logger.info(f"   📝 {min(i + batch_size, total)}/{total} 条已写入")

        logger.info(f"✅ 向量库 {collection_name} 构建完成: {total} 条")

    def query_similar(
        self,
        query: str,
        collection_name: str = "guiyang_poi",
        top_k: int = 10,
        filter_conditions: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        语义相似度检索

        Args:
            query: 查询文本
            collection_name: 集合名称
            top_k: 返回条数
            filter_conditions: ChromaDB 过滤条件 (如 {"category": "景点"})

        Returns:
            ChromaDB 查询结果
        """
        collection = self.chroma_client.get_collection(collection_name)
        query_embedding = self.embed_query_with_instruction(query)

        where_filter = filter_conditions if filter_conditions else None

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        return results

    def get_collection_stats(self, collection_name: str = "guiyang_poi") -> Dict:
        """获取集合统计信息"""
        collection = self.chroma_client.get_collection(collection_name)
        count = collection.count()
        return {"name": collection_name, "count": count, "embedding_dim": self.embedding_dim}

    def delete_collection(self, collection_name: str):
        """删除集合"""
        try:
            self.chroma_client.delete_collection(collection_name)
            logger.info(f"🗑️ 集合 {collection_name} 已删除")
        except Exception:
            pass
