"""
MCP 实时数据桥接器 ⭐ 核心技术亮点

职责：
将微博/抖音/高德等外部数据源的非结构化实时数据，
通过 MCP 协议标准化为 RAG 可读取的 Context 文本。

架构：
┌──────────────┐     ┌─────────────────┐     ┌──────────────┐
│  外部数据源    │────▶│  MCP Bridge     │────▶│  RAG Context │
│ - 微博热搜     │     │ - 数据清洗       │     │  标准化文本    │
│ - 抖音热榜     │     │ - 结构化转换     │     │  (注入Prompt) │
│ - 高德交通     │     │ - 时效性标记     │     │              │
│ - 天气 API    │     │ - 地理相关性过滤  │     │              │
└──────────────┘     └─────────────────┘     └──────────────┘

MCP 协议参考: https://modelcontextprotocol.io/
"""
import json
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime

from loguru import logger

from mcp_bridge.tools import MCP_TOOLS, MCP_TOOLS_MAP
from data_pipeline.amap_client import AMapClient
from data_pipeline.social_crawler import SocialCrawler
from data_pipeline.models import TrendItem, RealtimeContext
from data_pipeline.multi_source_loader import MultiSourceLoader
from config.settings import settings


@dataclass
class MCPToolResult:
    """MCP 工具调用结果"""
    tool_name: str
    success: bool
    data: Any
    error: Optional[str] = None
    context_text: str = ""       # 转为 RAG 可读的文本
    executed_at: str = field(default_factory=lambda: datetime.now().isoformat())


class MCPRealTimeBridge:
    """
    MCP 实时桥接器

    三种使用模式：
    1. 作为 MCP Server：对外暴露标准化 Tool 接口，供 LangGraph Agent 调用
    2. 作为 Context Builder：将实时数据直接构建为 RAG Context 文本
    3. 作为 Standalone：独立运行，定时拉取数据并缓存
    """

    def __init__(
        self,
        amap_client: Optional[AMapClient] = None,
        social_crawler: Optional[SocialCrawler] = None,
    ):
        self.amap = amap_client or AMapClient(settings.amap_api_key)
        self.crawler = social_crawler or SocialCrawler(
            weibo_cookie=settings.weibo_cookie,
            douyin_cookie=settings.douyin_cookie,
        )

        # 工具函数注册表
        self._tool_handlers: Dict[str, Callable] = {}

    # ==================== 工具注册（MCP Server 模式） ====================

    def register_tools(self):
        """注册所有工具的处理函数"""
        self._tool_handlers = {
            "get_realtime_weather": self._handle_weather,
            "search_poi_nearby": self._handle_poi_search,
            "get_traffic_status": self._handle_traffic,
            "get_crowd_estimation": self._handle_crowd,
            "get_social_trends": self._handle_trends,
            "plan_itinerary": self._handle_plan,
        }
        logger.info(f"✅ 已注册 {len(self._tool_handlers)} 个 MCP 工具")

    async def execute_tool(self, tool_name: str, params: Dict) -> MCPToolResult:
        """
        执行 MCP 工具调用（供 Agent 框架使用）

        Args:
            tool_name: 工具名
            params: 调用参数

        Returns:
            MCPToolResult
        """
        handler = self._tool_handlers.get(tool_name)
        if handler is None:
            return MCPToolResult(
                tool_name=tool_name,
                success=False,
                data=None,
                error=f"未知工具: {tool_name}",
            )

        try:
            result = await handler(**params)
            context_text = self._to_rag_context(tool_name, result)
            return MCPToolResult(
                tool_name=tool_name,
                success=True,
                data=result,
                context_text=context_text,
            )
        except Exception as e:
            logger.error(f"工具执行失败 [{tool_name}]: {e}")
            return MCPToolResult(
                tool_name=tool_name,
                success=False,
                data=None,
                error=str(e),
            )

    # ==================== 工具处理函数 ====================

    async def _handle_weather(self, city: str = "贵阳") -> Dict:
        return await self.amap.get_weather(city)

    async def _handle_poi_search(
        self, lat: float, lng: float, keywords: str = "", radius: int = 5000
    ) -> Dict:
        pois = await self.amap.search_poi_nearby(lat, lng, keywords, radius)
        return {
            "count": len(pois),
            "pois": [
                {"name": p.name, "address": p.address, "category": p.category,
                 "lat": p.lat, "lng": p.lng, "tags": p.tags}
                for p in pois
            ],
        }

    async def _handle_traffic(self, lat: float, lng: float, radius: int = 3000) -> Dict:
        congested = await self.amap.get_traffic_nearby(lat, lng, radius)
        return {
            "congestion_count": len(congested),
            "segments": congested,
        }

    async def _handle_crowd(
        self, lat: float, lng: float, poi_name: Optional[str] = None
    ) -> Dict:
        return await self.amap.get_region_heatmap(lat, lng)

    async def _handle_trends(
        self, keywords: Optional[List[str]] = None, limit: int = 20
    ) -> Dict:
        if keywords is None:
            keywords = ["贵阳", "避暑", "音乐会", "堵车"]
        trends = await self.crawler.fetch_trending(keywords)
        return {
            "total": len(trends),
            "trends": [
                {"title": t.title, "source": t.source, "heat": t.heat_score,
                 "keywords": t.keywords}
                for t in trends[:limit]
            ],
        }

    async def _handle_plan(self, user_lat: float, user_lng: float,
                           preferences: Optional[List[str]] = None,
                           duration_hours: float = 6,
                           start_time: Optional[str] = None) -> Dict:
        """行程规划 — 这里返回结构化的规划请求，实际生成由 LLM 完成"""
        return {
            "user_location": {"lat": user_lat, "lng": user_lng},
            "preferences": preferences or [],
            "duration_hours": duration_hours,
            "start_time": start_time or datetime.now().isoformat(),
            "status": "ready_for_llm_planning",
        }

    # ==================== Context Builder 模式 ====================

    async def build_rag_context(
        self,
        user_lat: Optional[float] = None,
        user_lng: Optional[float] = None,
        user_query: str = "",
    ) -> str:
        """
        构建 RAG 可读的实时上下文文本

        将所有实时数据（天气、舆情、交通、人流）打包为一段结构化文本，
        直接注入 LLM Prompt 的「实时信息」区块。

        这是 MCP Bridge 的核心价值：
        - 外部 API 返回的 JSON → 被转为 LLM 可理解的流畅文本
        - 时效性明确标注（"5分钟前更新"）
        - 地理相关性过滤（只保留贵阳相关的）
        """
        loader = MultiSourceLoader()
        context = await loader.fetch_realtime_context(user_lat, user_lng)

        parts = []

        # 天气
        weather = context.weather
        if weather.get("current"):
            cur = weather["current"]
            parts.append(
                f"## 🌤️ 实时天气\n"
                f"- 城市: {weather.get('city', '贵阳')}\n"
                f"- {cur.get('date', '')} {cur.get('week', '')}\n"
                f"- 白天: {cur.get('dayweather', 'N/A')} {cur.get('daytemp', '')}°C\n"
                f"- 夜间: {cur.get('nightweather', 'N/A')} {cur.get('nighttemp', '')}°C\n"
                f"- 风力: {cur.get('daywind', '')} {cur.get('daypower', '')}\n"
            )

        # 交通
        if context.traffic_hotspots:
            parts.append(f"## 🚗 周边拥堵路段 ({len(context.traffic_hotspots)}处)\n")
            for t in context.traffic_hotspots[:5]:
                status_map = {3: "拥堵", 4: "严重拥堵"}
                status = status_map.get(t.get("status", 0), "未知")
                parts.append(f"- {t.get('name', '未知路段')}: {status}\n")

        # 舆情
        if context.trending_topics:
            parts.append(f"## 📊 实时舆情 ({len(context.trending_topics)}条)\n")
            for t in context.trending_topics[:8]:
                parts.append(
                    f"- [{t.source}] {t.title} "
                    f"(热度: {t.heat_score:.2f}, 关键词: {', '.join(t.keywords)})\n"
                )

        # 人流
        crowd = context.crowd_status
        if crowd:
            level = crowd.get("level", "unknown")
            score = crowd.get("heat_score", 0)
            level_emoji = {"low": "🟢", "medium": "🟡", "high": "🔴"}
            parts.append(
                f"## 👥 当前位置人流估算\n"
                f"- 人流等级: {level_emoji.get(level, '⚪')} {level}\n"
                f"- 热度得分: {score}\n"
                f"- 建议: {crowd.get('recommendation', 'N/A')}\n"
            )

        # 时间戳
        parts.append(f"\n> 数据更新时间: {context.timestamp}")

        return "\n".join(parts)

    # ==================== 工具函数 ====================

    def _to_rag_context(self, tool_name: str, result: Any) -> str:
        """
        将工具执行结果转为 RAG 可读文本

        关键设计：JSON → 自然语言转换
        - LLM 更擅长理解自然语言而非 JSON
        - 所以这里做一层"翻译"
        """
        if isinstance(result, str):
            return result

        if isinstance(result, dict):
            # 根据工具类型生成不同的文本
            if tool_name == "get_realtime_weather":
                cur = result.get("current", {})
                return (
                    f"贵阳当前天气：{cur.get('dayweather', 'N/A')}，"
                    f"白天{cur.get('daytemp', 'N/A')}°C，"
                    f"夜间{cur.get('nighttemp', 'N/A')}°C，"
                    f"{cur.get('daywind', 'N/A')} {cur.get('daypower', '')}"
                )

            elif tool_name == "search_poi_nearby":
                pois = result.get("pois", [])
                if not pois:
                    return "未搜索到周边地点"
                items = [f"{p['name']}（{p.get('category', '')}，{p.get('address', '')}）" for p in pois[:5]]
                return f"周边共{result.get('count', 0)}个地点，最近的包括：" + "；".join(items)

            elif tool_name == "get_traffic_status":
                count = result.get("congestion_count", 0)
                if count == 0:
                    return "周边交通状况良好，无明显拥堵"
                segs = result.get("segments", [])
                items = [f"{s['name']}（{s.get('status', '')}）" for s in segs[:3]]
                return f"周边有{count}处拥堵：" + "；".join(items)

            elif tool_name == "get_crowd_estimation":
                level = result.get("level", "unknown")
                score = result.get("heat_score", 0)
                level_cn = {"low": "较少", "medium": "适中", "high": "较多"}
                return (
                    f"该区域当前人流{level_cn.get(level, level)}（热度{score}），"
                    f"{result.get('recommendation', '')}"
                )

            elif tool_name == "get_social_trends":
                trends = result.get("trends", [])
                if not trends:
                    return "暂无与贵阳相关的实时热搜"
                items = [f"「{t['title']}」（{t['source']}，热度{t['heat']:.2f}）" for t in trends[:5]]
                return f"共{result.get('total', 0)}条相关热搜：" + "；".join(items)

        # Fallback: JSON
        return json.dumps(result, ensure_ascii=False, indent=2)

    # ==================== LangChain/LangGraph Tool 适配 ====================

    def to_langchain_tools(self) -> List:
        """
        将 MCP 工具转为 LangChain Tool 格式
        方便在 LangGraph Agent 中直接使用
        """
        from langchain.tools import StructuredTool
        from pydantic import BaseModel, Field

        tools = []

        # 为每个 MCP 工具创建一个 LangChain Tool
        for mcp_tool in MCP_TOOLS:
            # 动态创建 Pydantic Model（模拟 inputSchema）
            props = mcp_tool.inputSchema.get("properties", {})

            async def _run_wrapper(**kwargs):
                result = await self.execute_tool(mcp_tool.name, kwargs)
                return result.context_text if result.success else f"错误: {result.error}"

            tool = StructuredTool(
                name=mcp_tool.name,
                description=mcp_tool.description,
                func=lambda **kw: None,  # sync fallback
                coroutine=_run_wrapper,
            )
            tools.append(tool)

        logger.info(f"🔧 已生成 {len(tools)} 个 LangChain Tool")
        return tools
