"""
MCP Bridge 模块单元测试
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch

from mcp_bridge.tools import MCP_TOOLS, MCP_TOOLS_MAP, get_tool_names, get_tool_schema
from mcp_bridge.real_time_bridge import MCPRealTimeBridge, MCPToolResult


class TestMCPTools:
    """测试 MCP 工具定义"""

    def test_all_tools_have_required_fields(self):
        """测试所有工具定义包含必要字段"""
        for tool in MCP_TOOLS:
            assert tool.name, f"{tool} 缺少 name"
            assert tool.description, f"{tool} 缺少 description"
            assert tool.inputSchema, f"{tool} 缺少 inputSchema"
            assert "properties" in tool.inputSchema

    def test_tool_names_unique(self):
        """测试工具名唯一"""
        names = [t.name for t in MCP_TOOLS]
        assert len(names) == len(set(names)), "工具名重复"

    def test_get_tool_names(self):
        """测试获取工具名列表"""
        names = get_tool_names()
        assert len(names) == len(MCP_TOOLS)
        assert "get_realtime_weather" in names
        assert "search_poi_nearby" in names

    def test_get_tool_schema(self):
        """测试获取工具 Schema"""
        schema = get_tool_schema("get_realtime_weather")
        assert schema is not None
        assert "properties" in schema

    def test_get_tool_schema_unknown(self):
        """测试获取不存在工具的 Schema"""
        schema = get_tool_schema("nonexistent_tool")
        assert schema is None

    def test_tools_map_consistent(self):
        """测试工具映射一致性"""
        for tool in MCP_TOOLS:
            assert MCP_TOOLS_MAP[tool.name] == tool


class TestMCPRealTimeBridge:
    """测试 MCP 实时桥接器"""

    @pytest.fixture
    def bridge(self):
        """创建 Mock Bridge"""
        with (
            patch('mcp_bridge.real_time_bridge.AMapClient'),
            patch('mcp_bridge.real_time_bridge.SocialCrawler'),
        ):
            bridge = MCPRealTimeBridge.__new__(MCPRealTimeBridge)
            bridge.amap = AsyncMock()
            bridge.crawler = AsyncMock()
            bridge._tool_handlers = {}
            bridge.register_tools()
            return bridge

    def test_register_tools(self, bridge):
        """测试工具注册"""
        assert len(bridge._tool_handlers) == 6
        assert "get_realtime_weather" in bridge._tool_handlers
        assert "plan_itinerary" in bridge._tool_handlers

    @pytest.mark.asyncio
    async def test_execute_known_tool(self, bridge):
        """测试执行已知工具"""
        bridge._tool_handlers["get_realtime_weather"] = AsyncMock(
            return_value={"city": "贵阳", "current": {"daytemp": "28"}}
        )

        result = await bridge.execute_tool("get_realtime_weather", {"city": "贵阳"})
        assert result.success is True
        assert result.tool_name == "get_realtime_weather"
        assert result.context_text != ""

    @pytest.mark.asyncio
    async def test_execute_unknown_tool(self, bridge):
        """测试执行未知工具"""
        result = await bridge.execute_tool("unknown_tool", {})
        assert result.success is False
        assert "未知工具" in result.error

    @pytest.mark.asyncio
    async def test_build_rag_context(self, bridge):
        """测试构建 RAG 上下文"""
        with patch('mcp_bridge.real_time_bridge.MultiSourceLoader') as mock_loader_cls:
            mock_loader = AsyncMock()
            mock_loader.fetch_realtime_context = AsyncMock(
                return_value=Mock(
                    weather={},
                    traffic_hotspots=[],
                    trending_topics=[],
                    crowd_status={},
                    timestamp="2026-07-01T12:00:00",
                )
            )
            mock_loader_cls.return_value = mock_loader

            ctx = await bridge.build_rag_context(
                user_lat=26.58,
                user_lng=106.72,
                user_query="测试",
            )
            assert isinstance(ctx, str)

    def test_to_rag_context_weather(self, bridge):
        """测试天气数据 → RAG 文本转换"""
        result = {"city": "贵阳", "current": {"dayweather": "晴", "daytemp": "30",
                  "nighttemp": "20", "daywind": "南风", "daypower": "2级"}}
        text = bridge._to_rag_context("get_realtime_weather", result)
        assert "30" in text
        assert "晴" in text
