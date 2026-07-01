"""
高德地图 API 客户端
封装 POI 搜索、天气查询、交通态势、区域热力图
"""
import asyncio
import hashlib
import time
from typing import Dict, List, Optional, Any
from urllib.parse import urlencode

import httpx
from loguru import logger

from config.settings import settings
from data_pipeline.models import POIDocument


class AMapClient:
    """高德地图 Web API 封装"""

    BASE_URL = "https://restapi.amap.com/v3"

    def __init__(self, api_key: str):
        self.api_key = api_key
        self._client: Optional[httpx.AsyncClient] = None

    @staticmethod
    def _normalize_tags(tag_value: Any, type_value: str = "") -> List[str]:
        """规范化高德 API 返回的 tag 字段（可能是 str / list / None）"""
        tags = []
        if isinstance(tag_value, list):
            tags = tag_value
        elif isinstance(tag_value, str) and tag_value:
            tags = [tag_value]
        # prepend type if it's a non-empty string
        if type_value and type_value not in tags:
            tags.insert(0, type_value)
        return tags

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(15.0))
        return self._client

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _request(self, endpoint: str, params: Dict[str, Any]) -> Dict:
        """通用请求方法"""
        params["key"] = self.api_key
        url = f"{self.BASE_URL}/{endpoint}?{urlencode(params)}"

        client = await self._get_client()
        resp = await client.get(url)
        resp.raise_for_status()
        data = resp.json()

        if data.get("status") != "1":
            logger.error(f"高德 API 错误: {data.get('info')}")
            raise Exception(f"AMap API Error: {data.get('info')}")

        return data

    # ========== POI 搜索 ==========

    async def search_poi_by_category(
        self,
        category: str,
        city: str = "贵阳",
        lat_min: float = 26.18,
        lat_max: float = 26.88,
        lng_min: float = 106.46,
        lng_max: float = 107.06,
        limit: int = 100,
    ) -> List[POIDocument]:
        """
        按类别搜索 POI（使用多边形搜索）
        文档: https://lbs.amap.com/api/webservice/guide/api/newpoisearch
        """
        # 构建多边形边界
        polygon = f"{lng_min},{lat_min}|{lng_max},{lat_max}"

        results = []
        page = 1

        while len(results) < limit:
            params = {
                "keywords": category,
                "city": city,
                "polygon": polygon,
                "offset": min(25, limit - len(results)),
                "page": page,
                "extensions": "all",
            }

            data = await self._request("place/polygon", params)
            pois = data.get("pois", [])

            if not pois:
                break

            for p in pois:
                results.append(POIDocument(
                    poi_id=f"amap_{p.get('id')}",
                    name=p.get("name", ""),
                    category=category,
                    description=p.get("business_area", "") or p.get("address", ""),
                    lat=float(p.get("location", "0,0").split(",")[1]),
                    lng=float(p.get("location", "0,0").split(",")[0]),
                    address=p.get("address", ""),
                    tags=self._normalize_tags(p.get("tag"), p.get("type", "")),
                    source="amap",
                ))

            page += 1
            await asyncio.sleep(0.15)  # 翻页间隔，避免 QPS 超限

            # 高德最多返回 900 条
            if page > 36:
                break

        return results

    async def search_poi_nearby(
        self,
        lat: float,
        lng: float,
        keywords: str = "",
        radius: int = 5000,
        limit: int = 50,
    ) -> List[POIDocument]:
        """周边搜索"""
        params = {
            "location": f"{lng},{lat}",
            "keywords": keywords,
            "radius": radius,
            "offset": limit,
            "page": 1,
            "extensions": "all",
        }

        data = await self._request("place/around", params)
        pois = data.get("pois", [])

        return [
            POIDocument(
                poi_id=f"amap_{p.get('id')}",
                name=p.get("name", ""),
                category=p.get("type", ""),
                description=p.get("address", ""),
                lat=float(p.get("location", "0,0").split(",")[1]),
                lng=float(p.get("location", "0,0").split(",")[0]),
                address=p.get("address", ""),
                tags=self._normalize_tags(p.get("tag")),
                source="amap",
            )
            for p in pois
        ]

    # ========== 天气查询 ==========

    async def get_weather(self, city: str = "贵阳") -> Dict[str, Any]:
        """获取天气预报"""
        params = {
            "city": city,
            "extensions": "all",  # 返回多日预报
        }
        data = await self._request("weather/weatherInfo", params)
        forecasts = data.get("forecasts", [{}])[0]

        return {
            "city": forecasts.get("city", city),
            "current": forecasts.get("casts", [{}])[0] if forecasts.get("casts") else {},
            "forecasts": forecasts.get("casts", []),
        }

    def get_live_weather(self, city: str = "贵阳") -> Dict[str, Any]:
        """获取实时天气（同步版本，用于非异步场景）"""
        import requests
        params = {"city": city, "key": self.api_key}
        resp = requests.get(f"{self.BASE_URL}/weather/weatherInfo", params=params)
        return resp.json()

    # ========== 交通态势 ==========

    async def get_traffic_nearby(
        self, lat: float, lng: float, radius: int = 3000
    ) -> List[Dict[str, Any]]:
        """获取周边交通态势（矩形区域）"""
        # 将 radius 转为约 0.03 度（~3km）
        delta = radius / 100000.0
        params = {
            "rectangle": f"{lng - delta},{lat - delta};{lng + delta},{lat + delta}",
            "level": 3,  # 道路等级: 1-5
        }
        data = await self._request("traffic/status/rectangle", params)

        # 筛选拥堵路段
        congested = []
        for road in data.get("roads", []):
            if road.get("status") >= 3:  # 3=拥堵, 4=严重拥堵
                congested.append({
                    "name": road.get("name"),
                    "status": road.get("status"),
                    "speed": road.get("speed"),
                    "direction": road.get("direction"),
                })

        return congested

    # ========== 区域热力图（替代真实人流） ==========

    async def get_region_heatmap(
        self, lat: float, lng: float, radius: int = 5000
    ) -> Dict[str, Any]:
        """
        获取区域热力图 — 作为人流估算的代理指标
        使用高德 POI 密度 + 交通态势综合估算
        """
        # 搜索周边 POI 密度
        pois = await self.search_poi_nearby(lat, lng, radius=radius, limit=200)
        traffic = await self.get_traffic_nearby(lat, lng, radius=radius)

        # 简易热度估算
        poi_density = len(pois) / (radius / 1000) ** 2  # POI 密度/km²
        congestion_ratio = len(traffic) / max(len(traffic) + 3, 1)

        # 综合评分 0-1
        heat_score = min(1.0, 0.5 * (poi_density / 50) + 0.5 * congestion_ratio)

        level = "low"
        if heat_score > 0.7:
            level = "high"
        elif heat_score > 0.4:
            level = "medium"

        return {
            "heat_score": round(heat_score, 3),
            "level": level,
            "poi_density": round(poi_density, 1),
            "congestion_segments": len(traffic),
            "recommendation": self._heat_to_recommendation(level),
        }

    @staticmethod
    def _heat_to_recommendation(level: str) -> str:
        if level == "high":
            return "该区域人流较大，建议错峰前往或选择替代地点"
        elif level == "medium":
            return "该区域人流适中，可以前往"
        return "该区域人流较少，推荐前往"
