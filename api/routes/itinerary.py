"""
行程规划接口 — 核心业务接口
"""
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from loguru import logger

from api.schemas import ItineraryRequest, ItineraryResponse, ItineraryStep
from generation.llm_service import LLMService
from generation.dynamic_prompt import PromptContext
from retrieval.hybrid_retriever import HybridRetriever, RetrievalRequest
from mcp_bridge.real_time_bridge import MCPRealTimeBridge

router = APIRouter(prefix="/api/v1", tags=["itinerary"])

llm_service: Optional[LLMService] = None
retriever: Optional[HybridRetriever] = None
mcp_bridge: Optional[MCPRealTimeBridge] = None


def init_services(
    _llm: LLMService,
    _retriever: HybridRetriever,
    _mcp: MCPRealTimeBridge,
):
    global llm_service, retriever, mcp_bridge
    llm_service = _llm
    retriever = _retriever
    mcp_bridge = _mcp


@router.post("/itinerary", response_model=ItineraryResponse)
async def plan_itinerary(req: ItineraryRequest):
    """生成行程规划（非流式）"""
    return await _plan(req)


@router.post("/itinerary/stream")
async def plan_itinerary_stream(req: ItineraryRequest):
    """生成行程规划（流式 SSE）"""

    async def event_generator():
        try:
            result = await _plan(req)
            import json
            yield f"data: {json.dumps(result.model_dump(), ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: [ERROR] {str(e)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
    )


async def _plan(req: ItineraryRequest) -> ItineraryResponse:
    """核心规划逻辑"""
    # Step 1: 获取实时上下文
    realtime_ctx = ""
    if mcp_bridge:
        realtime_ctx = await mcp_bridge.build_rag_context(
            user_lat=req.user_lat,
            user_lng=req.user_lng,
        )

    # Step 2: 检索相关 POI
    retrieved_docs = ""
    if retriever:
        # 并行检索多个类别
        import asyncio
        categories = req.category_priority or ["景点", "美食", "休闲"]

        async def search_cat(cat: str):
            resp = await retriever.retrieve(RetrievalRequest(
                query=f"贵阳 {cat} 推荐",
                user_lat=req.user_lat,
                user_lng=req.user_lng,
                category_filter=cat,
                top_k=3,
            ))
            return resp.results

        all_results = []
        for cat in categories:
            results = await search_cat(cat)
            all_results.extend(results)

        retrieved_docs = "\n---\n".join([r.content for r in all_results])

    # Step 3: LLM 生成行程
    context = PromptContext(
        user_profile={
            "preferences": req.preferences,
            "duration_hours": req.duration_hours,
            "start_time": req.start_time or "现在",
        },
        user_query=f"帮我规划一个{req.duration_hours}小时的贵阳行程",
        realtime_info=realtime_ctx,
        retrieved_docs=retrieved_docs,
        history=[],
    )

    answer = await llm_service.chat(context, intent="itinerary")

    # Step 4: 解析 LLM 输出为结构化行程
    # （简单实现：返回 LLM 原文 + 从检索结果中提取结构化 POI）
    steps = []
    for i, (poi, cat) in enumerate(zip(
        all_results[:min(len(all_results), int(req.duration_hours / 1.5))],
        categories * 10
    )):
        steps.append(ItineraryStep(
            order=i + 1,
            time_slot=f"{9+i*2:02d}:00-{9+(i+1)*2:02d}:00",
            poi_name=poi.metadata.get("name", f"地点{i+1}"),
            poi_category=cat,
            lat=poi.metadata.get("lat", req.user_lat),
            lng=poi.metadata.get("lng", req.user_lng),
            description=poi.explanation,
            crowd_status="medium",
            travel_tip=poi.explanation,
        ))

    return ItineraryResponse(
        itinerary=steps,
        weather_summary=answer[:200],
        realtime_warnings=[],
        alternative_suggestions=[],
    )
