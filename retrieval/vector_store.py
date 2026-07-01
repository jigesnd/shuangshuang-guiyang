"""
向量数据库抽象层
统一 ChromaDB / Milvus 的读写接口
"""
from typing import Dict, List, Optional, Any, Union
from abc import ABC, abstractmethod

import chromadb
from chromadb.config import Settings as ChromaSettings
from loguru import logger

from config.settings import settings


class BaseVectorStore(ABC):
    """向量库抽象基类"""

    @abstractmethod
    def search(
        self,
        query_embedding: List[float],
        top_k: int = 10,
        filter_conditions: Optional[Dict] = None,
    ) -> List[Dict[str, Any]]:
        """向量检索"""
        pass

    @abstractmethod
    def add(
        self,
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict],
        ids: List[str],
    ):
        """批量写入"""
        pass

    @abstractmethod
    def delete(self, ids: List[str]):
        """删除"""
        pass


class ChromaVectorStore(BaseVectorStore):
    """ChromaDB 向量库实现"""

    def __init__(self, persist_dir: str = None, collection_name: str = "guiyang_poi"):
        import os
        persist_dir = persist_dir or os.path.abspath(settings.chroma_persist_dir)
        os.makedirs(persist_dir, exist_ok=True)

        self.client = chromadb.PersistentClient(
            path=persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.collection_name = collection_name
        self._collection = None

    @property
    def collection(self):
        if self._collection is None:
            self._collection = self.client.get_or_create_collection(
                name=self.collection_name,
                metadata={
                    "description": "爽爽贵阳 POI 向量库",
                    "hnsw:space": "cosine",
                },
            )
        return self._collection

    def search(
        self,
        query_embedding: List[float],
        top_k: int = 10,
        filter_conditions: Optional[Dict] = None,
    ) -> List[Dict[str, Any]]:
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=filter_conditions,
            include=["documents", "metadatas", "distances"],
        )

        # 格式化为统一结构
        docs = []
        if results["ids"] and results["ids"][0]:
            for i, doc_id in enumerate(results["ids"][0]):
                docs.append({
                    "id": doc_id,
                    "content": results["documents"][0][i] if results["documents"] else "",
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": results["distances"][0][i] if results["distances"] else 0.0,
                })

        return docs

    def add(
        self,
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict],
        ids: List[str],
    ):
        self.collection.add(
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
            ids=ids,
        )

    def delete(self, ids: List[str]):
        self.collection.delete(ids=ids)

    def count(self) -> int:
        return self.collection.count()

    def list_collections(self) -> List[str]:
        return [c.name for c in self.client.list_collections()]


class MilvusVectorStore(BaseVectorStore):
    """Milvus 向量库实现（生产环境推荐）"""

    def __init__(self, host: str = None, port: int = None, collection_name: str = "guiyang_poi"):
        # 延迟导入避免硬依赖
        from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType

        self.host = host or settings.milvus_host
        self.port = port or settings.milvus_port
        self.collection_name = collection_name

        connections.connect(host=self.host, port=self.port)
        self._collection = None

    @property
    def collection(self):
        if self._collection is None:
            from pymilvus import Collection
            self._collection = Collection(self.collection_name)
        return self._collection

    def search(
        self,
        query_embedding: List[float],
        top_k: int = 10,
        filter_conditions: Optional[Dict] = None,
    ) -> List[Dict[str, Any]]:
        self.collection.load()

        search_params = {"metric_type": "COSINE", "params": {"nprobe": 10}}
        expr = self._build_filter_expr(filter_conditions) if filter_conditions else None

        results = self.collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param=search_params,
            limit=top_k,
            expr=expr,
            output_fields=["document", "metadata"],
        )

        docs = []
        for hits in results:
            for hit in hits:
                docs.append({
                    "id": str(hit.id),
                    "content": hit.entity.get("document", ""),
                    "metadata": hit.entity.get("metadata", {}),
                    "distance": hit.distance,
                })

        return docs

    def add(self, embeddings, documents, metadatas, ids):
        # Milvus 批量插入
        entities = [
            {"name": "id", "values": ids},
            {"name": "embedding", "values": embeddings},
            {"name": "document", "values": documents},
            {"name": "metadata", "values": [str(m) for m in metadatas]},
        ]
        self.collection.insert(entities)
        self.collection.flush()

    def delete(self, ids: List[str]):
        expr = f"id in {ids}"
        self.collection.delete(expr)

    @staticmethod
    def _build_filter_expr(conditions: Dict) -> str:
        """将过滤条件转为 Milvus 表达式"""
        parts = []
        for k, v in conditions.items():
            if isinstance(v, str):
                parts.append(f'{k} == "{v}"')
            elif isinstance(v, (int, float)):
                parts.append(f"{k} == {v}")
        return " && ".join(parts)


def create_vector_store(backend: str = None) -> BaseVectorStore:
    """工厂方法：按配置创建向量库实例"""
    backend = backend or settings.vector_db_type

    if backend == "milvus":
        try:
            return MilvusVectorStore()
        except ImportError:
            logger.warning("⚠️ pymilvus 未安装，回退到 ChromaDB")
            return ChromaVectorStore()
    else:
        return ChromaVectorStore()
