"""
数据模型定义
共享的 dataclass，避免循环导入
"""
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field


@dataclass
class POIDocument:
    """POI 文档结构"""
    poi_id: str
    name: str
    category: str           # 景点 | 美食 | 住宿 | 交通 | 活动
    description: str
    lat: float
    lng: float
    address: str
    tags: List[str] = field(default_factory=list)
    source: str = ""         # amap | guiyang_gov | xiaohongshu
    created_at: str = ""
    updated_at: str = ""


@dataclass
class TrendItem:
    """实时舆情条目"""
    title: str
    content: str
    source: str             # weibo | douyin
    heat_score: float       # 热度分数
    keywords: List[str]
    url: str
    fetched_at: str


@dataclass
class RealtimeContext:
    """实时上下文（注入 Prompt）"""
    weather: Dict[str, Any]
    traffic_hotspots: List[Dict[str, Any]]
    trending_topics: List                        # List[TrendItem]
    crowd_status: Dict[str, Any]    # 各景点人流
    timestamp: str
