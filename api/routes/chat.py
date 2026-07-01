"""
对话接口 — 核心交互入口
支持普通对话 + SSE 流式输出
"""
import uuid
import time
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from loguru import logger

from api.schemas import (
    ChatRequest, ChatResponse,
    FeedbackRequest, FeedbackResponse,
)
from generation.dynamic_prompt import PromptContext
from generation.llm_service import LLMService
from retrieval.hybrid_retriever import HybridRetriever, RetrievalRequest
from mcp_bridge.real_time_bridge import MCPRealTimeBridge

router = APIRouter(prefix="/api/v1", tags=["chat"])

# 全局服务实例（由 app 启动时注入）
llm_service: Optional[LLMService] = None
retriever: Optional[HybridRetriever] = None
mcp_bridge: Optional[MCPRealTimeBridge] = None

# 简易会话存储
_session_store: Dict[str, List[Dict]] = {}


def init_services(
    _llm: LLMService,
    _retriever: HybridRetriever,
    _mcp: MCPRealTimeBridge,
):
    global llm_service, retriever, mcp_bridge
    llm_service = _llm
    retriever = _retriever
    mcp_bridge = _mcp


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """普通对话（非流式）"""
    session_id = req.session_id or str(uuid.uuid4())[:8]

    # Step 1: 获取实时上下文
    realtime_ctx = ""
    if mcp_bridge:
        realtime_ctx = await mcp_bridge.build_rag_context(
            user_lat=req.user_lat,
            user_lng=req.user_lng,
            user_query=req.query,
        )

    # Step 2: 检索
    retrieved_docs = ""
    retrieved_pois = []
    retrieval_time = 0.0
    retrieved_count = 0

    if retriever:
        retrieval_resp = await retriever.retrieve(RetrievalRequest(
            query=req.query,
            user_lat=req.user_lat,
            user_lng=req.user_lng,
        ))
        retrieved_docs = "\n---\n".join([r.content for r in retrieval_resp.results])
        retrieved_pois = [
            {
                "name": r.metadata.get("name", ""),
                "category": r.metadata.get("category", ""),
                "lat": r.metadata.get("lat"),
                "lng": r.metadata.get("lng"),
                "score": r.final_score,
                "explanation": r.explanation,
            }
            for r in retrieval_resp.results
        ]
        retrieval_time = retrieval_resp.retrieval_time_ms
        retrieved_count = len(retrieval_resp.results)

    # Step 3: 生成
    history = _session_store.get(session_id, [])
    context = PromptContext(
        user_profile={"preferences": req.preferences or []},
        user_query=req.query,
        realtime_info=realtime_ctx,
        retrieved_docs=retrieved_docs,
        history=history,
    )

    answer = await llm_service.chat(context)

    # Step 4: 更新会话历史
    _session_store.setdefault(session_id, []).extend([
        {"role": "user", "content": req.query},
        {"role": "assistant", "content": answer},
    ])

    return ChatResponse(
        answer=answer,
        session_id=session_id,
        retrieved_count=retrieved_count,
        retrieval_time_ms=retrieval_time,
        recommended_pois=retrieved_pois,
        realtime_note="已融合实时数据" if realtime_ctx else "无实时数据",
    )


@router.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    """流式对话（SSE）"""
    session_id = req.session_id or str(uuid.uuid4())[:8]

    # 并行获取上下文
    realtime_ctx = ""
    retrieved_docs = ""

    if mcp_bridge:
        realtime_ctx = await mcp_bridge.build_rag_context(
            user_lat=req.user_lat,
            user_lng=req.user_lng,
            user_query=req.query,
        )

    if retriever:
        retrieval_resp = await retriever.retrieve(RetrievalRequest(
            query=req.query,
            user_lat=req.user_lat,
            user_lng=req.user_lng,
        ))
        retrieved_docs = "\n---\n".join([r.content for r in retrieval_resp.results])

    history = _session_store.get(session_id, [])
    context = PromptContext(
        user_profile={"preferences": req.preferences or []},
        user_query=req.query,
        realtime_info=realtime_ctx,
        retrieved_docs=retrieved_docs,
        history=history,
    )

    full_answer = ""

    async def event_generator():
        nonlocal full_answer
        try:
            async for token in llm_service.chat_stream(context):
                full_answer += token
                yield f"data: {token}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: [ERROR] {str(e)}\n\n"

        # 更新会话历史
        _session_store.setdefault(session_id, []).extend([
            {"role": "user", "content": req.query},
            {"role": "assistant", "content": full_answer},
        ])

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Session-Id": session_id,
        },
    )


@router.post("/feedback", response_model=FeedbackResponse)
async def submit_feedback(fb: FeedbackRequest):
    """用户反馈提交"""
    logger.info(
        f"📝 用户反馈: session={fb.session_id} rating={fb.rating} "
        f"useful={fb.useful} crowd={fb.actual_crowd_level}"
    )
    # TODO: 将反馈写入数据库/评测系统
    return FeedbackResponse()
