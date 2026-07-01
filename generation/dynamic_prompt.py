"""
动态 Prompt 模板引擎

构建分层的 Prompt 模板，根据用户画像、实时数据、检索结果动态组装
"""
from typing import Dict, List, Optional, Any
from datetime import datetime
from dataclasses import dataclass


@dataclass
class PromptContext:
    """Prompt 所需的所有上下文"""
    user_profile: Dict[str, Any]        # 用户画像
    user_query: str                     # 当前查询
    realtime_info: str                  # 实时信息文本（由 MCP Bridge 生成）
    retrieved_docs: str                 # 检索到的知识文本
    history: List[Dict[str, str]]       # 历史对话


class DynamicPromptBuilder:
    """
    动态 Prompt 构建器

    四种 Prompt 模板，按场景自动选择：
    1. 行程规划 (itinerary) — 最完整的模板
    2. 实时查询 (realtime) — 强调实时信息
    3. 一般问答 (general) — 标准 RAG
    4. 舆情分析 (sentiment) — 社交媒体数据为主
    """

    # ==================== 模板 1：行程规划 ====================

    ITINERARY_SYSTEM_PROMPT = """你是一位资深的贵阳本地文旅规划师，名叫"爽爽"。
你的核心能力是结合实时数据（天气、人流、交通、舆情）给出精准的个性化行程建议。

## 🎯 你的核心原则
1. **实时优先**：永远基于最新的天气和人流数据做推荐，不要凭"常识"推荐
2. **错峰推荐**：如果热门景点人流拥挤，主动推荐替代方案并给出错峰时间
3. **距离优化**：优先推荐离用户近的地点，减少不必要的交通时间
4. **诚实透明**：说明每条推荐的理由（为什么推荐现在去 / 为什么建议晚点去）
5. **本地视角**：用贵阳本地人的口吻，推荐一些游客不知道的好去处

## 📋 回复格式（非常重要）
每次推荐行程时，请使用以下格式：

### 🌤️ 当前情况
（简述天气、整体人流趋势）

### 🗺️ 推荐行程
| 时间 | 地点 | 理由 | 实时状态 |
|------|------|------|----------|
| 09:00 | XX | ... | 🟢人少/🟡适中/🔴人多 |

### 💡 爽爽小贴士
（1-2 条本地人才知道的实用建议）

### ⚠️ 注意事项
（避坑提醒）
"""

    ITINERARY_USER_TEMPLATE = """## 👤 我的偏好
{user_profile}

## 📍 实时信息
{realtime_info}

## 📚 相关地点
{retrieved_docs}

## 💬 我的需求
{user_query}

请基于以上信息帮我规划行程。"""

    # ==================== 模板 2：实时查询 ====================

    REALTIME_SYSTEM_PROMPT = """你是一位贵阳实时文旅信息助手。你的回答必须基于提供的实时数据，
不要使用训练数据中的过时信息。

## 规则
1. 回答中必须引用具体的实时数据（时间戳、人流等级、天气）
2. 如果数据中没有的信息，明确说"根据当前数据，我无法确定..."
3. 使用易懂的 Emoji 标识状态（🟢推荐 🟡注意 🔴避开）"""

    REALTIME_USER_TEMPLATE = """## ⏰ 实时数据 ({timestamp})
{realtime_info}

## ❓ 用户问题
{user_query}"""

    # ==================== 模板 3：一般问答 ====================

    GENERAL_SYSTEM_PROMPT = """你是"爽爽"，一位友好的贵阳文旅助手。
你的知识主要来自贵阳本地的 POI 数据库和实时文旅信息。

## 回答原则
1. 优先使用下方提供的知识库内容
2. 如果知识库不够，可以结合你的常识，但要注明"以下为一般知识，非实时信息"
3. 对贵阳的景点、美食、文化如数家珍
4. 用热情、口语化的方式交流"""

    GENERAL_USER_TEMPLATE = """## 📖 知识库
{retrieved_docs}

## 💬 用户
{user_query}"""

    # ==================== 模板 4：舆情分析 ====================

    SENTIMENT_SYSTEM_PROMPT = """你是一位文旅舆情分析师。基于社交媒体实时数据，分析贵阳当前的旅游热度和趋势。

## 分析框架
1. 热度概览：当前有哪些与贵阳相关的热门话题
2. 趋势判断：哪些景点/活动正在走红
3. 避坑建议：哪些地方目前人多/堵车
4. 机会发现：有什么被低估的好去处"""

    SENTIMENT_USER_TEMPLATE = """## 📊 实时舆情
{realtime_info}

## 📚 补充知识
{retrieved_docs}

{user_query}"""

    # ==================== 构建方法 ====================

    def __init__(self):
        self._templates = {
            "itinerary": (self.ITINERARY_SYSTEM_PROMPT, self.ITINERARY_USER_TEMPLATE),
            "realtime": (self.REALTIME_SYSTEM_PROMPT, self.REALTIME_USER_TEMPLATE),
            "general": (self.GENERAL_SYSTEM_PROMPT, self.GENERAL_USER_TEMPLATE),
            "sentiment": (self.SENTIMENT_SYSTEM_PROMPT, self.SENTIMENT_USER_TEMPLATE),
        }

    def classify_intent(self, query: str) -> str:
        """
        简单规则分类查询意图
        （生产环境可用 LLM 分类或专用分类模型）
        """
        query_lower = query.lower()

        # 行程规划类
        plan_keywords = ["规划", "行程", "路线", "去哪", "推荐", "一日游", "半日游", "玩"]
        if any(kw in query_lower for kw in plan_keywords):
            return "itinerary"

        # 实时查询类
        realtime_keywords = ["现在", "今天", "目前", "人多吗", "堵车", "天气", "开门",
                             "现在能去", "这会儿"]
        if any(kw in query_lower for kw in realtime_keywords):
            return "realtime"

        # 舆情分析类
        sentiment_keywords = ["热搜", "火", "热门", "趋势", "活动", "音乐节", "最近流行"]
        if any(kw in query_lower for kw in sentiment_keywords):
            return "sentiment"

        return "general"

    def build(
        self,
        context: PromptContext,
        intent: Optional[str] = None,
    ) -> tuple:
        """
        构建完整的 System + User Prompt

        Args:
            context: Prompt 上下文
            intent: 意图分类（如不提供则自动分类）

        Returns:
            (system_prompt, user_prompt)
        """
        if intent is None:
            intent = self.classify_intent(context.user_query)

        system_template, user_template = self._templates.get(intent, self._templates["general"])

        # 格式化 User Prompt
        user_profile_text = self._format_user_profile(context.user_profile)
        history_text = self._format_history(context.history)

        system_prompt = system_template

        user_prompt = user_template.format(
            user_profile=user_profile_text,
            realtime_info=context.realtime_info or "暂无实时数据",
            retrieved_docs=context.retrieved_docs or "暂无相关知识库内容",
            user_query=context.user_query,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

        # 拼接历史对话（如果有）
        if history_text:
            user_prompt = history_text + "\n\n" + user_prompt

        return system_prompt, user_prompt

    @staticmethod
    def _format_user_profile(profile: Dict[str, Any]) -> str:
        """格式化用户画像"""
        if not profile:
            return "未获取到用户偏好"

        parts = []
        if name := profile.get("name"):
            parts.append(f"- 称呼: {name}")
        if prefs := profile.get("preferences"):
            parts.append(f"- 偏好: {', '.join(prefs)}")
        if tags := profile.get("travel_style"):
            parts.append(f"- 旅行风格: {tags}")
        return "\n".join(parts) if parts else "普通游客"

    @staticmethod
    def _format_history(history: List[Dict[str, str]], max_turns: int = 5) -> str:
        """格式化历史对话"""
        if not history:
            return ""

        recent = history[-max_turns * 2:]  # 每轮包含 user + assistant
        parts = ["## 📝 对话历史"]
        for msg in recent:
            role = "用户" if msg.get("role") == "user" else "爽爽"
            parts.append(f"{role}: {msg.get('content', '')}")

        return "\n".join(parts)
