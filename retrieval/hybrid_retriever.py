"""
混合检索器 — 向量 + 关键词 + 时空的三合一检索

检索流程：
1. 用户 Query → Embedding → 向量检索 TopK₁ (如 50)
2. 同时进行关键词检索（BM25 等）
3. 结果融合去重 → 传给 GeoTemporalRanker 进行重排序
4. 返回最终 TopK₂ (如 5)
"""
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from datetime import datetime

from loguru import logger

from retrieval.vector_store import BaseVectorStore, create_vector_store
from retrieval.geo_temporal_ranker import GeoTemporalRanker, RankedDocument
from data_pipeline.knowledge_embedder import KnowledgeEmbedder
from config.settings import settings


@dataclass
class RetrievalRequest:
    """检索请求"""
    query: str
    user_lat: Optional[float] = None
    user_lng: Optional[float] = None
    top_k: int = 5
    category_filter: Optional[str] = None    # 如 "景点", "美食"
    max_distance_km: Optional[float] = None
    current_time: Optional[datetime] = None
    crowd_data: Optional[Dict[str, Any]] = None


@dataclass
class RetrievalResponse:
    """检索响应"""
    query: str
    results: List[RankedDocument]
    total_candidates: int
    retrieval_time_ms: float
    user_location_note: str = ""


class HybridRetriever:
    """
    混合检索器

    组合了向量检索 + 时空重排序，对外提供统一检索接口
    """

    def __init__(
        self,
        embedder: Optional[KnowledgeEmbedder] = None,
        vector_store: Optional[BaseVectorStore] = None,
        ranker: Optional[GeoTemporalRanker] = None,
    ):
        self.embedder = embedder or KnowledgeEmbedder(
            model_name=settings.embedding_model,
            device=settings.embedding_device,
        )
        self.vector_store = vector_store or create_vector_store()
        self.ranker = ranker or GeoTemporalRanker(
            reranker_model_name=settings.reranker_model,
            device=settings.reranker_device,
            alpha=settings.retrieval_alpha,
            beta=settings.retrieval_beta,
            gamma=settings.retrieval_gamma,
        )

    async def retrieve(self, request: RetrievalRequest) -> RetrievalResponse:
        """
        执行混合检索

        Args:
            request: 检索请求

        Returns:
            检索响应（含排序后的文档列表）
        """
        import time
        t_start = time.time()

        # Step 1: Query Embedding
        query_embedding = self.embedder.embed_query_with_instruction(request.query)

        # Step 2: 向量检索 — 获取更多候选 (top_k * 10)
        filter_cond = None
        if request.category_filter:
            filter_cond = {"category": request.category_filter}

        candidates = self.vector_store.search(
            query_embedding=query_embedding,
            top_k=request.top_k * 10,  # 宽召回
            filter_conditions=filter_cond,
        )

        # Step 2.5: 按距离预过滤（如果有 GPS）
        if request.user_lat and request.user_lng and request.max_distance_km:
            from haversine import haversine, Unit
            candidates = [
                c for c in candidates
                if self._within_distance(
                    c, request.user_lat, request.user_lng, request.max_distance_km
                )
            ]

        logger.info(
            f"🔍 向量检索召回 {len(candidates)} 条候选 "
            f"(filter={request.category_filter or '无'})"
        )

        # Step 3: 时空混合重排序
        if request.user_lat and request.user_lng:
            ranked = await self.ranker.rerank(
                query=request.query,
                documents=candidates,
                user_lat=request.user_lat,
                user_lng=request.user_lng,
                current_time=request.current_time,
                crowd_data=request.crowd_data,
                top_k=request.top_k,
            )
            location_note = f"📍 已基于您的位置 ({request.user_lat:.3f}, {request.user_lng:.3f}) 优化排序"
        else:
            # 无 GPS 时仅语义排序
            ranked = await self.ranker.rerank(
                query=request.query,
                documents=candidates,
                user_lat=26.65,  # 默认贵阳中心
                user_lng=106.63,
                current_time=request.current_time,
                crowd_data=request.crowd_data,
                top_k=request.top_k,
            )
            location_note = "⚠️ 未获取到您的位置，默认使用贵阳市中心，建议授权定位以获得更精准推荐"

        t_end = time.time()

        return RetrievalResponse(
            query=request.query,
            results=ranked,
            total_candidates=len(candidates),
            retrieval_time_ms=round((t_end - t_start) * 1000, 1),
            user_location_note=location_note,
        )

    @staticmethod
    def _within_distance(
        doc: Dict[str, Any],
        user_lat: float,
        user_lng: float,
        max_km: float,
    ) -> bool:
        """判断文档是否在指定距离内"""
        from haversine import haversine, Unit
        meta = doc.get("metadata", {})
        lat = meta.get("lat")
        lng = meta.get("lng")
        if lat is None or lng is None:
            return True  # 无坐标的不过滤
        dist = haversine((user_lat, user_lng), (float(lat), float(lng)), unit=Unit.KILOMETERS)
        return dist <= max_km
