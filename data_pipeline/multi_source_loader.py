"""
多源数据加载器 — 统一的数据接入入口
协调静态知识库与实时流数据的加载与更新
"""
import asyncio
from typing import Dict, List, Optional, Any
from datetime import datetime

from loguru import logger

from data_pipeline.models import POIDocument, TrendItem, RealtimeContext
from data_pipeline.amap_client import AMapClient
from data_pipeline.social_crawler import SocialCrawler
from data_pipeline.knowledge_embedder import KnowledgeEmbedder
from config.settings import settings


class MultiSourceLoader:
    """
    多源数据加载器
    统一管理静态 POI 知识库 + 实时舆情/天气/交通数据
    """

    def __init__(self):
        self.amap = AMapClient(settings.amap_api_key)
        self.crawler = SocialCrawler(
            weibo_cookie=settings.weibo_cookie,
            douyin_cookie=settings.douyin_cookie,
        )
        self.embedder = KnowledgeEmbedder(
            model_name=settings.embedding_model,
            device=settings.embedding_device,
        )
        self._poi_cache: List[POIDocument] = []
        self._realtime_cache: Optional[RealtimeContext] = None
        self._last_social_refresh: Optional[datetime] = None
        self._last_weather_refresh: Optional[datetime] = None
        self._last_traffic_refresh: Optional[datetime] = None

    # ==================== 静态知识库加载 ====================

    async def load_guiyang_pois(self, force_refresh: bool = False) -> List[POIDocument]:
        """
        加载贵阳 POI 数据（带缓存）

        数据来源：
        1. 高德地图 POI 搜索（景点/美食/住宿）
        2. 贵阳文旅局公开数据（如有）
        3. 小红书热门笔记（需采集）
        """
        if self._poi_cache and not force_refresh:
            return self._poi_cache

        logger.info("🔄 开始加载贵阳 POI 数据...")
        pois = []

        # 1. 高德 POI — 按类别批量搜索（间隔 0.5s 避免 QPS 限流）
        categories = ["景点", "美食", "购物", "休闲", "交通"]
        for cat in categories:
            try:
                results = await self.amap.search_poi_by_category(
                    category=cat,
                    city="贵阳",
                    lat_min=settings.guiyang_lat_min,
                    lat_max=settings.guiyang_lat_max,
                    lng_min=settings.guiyang_lng_min,
                    lng_max=settings.guiyang_lng_max,
                )
                pois.extend(results)
                logger.info(f"  ✅ {cat}: {len(results)} 条")
                await asyncio.sleep(1.5)  # 高德 QPS 限制: 避免连续请求
            except Exception as e:
                logger.warning(f"  ⚠️ {cat} POI 加载失败: {e}")
                await asyncio.sleep(1.0)  # 失败后等更久再试下一个

        # 2. TODO: 接入贵阳文旅局公开数据
        # gov_data = await self._load_guiyang_gov_data()
        # pois.extend(gov_data)

        # 3. TODO: 采集小红书热门笔记
        # xhs_data = await self.crawler.fetch_xiaohongshu_notes("贵阳避暑")
        # pois.extend(xhs_data)

        self._poi_cache = pois
        logger.info(f"📦 POI 加载完成，共 {len(pois)} 条")
        return pois

    # ==================== 实时数据加载 ====================

    async def fetch_realtime_context(
        self,
        user_lat: Optional[float] = None,
        user_lng: Optional[float] = None,
    ) -> RealtimeContext:
        """获取实时上下文（天气 + 交通 + 舆情 + 人流）"""
        now = datetime.now()

        # 并发拉取（按各自刷新间隔判断是否需要刷新）
        tasks = {}

        if self._should_refresh(self._last_weather_refresh, settings.weather_refresh_interval):
            tasks["weather"] = self._fetch_weather()

        # 交通 API 需要企业认证，个人 Key 不可用。跳过远程调用，用 POI 密度替代。
        # if self._should_refresh(self._last_traffic_refresh, settings.traffic_refresh_interval):
        #     tasks["traffic"] = self._fetch_traffic(user_lat, user_lng)

        if self._should_refresh(self._last_social_refresh, settings.social_refresh_interval):
            tasks["trends"] = self._fetch_trends()

        # 并发执行（单个失败不影响整体，用 gather + return_exceptions）
        results = {}
        if tasks:
            task_names = list(tasks.keys())
            gathered = await asyncio.gather(*tasks.values(), return_exceptions=True)
            for name, result in zip(task_names, gathered):
                if isinstance(result, Exception):
                    logger.warning(f"  ⚠️ {name} 获取失败: {result}")
                else:
                    results[name] = result

        context = RealtimeContext(
            weather=results.get("weather", self._realtime_cache.weather if self._realtime_cache else {}),
            traffic_hotspots=results.get("traffic", self._realtime_cache.traffic_hotspots if self._realtime_cache else []),
            trending_topics=results.get("trends", self._realtime_cache.trending_topics if self._realtime_cache else []),
            crowd_status=await self._estimate_crowd(user_lat, user_lng) if user_lat else {},
            timestamp=now.isoformat(),
        )

        self._realtime_cache = context
        return context

    async def _fetch_weather(self) -> Dict[str, Any]:
        """获取贵阳天气"""
        self._last_weather_refresh = datetime.now()
        return await self.amap.get_weather("贵阳")

    async def _fetch_traffic(
        self, user_lat: Optional[float], user_lng: Optional[float]
    ) -> List[Dict[str, Any]]:
        """获取交通热点"""
        self._last_traffic_refresh = datetime.now()
        if user_lat and user_lng:
            return await self.amap.get_traffic_nearby(user_lat, user_lng)
        return await self.amap.get_traffic_nearby(26.65, 106.63)  # 默认：贵阳中心

    async def _fetch_trends(self) -> List[TrendItem]:
        """获取社交媒体舆情"""
        self._last_social_refresh = datetime.now()
        return await self.crawler.fetch_trending(
            keywords=["贵阳", "避暑", "堵车", "音乐会", "路边", "青岩古镇"]
        )

    async def _estimate_crowd(
        self, user_lat: float, user_lng: float
    ) -> Dict[str, Any]:
        """估算各景点人流（基于高德区域热力图 + 社交媒体提及量）"""
        try:
            heatmap = await self.amap.get_region_heatmap(user_lat, user_lng)
            return heatmap
        except Exception:
            return {}

    def _should_refresh(self, last_time: Optional[datetime], interval: int) -> bool:
        if last_time is None:
            return True
        return (datetime.now() - last_time).total_seconds() >= interval

    # ==================== 向量化 ====================

    async def build_knowledge_base(self, pois: List[POIDocument]) -> str:
        """
        将 POI 文档批量向量化并存入向量库
        返回向量库路径/集合名
        """
        texts = [self._poi_to_text(p) for p in pois]
        metadatas = [{"poi_id": p.poi_id, "lat": p.lat, "lng": p.lng,
                       "category": p.category, "tags": ",".join(p.tags)}
                      for p in pois]
        ids = [p.poi_id for p in pois]

        collection_name = await self.embedder.embed_and_store(
            texts=texts,
            metadatas=metadatas,
            ids=ids,
            collection_name="guiyang_poi",
        )
        logger.info(f"✅ 知识库已构建：{len(texts)} 条向量 → {collection_name}")
        return collection_name

    @staticmethod
    def _poi_to_text(poi: POIDocument) -> str:
        """将 POI 转为可 Embedding 的文本"""
        return (
            f"[{poi.category}] {poi.name}\n"
            f"地址: {poi.address}\n"
            f"简介: {poi.description}\n"
            f"标签: {', '.join(poi.tags)}\n"
            f"来源: {poi.source}"
        )
