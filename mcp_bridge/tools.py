"""
MCP (Model Context Protocol) 工具定义

定义所有可供 LLM Agent 调用的工具，包括：
- 实时天气查询
- POI 周边搜索
- 实时舆情查询
- 交通态势查询
- 区域热力/人流估算

每个工具都遵循 MCP 协议规范，包含 name/description/inputSchema。
"""
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field


@dataclass
class MCPToolDefinition:
    """MCP 工具定义"""
    name: str
    description: str
    inputSchema: Dict[str, Any]


# ==================== 工具定义清单 ====================

MCP_TOOLS: List[MCPToolDefinition] = [
    MCPToolDefinition(
        name="get_realtime_weather",
        description="获取指定城市的实时天气信息，包括温度、天气状况、湿度、风力等",
        inputSchema={
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": "城市名称，如 '贵阳'",
                    "default": "贵阳",
                },
            },
            "required": [],
        },
    ),
    MCPToolDefinition(
        name="search_poi_nearby",
        description="搜索用户周边的 POI（景点/美食/住宿等），结合 GPS 位置返回最近的结果",
        inputSchema={
            "type": "object",
            "properties": {
                "lat": {
                    "type": "number",
                    "description": "用户当前纬度",
                },
                "lng": {
                    "type": "number",
                    "description": "用户当前经度",
                },
                "keywords": {
                    "type": "string",
                    "description": "搜索关键词，如 '景点'、'美食'、'咖啡厅'",
                },
                "radius": {
                    "type": "integer",
                    "description": "搜索半径（米），默认 5000",
                    "default": 5000,
                },
            },
            "required": ["lat", "lng"],
        },
    ),
    MCPToolDefinition(
        name="get_traffic_status",
        description="获取指定位置周边的实时交通态势，识别拥堵路段",
        inputSchema={
            "type": "object",
            "properties": {
                "lat": {"type": "number"},
                "lng": {"type": "number"},
                "radius": {
                    "type": "integer",
                    "description": "搜索半径（米），默认 3000",
                    "default": 3000,
                },
            },
            "required": ["lat", "lng"],
        },
    ),
    MCPToolDefinition(
        name="get_crowd_estimation",
        description="估算指定区域的人流密度（基于 POI 密度 + 交通态势综合推算），返回 low/medium/high 三级",
        inputSchema={
            "type": "object",
            "properties": {
                "lat": {"type": "number"},
                "lng": {"type": "number"},
                "poi_name": {
                    "type": "string",
                    "description": "可选：指定景点名称进行针对性估算",
                },
            },
            "required": ["lat", "lng"],
        },
    ),
    MCPToolDefinition(
        name="get_social_trends",
        description="获取与贵阳文旅相关的实时社交媒体热搜/舆情，包括微博热搜和抖音热榜",
        inputSchema={
            "type": "object",
            "properties": {
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "搜索关键词列表，如 ['贵阳', '避暑', '音乐会']",
                },
                "limit": {
                    "type": "integer",
                    "description": "返回条数上限",
                    "default": 20,
                },
            },
            "required": [],
        },
    ),
    MCPToolDefinition(
        name="plan_itinerary",
        description="基于用户偏好、实时天气、人流和距离，生成一份个性化的贵阳行程规划",
        inputSchema={
            "type": "object",
            "properties": {
                "user_lat": {"type": "number"},
                "user_lng": {"type": "number"},
                "preferences": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "用户偏好标签，如 ['避暑', '美食', '户外', '文化']",
                },
                "duration_hours": {
                    "type": "number",
                    "description": "计划游玩时长（小时）",
                    "default": 6,
                },
                "start_time": {
                    "type": "string",
                    "description": "出发时间，ISO 格式",
                },
            },
            "required": ["user_lat", "user_lng"],
        },
    ),
]

# 工具名 → 定义 的快速索引
MCP_TOOLS_MAP: Dict[str, MCPToolDefinition] = {t.name: t for t in MCP_TOOLS}


def get_tool_names() -> List[str]:
    """获取所有工具名称"""
    return [t.name for t in MCP_TOOLS]


def get_tool_schema(tool_name: str) -> Optional[Dict]:
    """获取指定工具的 JSON Schema"""
    tool = MCP_TOOLS_MAP.get(tool_name)
    return tool.inputSchema if tool else None
