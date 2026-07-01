"""
RAGAS 自动化评测流水线

基于简历中已有的 RAGAS 经验，扩展为适配本项目的一键评测脚本

评测流程：
1. 加载测试 Query 集（50+ 复杂出行场景）
2. 对每个 Query 执行完整的 RAG 流程
3. 收集检索结果 + 生成结果
4. 用 RAGAS 标准三维度 + 自定义时效性维度打分
5. 输出评测报告 + 驱动迭代优化
"""
import json
import time
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime

from loguru import logger

from config.settings import settings
from evaluation.timeliness_metric import (
    TimelinessAccuracy,
    TimelinessResult,
    TimelinessSample,
    extract_timeliness_from_response,
)

# RAGAS 可用性检查
try:
    from ragas import evaluate, EvaluationDataset
    from ragas.metrics import Faithfulness, AnswerRelevancy, ContextPrecision, ContextRecall
    from ragas.llms import LangchainLLMWrapper
    from ragas.embeddings import LangchainEmbeddingsWrapper
    RAGAS_AVAILABLE = True
except ImportError:
    RAGAS_AVAILABLE = False
    logger.warning("⚠️ RAGAS 未安装，将使用自定义评测。安装: pip install ragas")


@dataclass
class EvalSample:
    """单条评测样本"""
    query: str
    generated_answer: str
    retrieved_contexts: List[str]
    ground_truth: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EvalReport:
    """评测报告"""
    timestamp: str
    total_queries: int
    # RAGAS 三维度
    faithfulness: float         # 忠实度
    answer_relevancy: float     # 答案相关性
    context_precision: float    # 检索命中率
    context_recall: float       # 检索召回率
    # 自定义维度
    timeliness: TimelinessResult
    # 综合
    overall_score: float
    # 性能
    avg_retrieval_time_ms: float
    avg_generation_time_ms: float
    # 详细
    per_query_detail: List[Dict] = field(default_factory=list)


class RAGASEvaluationPipeline:
    """
    自动化评测流水线

    设计目标：一键运行，输出量化报告
    用法:
        pipeline = RAGASEvaluationPipeline(retriever, llm_service)
        report = await pipeline.run(test_queries)
    """

    def __init__(self, retriever=None, llm_service=None):
        """
        Args:
            retriever: HybridRetriever 实例
            llm_service: LLMService 实例
        """
        self.retriever = retriever
        self.llm_service = llm_service
        self.timeliness_evaluator = TimelinessAccuracy()

        # 延迟初始化 RAGAS
        self._ragas_llm = None
        self._ragas_embeddings = None

    def _init_ragas(self):
        """初始化 RAGAS 所需组件"""
        if not RAGAS_AVAILABLE:
            raise RuntimeError("RAGAS 未安装: pip install ragas")

        if self._ragas_llm is None:
            from langchain_openai import ChatOpenAI
            from langchain_openai import OpenAIEmbeddings
            from ragas.llms import LangchainLLMWrapper
            from ragas.embeddings import LangchainEmbeddingsWrapper

            eval_llm = ChatOpenAI(
                model=settings.llm_model,
                api_key=settings.llm_api_key,
                base_url=settings.llm_base_url,
                temperature=0,
            )
            eval_embeddings = OpenAIEmbeddings(
                model=settings.embedding_model,
                api_key=settings.llm_api_key,
                base_url=settings.llm_base_url,
            )
            self._ragas_llm = LangchainLLMWrapper(eval_llm)
            self._ragas_embeddings = LangchainEmbeddingsWrapper(eval_embeddings)

    # ==================== 评测执行 ====================

    async def run(
        self,
        test_queries: List[Dict[str, Any]],
        save_report: bool = True,
    ) -> EvalReport:
        """
        执行完整评测

        Args:
            test_queries: 测试 Query 列表
                每条: {"query": str, "ground_truth": Optional[str], "user_lat": float, "user_lng": float}
            save_report: 是否保存报告到文件

        Returns:
            EvalReport
        """
        logger.info(f"🚀 开始 RAGAS 评测流水线 | {len(test_queries)} 条测试 Query")

        samples: List[EvalSample] = []
        retrieval_times = []
        generation_times = []

        for i, q in enumerate(test_queries):
            query = q["query"]
            ground_truth = q.get("ground_truth", "")
            user_lat = q.get("user_lat", 26.65)
            user_lng = q.get("user_lng", 106.63)

            logger.info(f"📝 [{i+1}/{len(test_queries)}] {query[:50]}...")

            # Step 1: 检索
            t1 = time.time()
            if self.retriever:
                from retrieval.hybrid_retriever import RetrievalRequest
                retrieval_resp = await self.retriever.retrieve(RetrievalRequest(
                    query=query,
                    user_lat=user_lat,
                    user_lng=user_lng,
                ))
                contexts = [r.content for r in retrieval_resp.results]
                retrieval_time_ms = retrieval_resp.retrieval_time_ms
            else:
                contexts = []
                retrieval_time_ms = 0

            t2 = time.time()
            retrieval_times.append(retrieval_time_ms)

            # Step 2: 生成
            if self.llm_service:
                from generation.dynamic_prompt import PromptContext
                context = PromptContext(
                    user_profile={},
                    user_query=query,
                    realtime_info="",
                    retrieved_docs="\n---\n".join(contexts),
                    history=[],
                )
                answer = await self.llm_service.chat(context)
            else:
                answer = ""

            t3 = time.time()
            gen_time_ms = (t3 - t2) * 1000
            generation_times.append(gen_time_ms)

            # Step 3: 收集样本
            sample = EvalSample(
                query=query,
                generated_answer=answer,
                retrieved_contexts=contexts,
                ground_truth=ground_truth,
                metadata={"user_lat": user_lat, "user_lng": user_lng},
            )
            samples.append(sample)

            # Step 4: 提取时效性预测
            timeliness_info = extract_timeliness_from_response(answer)
            self.timeliness_evaluator.record_prediction(
                query=query,
                prediction=answer,
                predicted_crowd=timeliness_info.get("crowd_level"),
                predicted_time=timeliness_info.get("best_time"),
                predicted_activity=timeliness_info.get("activity"),
            )

        # ===== 计算 RAGAS 指标 =====
        ragas_scores = await self._compute_ragas(samples)

        # ===== 计算时效性 =====
        timeliness_result = self.timeliness_evaluator.compute()

        # ===== 汇总报告 =====
        report = EvalReport(
            timestamp=datetime.now().isoformat(),
            total_queries=len(test_queries),
            faithfulness=ragas_scores.get("faithfulness", 0),
            answer_relevancy=ragas_scores.get("answer_relevancy", 0),
            context_precision=ragas_scores.get("context_precision", 0),
            context_recall=ragas_scores.get("context_recall", 0),
            timeliness=timeliness_result,
            overall_score=self._compute_overall(ragas_scores, timeliness_result),
            avg_retrieval_time_ms=sum(retrieval_times) / max(len(retrieval_times), 1),
            avg_generation_time_ms=sum(generation_times) / max(len(generation_times), 1),
            per_query_detail=[{
                "query": s.query,
                "answer_preview": s.generated_answer[:200],
                "num_contexts": len(s.retrieved_contexts),
            } for s in samples],
        )

        # 输出报告
        self._print_report(report)

        # 保存
        if save_report:
            self._save_report(report)

        return report

    async def _compute_ragas(self, samples: List[EvalSample]) -> Dict[str, float]:
        """计算 RAGAS 标准指标"""
        if not RAGAS_AVAILABLE:
            logger.warning("RAGAS 不可用，跳过标准指标计算")
            return {}

        if not samples:
            return {}

        try:
            self._init_ragas()

            # 构建 RAGAS Dataset
            dataset_dict = {
                "question": [s.query for s in samples],
                "answer": [s.generated_answer for s in samples],
                "contexts": [s.retrieved_contexts if s.retrieved_contexts else ["无"] for s in samples],
                "ground_truth": [s.ground_truth or s.query for s in samples],
            }

            metrics = [
                Faithfulness(),
                AnswerRelevancy(),
                ContextPrecision(),
                ContextRecall(),
            ]

            result = evaluate(
                dataset=dataset_dict,
                metrics=metrics,
                llm=self._ragas_llm,
                embeddings=self._ragas_embeddings,
            )

            scores = {}
            for metric_name in ["faithfulness", "answer_relevancy", "context_precision", "context_recall"]:
                if metric_name in result:
                    scores[metric_name] = float(result[metric_name])

            logger.info(f"📊 RAGAS 标准指标: {scores}")
            return scores

        except Exception as e:
            logger.error(f"RAGAS 计算失败: {e}")
            return {}

    @staticmethod
    def _compute_overall(ragas: Dict[str, float], timeliness: TimelinessResult) -> float:
        """计算综合得分"""
        weights = {
            "faithfulness": 0.20,
            "answer_relevancy": 0.20,
            "context_precision": 0.15,
            "context_recall": 0.10,
            "timeliness": 0.35,
        }
        score = 0.0
        score += weights["faithfulness"] * ragas.get("faithfulness", 0)
        score += weights["answer_relevancy"] * ragas.get("answer_relevancy", 0)
        score += weights["context_precision"] * ragas.get("context_precision", 0)
        score += weights["context_recall"] * ragas.get("context_recall", 0)
        score += weights["timeliness"] * timeliness.accuracy
        return round(score, 4)

    def _print_report(self, report: EvalReport):
        """打印评测报告"""
        print("\n" + "=" * 60)
        print("  📊 RAGAS + 时效性 评测报告")
        print("=" * 60)
        print(f"  时间: {report.timestamp}")
        print(f"  测试 Query 数: {report.total_queries}")
        print("-" * 60)
        print(f"  📖 忠实度 (Faithfulness):     {report.faithfulness:.2%}")
        print(f"  📖 答案相关性 (Relevancy):     {report.answer_relevancy:.2%}")
        print(f"  🔍 检索命中率 (Precision):    {report.context_precision:.2%}")
        print(f"  🔍 检索召回率 (Recall):       {report.context_recall:.2%}")
        print(f"  ⏱️  时效性准确率:              {report.timeliness.accuracy:.2%}")
        print(f"     ├ 人流预测:                {report.timeliness.crowd_accuracy:.2%}")
        print(f"     └ 活动预测:                {report.timeliness.activity_accuracy:.2%}")
        print("-" * 60)
        print(f"  ⭐ 综合得分:                  {report.overall_score:.2%}")
        print(f"  ⚡ 平均检索耗时:              {report.avg_retrieval_time_ms:.0f}ms")
        print(f"  ⚡ 平均生成耗时:              {report.avg_generation_time_ms:.0f}ms")
        print("=" * 60 + "\n")

    def _save_report(self, report: EvalReport):
        """保存评测报告"""
        import json
        report_path = f"data/eval_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump({
                "timestamp": report.timestamp,
                "total_queries": report.total_queries,
                "faithfulness": report.faithfulness,
                "answer_relevancy": report.answer_relevancy,
                "context_precision": report.context_precision,
                "context_recall": report.context_recall,
                "timeliness_accuracy": report.timeliness.accuracy,
                "overall_score": report.overall_score,
                "avg_retrieval_time_ms": report.avg_retrieval_time_ms,
                "avg_generation_time_ms": report.avg_generation_time_ms,
            }, f, ensure_ascii=False, indent=2)
        logger.info(f"📁 评测报告已保存: {report_path}")
