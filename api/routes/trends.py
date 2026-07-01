"""
舆情接口 — 实时热搜、社交舆情查询
"""
from typing import Optional

from fastapi import APIRouter, Query
from loguru import logger

from api.schemas import TrendsRequest, TrendsResponse, TrendItemResponse
from mcp_bridge.real_time_bridge import MCPRealTimeBridge
from data_pipeline.social_crawler import SocialCrawler

router = APIRouter(prefix="/api/v1", tags=["trends"])

mcp_bridge: Optional[MCPRealTimeBridge] = None
social_crawler: Optional[SocialCrawler] = None


def init_services(_mcp: MCPRealTimeBridge, _crawler: SocialCrawler):
    global mcp_bridge, social_crawler
    mcp_bridge = _mcp
    social_crawler = _crawler


@router.get("/trends", response_model=TrendsResponse)
async def get_trends(
    keywords: Optional[str] = Query(None, description="关键词，逗号分隔"),
    limit: int = Query(20, ge=1, le=100),
    source: Optional[str] = Query(None, description="数据源: weibo | douyin"),
):
    """获取实时舆情"""
    from datetime import datetime

    kw_list = [k.strip() for k in keywords.split(",")] if keywords else None

    if social_crawler:
        trends = await social_crawler.fetch_trending(
            keywords=kw_list or ["贵阳", "避暑", "音乐会", "堵车", "旅游"]
        )

        if source:
            trends = [t for t in trends if t.source == source]

        trends = trends[:limit]

        return TrendsResponse(
            total=len(trends),
            trends=[
                TrendItemResponse(
                    title=t.title,
                    source=t.source,
                    heat_score=t.heat_score,
                    keywords=t.keywords,
                    url=t.url,
                    fetched_at=t.fetched_at,
                )
                for t in trends
            ],
            updated_at=datetime.now().isoformat(),
        )

    return TrendsResponse(total=0, trends=[], updated_at=datetime.now().isoformat())


@router.get("/trends/heatmap")
async def get_trend_heatmap():
    """
    获取贵阳各区域舆情热力图数据
    用于前端可视化
    """
    # TODO: 基于 POI 提及量 + 交通数据生成热力图数据
    return {
        "type": "heatmap",
        "data": [
            {"name": "甲秀楼", "lat": 26.58, "lng": 106.72, "heat": 0.8, "level": "high"},
            {"name": "青岩古镇", "lat": 26.34, "lng": 106.69, "heat": 0.9, "level": "high"},
            {"name": "黔灵山公园", "lat": 26.60, "lng": 106.70, "heat": 0.6, "level": "medium"},
            {"name": "花溪公园", "lat": 26.43, "lng": 106.66, "heat": 0.3, "level": "low"},
            {"name": "天河潭", "lat": 26.45, "lng": 106.57, "heat": 0.4, "level": "medium"},
        ],
    }
