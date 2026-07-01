"""
LLM 调用服务
统一封装 DeepSeek / Claude / OpenAI 的调用接口，支持流式输出
"""
import asyncio
from typing import Dict, List, Optional, Any, AsyncGenerator

from openai import AsyncOpenAI
from loguru import logger

from generation.dynamic_prompt import DynamicPromptBuilder, PromptContext
from config.settings import settings


class LLMService:
    """
    LLM 调用服务

    支持:
    - DeepSeek (默认)
    - Claude (Anthropic)
    - OpenAI 兼容接口
    """

    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
        )
        self.model = settings.llm_model
        self.temperature = settings.llm_temperature
        self.prompt_builder = DynamicPromptBuilder()

    # ==================== 非流式调用 ====================

    async def chat(
        self,
        context: PromptContext,
        intent: Optional[str] = None,
    ) -> str:
        """
        非流式对话

        Args:
            context: Prompt 上下文
            intent: 意图分类

        Returns:
            模型回复
        """
        system_prompt, user_prompt = self.prompt_builder.build(context, intent)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        logger.info(f"📤 发送请求到 {self.model} | intent={intent or 'auto'}")
        logger.debug(f"System prompt length: {len(system_prompt)}")
        logger.debug(f"User prompt length: {len(user_prompt)}")

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                max_tokens=4096,
            )

            content = response.choices[0].message.content
            logger.info(f"📥 收到回复 | tokens: {response.usage.total_tokens if response.usage else 'N/A'}")
            return content or ""

        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            raise

    # ==================== 流式调用（SSE） ====================

    async def chat_stream(
        self,
        context: PromptContext,
        intent: Optional[str] = None,
    ) -> AsyncGenerator[str, None]:
        """
        流式对话（用于 SSE 推送）

        Yields:
            逐 token 的文本增量
        """
        system_prompt, user_prompt = self.prompt_builder.build(context, intent)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        logger.info(f"📤 流式请求 → {self.model} | intent={intent or 'auto'}")

        try:
            stream = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                max_tokens=4096,
                stream=True,
            )

            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

        except Exception as e:
            logger.error(f"流式调用失败: {e}")
            yield f"\n\n[生成中断: {str(e)}]"

    # ==================== 快捷方法 ====================

    async def plan_itinerary(
        self,
        user_query: str,
        realtime_info: str,
        retrieved_docs: str,
        user_profile: Optional[Dict] = None,
        history: Optional[List[Dict]] = None,
    ) -> str:
        """快捷行程规划"""
        context = PromptContext(
            user_profile=user_profile or {},
            user_query=user_query,
            realtime_info=realtime_info,
            retrieved_docs=retrieved_docs,
            history=history or [],
        )
        return await self.chat(context, intent="itinerary")

    async def plan_itinerary_stream(
        self,
        user_query: str,
        realtime_info: str,
        retrieved_docs: str,
        user_profile: Optional[Dict] = None,
        history: Optional[List[Dict]] = None,
    ) -> AsyncGenerator[str, None]:
        """流式行程规划"""
        context = PromptContext(
            user_profile=user_profile or {},
            user_query=user_query,
            realtime_info=realtime_info,
            retrieved_docs=retrieved_docs,
            history=history or [],
        )
        async for token in self.chat_stream(context, intent="itinerary"):
            yield token

    async def answer_realtime_query(
        self,
        user_query: str,
        realtime_info: str,
    ) -> str:
        """快捷实时查询"""
        context = PromptContext(
            user_profile={},
            user_query=user_query,
            realtime_info=realtime_info,
            retrieved_docs="",
            history=[],
        )
        return await self.chat(context, intent="realtime")

    async def general_qa(
        self,
        user_query: str,
        retrieved_docs: str,
        history: Optional[List[Dict]] = None,
    ) -> str:
        """快捷一般问答"""
        context = PromptContext(
            user_profile={},
            user_query=user_query,
            realtime_info="",
            retrieved_docs=retrieved_docs,
            history=history or [],
        )
        return await self.chat(context, intent="general")
