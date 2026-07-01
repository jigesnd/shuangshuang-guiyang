"""
Pydantic 数据模型 — API 请求/响应 schema
"""
from typing import Dict, List, Optional, Any
from datetime import datetime
from pydantic import BaseModel, Field


# ==================== 对话 ====================

class ChatRequest(BaseModel):
    """对话请求"""
    query: str = Field(..., description="用户查询", min_length=1, max_length=2000)
    user_lat: Optional[float] = Field(None, description="用户纬度", ge=26.0, le=27.0)
    user_lng: Optional[float] = Field(None, description="用户经度", ge=106.0, le=108.0)
    session_id: Optional[str] = Field(None, description="会话 ID")
    preferences: Optional[List[str]] = Field(None, description="用户偏好标签")
    stream: bool = Field(False, description="是否流式返回")


class ChatResponse(BaseModel):
    """对话响应"""
    answer: str
    session_id: str
    intent: str = "general"
    retrieved_count: int = 0
    retrieval_time_ms: float = 0.0
    # 推荐的 POI 列表
    recommended_pois: List[Dict[str, Any]] = Field(default_factory=list)
    # 实时状态说明
    realtime_note: str = ""


# ==================== 检索 ====================

class RetrieveRequest(BaseModel):
    """检索请求"""
    query: str
    user_lat: Optional[float] = None
    user_lng: Optional[float] = None
    top_k: int = Field(5, ge=1, le=20)
    category_filter: Optional[str] = None
    max_distance_km: Optional[float] = Field(None, ge=0.1, le=100)


class RankedDocResponse(BaseModel):
    """排序后的文档"""
    doc_id: str
    content_preview: str = Field(..., max_length=200)
    metadata: Dict[str, Any]
    semantic_score: float
    spatial_score: float
    temporal_score: float
    final_score: float
    distance_km: Optional[float] = None
    explanation: str


class RetrieveResponse(BaseModel):
    """检索响应"""
    query: str
    results: List[RankedDocResponse]
    total_candidates: int
    retrieval_time_ms: float


# ==================== 舆情 ====================

class TrendItemResponse(BaseModel):
    """舆情条目"""
    title: str
    source: str
    heat_score: float
    keywords: List[str]
    url: str
    fetched_at: str


class TrendsRequest(BaseModel):
    """舆情查询请求"""
    keywords: Optional[List[str]] = Field(None, description="关键词过滤")
    limit: int = Field(20, ge=1, le=100)


class TrendsResponse(BaseModel):
    """舆情查询响应"""
    total: int
    trends: List[TrendItemResponse]
    updated_at: str


# ==================== 行程规划 ====================

class ItineraryRequest(BaseModel):
    """行程规划请求"""
    user_lat: float
    user_lng: float
    preferences: List[str] = Field(default_factory=list)
    duration_hours: float = Field(6.0, ge=1, le=24)
    start_time: Optional[str] = None
    category_priority: Optional[List[str]] = None  # 类别优先级
    stream: bool = Field(False, description="是否流式返回")


class ItineraryStep(BaseModel):
    """行程中的一步"""
    order: int
    time_slot: str           # "09:00-10:30"
    poi_name: str
    poi_category: str
    lat: float
    lng: float
    description: str
    crowd_status: str        # low/medium/high
    travel_tip: str


class ItineraryResponse(BaseModel):
    """行程规划响应"""
    itinerary: List[ItineraryStep]
    weather_summary: str
    realtime_warnings: List[str] = Field(default_factory=list)
    alternative_suggestions: List[str] = Field(default_factory=list)


# ==================== 反馈 ====================

class FeedbackRequest(BaseModel):
    """用户反馈"""
    session_id: str
    query: str
    answer: str
    rating: int = Field(..., ge=1, le=5, description="1-5 评分")
    useful: Optional[bool] = None   # 👍/👎
    clicked_navigation: Optional[bool] = None
    actual_crowd_level: Optional[str] = None  # "low"|"medium"|"high"
    comment: Optional[str] = None


class FeedbackResponse(BaseModel):
    """反馈确认"""
    status: str = "received"
    message: str = "感谢您的反馈！这将帮助我们优化推荐质量 🎉"


# ==================== 健康检查 ====================

class HealthResponse(BaseModel):
    """健康检查"""
    status: str = "ok"
    version: str = "0.1.0"
    uptime_seconds: float
    knowledge_base_count: int
    llm_model: str
    vector_db: str
