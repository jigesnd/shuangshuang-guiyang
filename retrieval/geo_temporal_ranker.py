"""
时空感知混合重排序器 ⭐ 核心技术亮点

在传统 BGE-Reranker 语义相关度基础上，
叠加「GPS 空间距离」和「实时时间/热度」两个维度，
实现三维联合排序：

    final_score = α × semantic_sim + β × spatial_score + γ × temporal_score

- α: 语义相似度权重 (默认 0.5)
- β: 空间距离权重  (默认 0.2)
- γ: 时间/热度权重  (默认 0.3)

设计理念：
- 纯文本 RAG 只看"内容相关"，不考虑"现在去合不合适"
- 一个离用户 30km 的完美景点，不如 2km 内一个不错的景点
- 一个人满为患的热门景点，不如人少冷门的替代选择
"""
import math
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field
from datetime import datetime

from loguru import logger
from haversine import haversine, Unit

from config.settings import settings


@dataclass
class RankedDocument:
    """排序后的文档"""
    doc_id: str
    content: str
    metadata: Dict[str, Any]

    # 三个维度的独立得分（用于可解释性）
    semantic_score: float       # 语义相似度 [0, 1]
    spatial_score: float        # 空间得分 [0, 1]
    temporal_score: float       # 时间/热度得分 [0, 1]

    final_score: float          # 融合得分
    distance_km: Optional[float] = None
    explanation: str = ""       # 可解释性说明


class GeoTemporalRanker:
    """
    时空感知重排序器

    职责：
    1. 接收向量检索的 TopK 结果
    2. 对每条结果计算空间得分（基于用户 GPS）
    3. 对每条结果计算时间/热度得分（基于实时数据）
    4. 调用 BGE-Reranker 计算精细语义得分
    5. 融合三维得分，输出重排序结果
    """

    def __init__(
        self,
        reranker_model_name: str = "BAAI/bge-reranker-v2-m3",
        device: str = "cpu",
        alpha: float = 0.5,
        beta: float = 0.2,
        gamma: float = 0.3,
    ):
        """
        Args:
            reranker_model_name: BGE-Reranker 模型名
            device: 运行设备
            alpha: 语义权重
            beta: 空间距离权重
            gamma: 实时热度权重
        """
        self.alpha = alpha
        self.beta = beta
        self.gamma = gamma

        # 延迟加载 Reranker（避免初始化时加载大模型）
        self._reranker = None
        self._reranker_model_name = reranker_model_name
        self._device = device

    @property
    def reranker(self):
        """延迟加载 BGE-Reranker，失败时降级为 None"""
        if self._reranker is None:
            try:
                from FlagEmbedding import FlagReranker
                logger.info(f"📦 加载 Reranker 模型: {self._reranker_model_name}")
                self._reranker = FlagReranker(
                    self._reranker_model_name,
                    use_fp16=(self._device == "cuda"),
                    device=self._device,
                )
            except Exception as e:
                logger.warning(f"⚠️ Reranker 加载失败，将使用原生相似度: {e}")
                self._reranker = False  # Sentinel: 表示不可用
        return self._reranker if self._reranker is not False else None

    # ==================== 核心排序算法 ====================

    async def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        user_lat: float,
        user_lng: float,
        current_time: Optional[datetime] = None,
        crowd_data: Optional[Dict[str, Any]] = None,
        top_k: int = 5,
    ) -> List[RankedDocument]:
        """
        时空混合重排序

        Args:
            query: 用户查询
            documents: 向量检索返回的文档列表
                每条格式: {"id": str, "content": str, "metadata": {...}, "distance": float}
            user_lat: 用户纬度
            user_lng: 用户经度
            current_time: 当前时间
            crowd_data: 实时人流数据 {poi_id: {"level": "high"|"medium"|"low", "score": float}}
            top_k: 返回 TopK

        Returns:
            重排序后的文档列表
        """
        if current_time is None:
            current_time = datetime.now()

        if not documents:
            return []

        # 1. 计算语义相似度（BGE-Reranker 精细打分）
        semantic_scores = self._compute_semantic_scores(query, documents)

        # 2. 计算空间得分
        spatial_scores = self._compute_spatial_scores(documents, user_lat, user_lng)

        # 3. 计算时间/热度得分
        temporal_scores = self._compute_temporal_scores(
            documents, current_time, crowd_data
        )

        # 4. 三维融合
        ranked = []
        for i, doc in enumerate(documents):
            meta = doc.get("metadata", {})
            doc_lat = meta.get("lat")
            doc_lng = meta.get("lng")

            # 计算距离
            distance = None
            if doc_lat and doc_lng:
                distance = haversine(
                    (user_lat, user_lng),
                    (float(doc_lat), float(doc_lng)),
                    unit=Unit.KILOMETERS,
                )

            final_score = (
                self.alpha * semantic_scores[i]
                + self.beta * spatial_scores[i]
                + self.gamma * temporal_scores[i]
            )

            # 生成可解释性说明
            explanation = self._generate_explanation(
                semantic_scores[i], spatial_scores[i], temporal_scores[i],
                distance, meta.get("name", ""), crowd_data
            )

            ranked.append(RankedDocument(
                doc_id=doc.get("id", f"doc_{i}"),
                content=doc.get("content", ""),
                metadata=meta,
                semantic_score=round(semantic_scores[i], 4),
                spatial_score=round(spatial_scores[i], 4),
                temporal_score=round(temporal_scores[i], 4),
                final_score=round(final_score, 4),
                distance_km=round(distance, 2) if distance else None,
                explanation=explanation,
            ))

        # 按融合得分降序
        ranked.sort(key=lambda x: x.final_score, reverse=True)
        return ranked[:top_k]

    # ==================== 三维得分计算 ====================

    def _compute_semantic_scores(
        self, query: str, documents: List[Dict[str, Any]]
    ) -> List[float]:
        """
        语义打分：优先 BGE-Reranker，不可用时回退 ChromaDB 距离
        """
        # 尝试 BGE-Reranker 精细打分
        reranker_model = self.reranker
        if reranker_model is not None:
            pairs = [[query, doc.get("content", "")] for doc in documents]
            scores = reranker_model.compute_score(pairs, normalize=True)
            if isinstance(scores, float):
                scores = [scores]
            return [max(0.0, min(1.0, s)) for s in scores]

        # Fallback: 将 ChromaDB distance 转为相似度 (cosine distance → similarity)
        scores = []
        for doc in documents:
            dist = doc.get("distance", 0.5)
            # ChromaDB cosine distance: 0=identical, 2=opposite → sim = 1 - dist/2
            sim = max(0.0, 1.0 - dist / 2.0)
            scores.append(sim)
        return scores

    def _compute_spatial_scores(
        self,
        documents: List[Dict[str, Any]],
        user_lat: float,
        user_lng: float,
    ) -> List[float]:
        """
        空间距离得分

        公式: spatial_score = 1 / (1 + distance_km / max_radius_km)
        - 距离越近，得分越接近 1.0
        - 超过 max_radius_km 的地点得分趋近于 0
        """
        max_radius = settings.max_search_radius_km
        scores = []

        for doc in documents:
            meta = doc.get("metadata", {})
            lat = meta.get("lat")
            lng = meta.get("lng")

            if lat is None or lng is None:
                scores.append(0.5)  # 无坐标默认中等分
                continue

            distance = haversine(
                (user_lat, user_lng),
                (float(lat), float(lng)),
                unit=Unit.KILOMETERS,
            )

            # 距离衰减函数
            score = 1.0 / (1.0 + distance / (max_radius / 3))
            # 超过 max_radius 直接给 0
            if distance > max_radius:
                score = 0.0

            scores.append(round(min(1.0, score), 4))

        return scores

    def _compute_temporal_scores(
        self,
        documents: List[Dict[str, Any]],
        current_time: datetime,
        crowd_data: Optional[Dict[str, Any]],
    ) -> List[float]:
        """
        时间/热度得分

        考虑因素：
        1. 实时人流（从 crowd_data 获取）
        2. 时段适宜性（如：户外景点夜间不适合）
        3. 社交媒体热度（热门活动加分）
        """
        scores = []

        for doc in documents:
            meta = doc.get("metadata", {})
            poi_id = meta.get("poi_id", "")
            category = meta.get("category", "")

            # --- 因素1: 人流反向得分（人越少分越高） ---
            crowd_score = 0.5  # 默认中性
            if crowd_data and poi_id in crowd_data:
                crowd_level = crowd_data[poi_id].get("level", "medium")
                crowd_map = {"low": 1.0, "medium": 0.6, "high": 0.2}
                crowd_score = crowd_map.get(crowd_level, 0.5)

            # --- 因素2: 时段适宜性 ---
            hour = current_time.hour
            time_score = self._time_suitability(hour, category)

            # --- 因素3: 社交媒体热度（活动类加分） ---
            social_score = 0.5
            tags = meta.get("tags", "")
            if "活动" in str(tags) or "event" in str(tags).lower():
                social_score = 0.9
            elif "音乐会" in str(tags) or "音乐节" in str(tags):
                social_score = 1.0

            # 综合（人流占主导）
            score = 0.5 * crowd_score + 0.3 * time_score + 0.2 * social_score
            scores.append(round(min(1.0, score), 4))

        return scores

    @staticmethod
    def _time_suitability(hour: int, category: str) -> float:
        """
        评估当前时段是否适合访问该类地点

        Returns:
            1.0 = 非常适合, 0.0 = 不适合
        """
        category_lower = str(category).lower()

        # 户外景点：适合白天
        if any(kw in category_lower for kw in ["景点", "公园", "自然", "山", "湖"]):
            if 6 <= hour < 11:
                return 1.0    # 早晨最佳
            elif 11 <= hour < 14:
                return 0.8    # 中午偏热
            elif 14 <= hour < 17:
                return 0.9    # 下午不错
            elif 17 <= hour < 20:
                return 0.6    # 傍晚可去
            else:
                return 0.1    # 夜间不适合

        # 美食/餐饮：饭点最佳
        if any(kw in category_lower for kw in ["美食", "餐厅", "小吃"]):
            if 11 <= hour < 13 or 17 <= hour < 19:
                return 1.0
            elif 7 <= hour < 10:
                return 0.7    # 早餐
            else:
                return 0.4

        # 购物/商场：全天可去
        if any(kw in category_lower for kw in ["购物", "商场"]):
            if 10 <= hour < 21:
                return 0.9
            else:
                return 0.2

        # 活动/演出：晚上最佳
        if any(kw in category_lower for kw in ["活动", "演出", "音乐会"]):
            if 18 <= hour < 22:
                return 1.0
            elif 14 <= hour < 18:
                return 0.7
            else:
                return 0.3

        # 默认
        if 9 <= hour < 20:
            return 0.8
        else:
            return 0.3

    @staticmethod
    def _generate_explanation(
        semantic: float,
        spatial: float,
        temporal: float,
        distance: Optional[float],
        name: str,
        crowd_data: Optional[Dict[str, Any]],
    ) -> str:
        """生成可解释的排序理由"""
        parts = []

        if semantic > 0.8:
            parts.append("与您的需求高度相关")
        elif semantic > 0.5:
            parts.append("与您的需求较为相关")

        if distance is not None:
            if distance < 3:
                parts.append(f"距离仅{distance:.1f}km")
            elif distance < 10:
                parts.append(f"距离{distance:.1f}km")

        if temporal > 0.8:
            parts.append("当前时段非常适宜前往")
        elif temporal < 0.3:
            parts.append("当前时段不太适宜")

        crowd_info = (crowd_data or {}).get(name, {})
        if crowd_info:
            level = crowd_info.get("level", "")
            if level == "low":
                parts.append("目前人少")
            elif level == "high":
                parts.append("目前人多，建议错峰")

        return "；".join(parts) if parts else f"推荐{name}"
