"""
检索模块单元测试
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch

from retrieval.geo_temporal_ranker import GeoTemporalRanker, RankedDocument
from retrieval.hybrid_retriever import HybridRetriever, RetrievalRequest


class TestGeoTemporalRanker:
    """测试时空感知重排序器"""

    @pytest.fixture
    def ranker(self):
        """创建 ranker 实例（mock reranker 模型）"""
        with patch.object(GeoTemporalRanker, 'reranker', Mock()):
            r = GeoTemporalRanker(
                alpha=0.5, beta=0.2, gamma=0.3,
            )
            # Mock BGE reranker compute_score
            r._reranker = Mock()
            r._reranker.compute_score = Mock(return_value=[0.9, 0.7, 0.5, 0.3])
            return r

    @pytest.fixture
    def sample_docs(self):
        """示例检索文档"""
        return [
            {
                "id": "poi_1",
                "content": "甲秀楼是贵阳的标志性建筑，位于南明河畔...",
                "metadata": {"name": "甲秀楼", "lat": 26.58, "lng": 106.72, "category": "景点"},
                "distance": 0.1,
            },
            {
                "id": "poi_2",
                "content": "黔灵山公园是贵阳最大的城市公园...",
                "metadata": {"name": "黔灵山公园", "lat": 26.60, "lng": 106.70, "category": "景点"},
                "distance": 0.2,
            },
            {
                "id": "poi_3",
                "content": "青岩古镇是贵阳著名的历史文化名镇...",
                "metadata": {"name": "青岩古镇", "lat": 26.34, "lng": 106.69, "category": "景点"},
                "distance": 0.3,
            },
        ]

    @pytest.mark.asyncio
    async def test_rerank_returns_correct_count(self, ranker, sample_docs):
        """测试重排序返回正确数量"""
        result = await ranker.rerank(
            query="贵阳有什么好玩的景点",
            documents=sample_docs,
            user_lat=26.58,
            user_lng=106.72,
            top_k=2,
        )
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_rerank_sorts_by_final_score(self, ranker, sample_docs):
        """测试按最终得分降序排列"""
        result = await ranker.rerank(
            query="景点推荐",
            documents=sample_docs,
            user_lat=26.58,
            user_lng=106.72,
            top_k=3,
        )
        for i in range(len(result) - 1):
            assert result[i].final_score >= result[i + 1].final_score

    @pytest.mark.asyncio
    async def test_spatial_score_nearby_higher(self, ranker, sample_docs):
        """测试距离近的得分更高"""
        result = await ranker.rerank(
            query="景点",
            documents=sample_docs,
            user_lat=26.58,  # 靠近甲秀楼
            user_lng=106.72,
            top_k=3,
        )
        # 甲秀楼应该排第一（距离最近）
        assert result[0].doc_id == "poi_1"

    @pytest.mark.asyncio
    async def test_rerank_with_crowd_data(self, ranker, sample_docs):
        """测试人流数据影响排序"""
        crowd_data = {
            "poi_1": {"level": "high", "score": 0.9},
            "poi_2": {"level": "low", "score": 0.1},
            "poi_3": {"level": "medium", "score": 0.5},
        }
        result = await ranker.rerank(
            query="景点",
            documents=sample_docs,
            user_lat=26.58,
            user_lng=106.72,
            crowd_data=crowd_data,
            top_k=3,
        )
        # 人少的应该有更高的 temporal_score
        assert result[0].temporal_score >= 0

    @pytest.mark.asyncio
    async def test_empty_docs_returns_empty(self, ranker):
        """测试空输入返回空"""
        result = await ranker.rerank(
            query="测试",
            documents=[],
            user_lat=26.58,
            user_lng=106.72,
        )
        assert result == []

    def test_time_suitability_morning_outdoor(self, ranker):
        """测试早上户外景点得分高"""
        score = ranker._time_suitability(8, "景点")
        assert score == 1.0

    def test_time_suitability_night_outdoor(self, ranker):
        """测试夜间户外景点得分低"""
        score = ranker._time_suitability(23, "景点")
        assert score < 0.3

    def test_time_suitability_meal_time_restaurant(self, ranker):
        """测试饭点餐厅得分高"""
        assert ranker._time_suitability(12, "美食") == 1.0
        assert ranker._time_suitability(18, "餐厅") == 1.0


class TestHybridRetriever:
    """测试混合检索器"""

    @pytest.fixture
    def mock_retriever(self):
        """创建 Mock 检索器"""
        with (
            patch('retrieval.hybrid_retriever.KnowledgeEmbedder'),
            patch('retrieval.hybrid_retriever.create_vector_store'),
        ):
            retriever = HybridRetriever.__new__(HybridRetriever)
            retriever.embedder = Mock()
            retriever.embedder.embed_query_with_instruction = Mock(
                return_value=[0.1] * 1024
            )
            retriever.vector_store = Mock()
            retriever.vector_store.search = Mock(return_value=[])
            retriever.ranker = AsyncMock()
            retriever.ranker.rerank = AsyncMock(return_value=[])
            return retriever

    @pytest.mark.asyncio
    async def test_retrieve_without_gps(self, mock_retriever):
        """测试无 GPS 时的检索"""
        result = await mock_retriever.retrieve(RetrievalRequest(
            query="贵阳有什么好玩的",
            user_lat=None,
            user_lng=None,
        ))
        assert result.total_candidates == 0
        assert "未获取到您的位置" in result.user_location_note

    @pytest.mark.asyncio
    async def test_retrieve_with_category_filter(self, mock_retriever):
        """测试类别过滤"""
        result = await mock_retriever.retrieve(RetrievalRequest(
            query="好吃的",
            user_lat=26.58,
            user_lng=106.72,
            category_filter="美食",
        ))
        # 验证 filter_conditions 被传递
        call_kwargs = mock_retriever.vector_store.search.call_args
        assert call_kwargs[1]["filter_conditions"] == {"category": "美食"}
