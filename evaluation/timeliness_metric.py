"""
自定义 RAGAS 评测指标：时效性准确率 ⭐ 核心技术亮点

传统 RAGAS 三维度：
- Faithfulness（忠实度）: 回答是否忠于检索文档
- Answer Relevancy（答案相关性）: 回答是否满足用户需求
- Context Precision（检索命中率）: 检索文档是否相关

本模块新增第四维度：
- TimelinessAccuracy（时效性准确率）: 系统对实时状态的预测是否准确

定义：
  系统预测某地"人少/人多/有活动" → 用户实际反馈验证 → 计算准确率

数据来源：
  - 隐式反馈：用户是否点击了推荐地点的导航按钮
  - 显式反馈：界面上"这个建议有用吗？"👍/👎 按钮
  - 第三方验证：实际天气数据、交通数据回测
"""
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from collections import defaultdict

import numpy as np
from loguru import logger

# RAGAS 兼容导入
try:
    from ragas.metrics.base import Metric, MetricWithLLM
    from ragas.llms import BaseRagasLLM
    RAGAS_AVAILABLE = True
except ImportError:
    Metric = object
    MetricWithLLM = object
    BaseRagasLLM = object
    RAGAS_AVAILABLE = False


@dataclass
class TimelinessSample:
    """时效性评测样本"""
    query: str
    prediction: str                        # 系统回复
    predicted_crowd_level: Optional[str]   # low/medium/high
    predicted_best_time: Optional[str]     # "下午4点"
    predicted_activity: Optional[str]      # 是否推荐了活动

    # Ground truth（真实反馈）
    actual_crowd_level: Optional[str] = None
    actual_has_activity: Optional[bool] = None
    user_feedback_score: Optional[int] = None  # 1-5 用户打分
    user_clicked_navigation: Optional[bool] = None
    user_found_useful: Optional[bool] = None    # 👍/👎

    # 元数据
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    location: Optional[str] = None


@dataclass
class TimelinessResult:
    """时效性评估结果"""
    accuracy: float                     # 整体准确率
    crowd_accuracy: float               # 人流预测准确率
    activity_accuracy: float            # 活动预测准确率
    time_suggestion_accuracy: float     # 时间建议准确率
    user_satisfaction_score: float      # 用户满意度 (1-5 平均)
    click_through_rate: float           # 点击率
    total_samples: int
    detail: List[Dict[str, Any]] = field(default_factory=list)


class TimelinessAccuracy:
    """
    时效性准确率评测器

    既可作为 RAGAS Metric 插件使用，也可独立运行

    评测流程：
    1. 收集系统回复中的预测（人流等级、推荐时间、活动）
    2. 对比用户反馈/实际数据
    3. 计算各子维度的准确率
    """

    def __init__(self, name: str = "timeliness_accuracy"):
        self.name = name
        self._samples: List[TimelinessSample] = []
        self._feedback_buffer: Dict[str, List[Dict]] = defaultdict(list)

    # ==================== 数据收集 ====================

    def record_prediction(
        self,
        query: str,
        prediction: str,
        predicted_crowd: Optional[str] = None,
        predicted_time: Optional[str] = None,
        predicted_activity: Optional[str] = None,
        location: Optional[str] = None,
    ) -> str:
        """记录一次预测，返回 sample_id 用于后续关联反馈"""
        import uuid
        sample_id = str(uuid.uuid4())[:8]

        sample = TimelinessSample(
            query=query,
            prediction=prediction,
            predicted_crowd_level=predicted_crowd,
            predicted_best_time=predicted_time,
            predicted_activity=predicted_activity,
            location=location,
        )
        self._samples.append(sample)
        return sample_id

    def record_feedback(
        self,
        sample_id: str,
        actual_crowd: Optional[str] = None,
        actual_activity: Optional[bool] = None,
        user_score: Optional[int] = None,
        user_clicked: Optional[bool] = None,
        user_useful: Optional[bool] = None,
    ):
        """记录用户反馈"""
        self._feedback_buffer[sample_id].append({
            "actual_crowd_level": actual_crowd,
            "actual_has_activity": actual_activity,
            "user_feedback_score": user_score,
            "user_clicked_navigation": user_clicked,
            "user_found_useful": user_useful,
        })

    # ==================== 指标计算 ====================

    def compute(self) -> TimelinessResult:
        """
        计算时效性准确率

        Returns:
            TimelinessResult 包含各子维度得分
        """
        if not self._samples:
            logger.warning("⚠️ 无评测样本，返回空结果")
            return TimelinessResult(
                accuracy=0, crowd_accuracy=0, activity_accuracy=0,
                time_suggestion_accuracy=0, user_satisfaction_score=0,
                click_through_rate=0, total_samples=0,
            )

        total = len(self._samples)

        # --- 1. 人流预测准确率 ---
        crowd_correct = 0
        crowd_total = 0
        for s in self._samples:
            if s.predicted_crowd_level and s.actual_crowd_level:
                crowd_total += 1
                if s.predicted_crowd_level == s.actual_crowd_level:
                    crowd_correct += 1
                # 允许模糊匹配（low vs medium = 半对）
                elif self._crowd_close(s.predicted_crowd_level, s.actual_crowd_level):
                    crowd_correct += 0.5

        crowd_acc = crowd_correct / max(crowd_total, 1)

        # --- 2. 活动预测准确率 ---
        activity_correct = 0
        activity_total = 0
        for s in self._samples:
            if s.predicted_activity is not None and s.actual_has_activity is not None:
                activity_total += 1
                # 系统推荐了活动 且 确实有活动 → 正确
                pred_has = len(s.predicted_activity) > 0
                if pred_has == s.actual_has_activity:
                    activity_correct += 1

        activity_acc = activity_correct / max(activity_total, 1)

        # --- 3. 用户满意度 ---
        scores = [s.user_feedback_score for s in self._samples if s.user_feedback_score]
        avg_satisfaction = np.mean(scores) if scores else 0.0

        # --- 4. 点击率 ---
        clicked = sum(1 for s in self._samples if s.user_clicked_navigation)
        ctr = clicked / max(total, 1)

        # --- 5. 综合准确率 ---
        overall = 0.4 * crowd_acc + 0.3 * activity_acc + 0.2 * avg_satisfaction / 5 + 0.1 * ctr

        # --- 6. 生成详细报告 ---
        detail = []
        for s in self._samples:
            detail.append({
                "query": s.query,
                "location": s.location,
                "predicted_crowd": s.predicted_crowd_level,
                "actual_crowd": s.actual_crowd_level,
                "predicted_activity": s.predicted_activity,
                "actual_activity": s.actual_has_activity,
                "user_score": s.user_feedback_score,
                "user_clicked": s.user_clicked_navigation,
            })

        result = TimelinessResult(
            accuracy=round(overall, 4),
            crowd_accuracy=round(crowd_acc, 4),
            activity_accuracy=round(activity_acc, 4),
            time_suggestion_accuracy=0.0,  # TODO: 时间建议准确率需 NLP 解析
            user_satisfaction_score=round(avg_satisfaction, 2),
            click_through_rate=round(ctr, 4),
            total_samples=total,
            detail=detail,
        )

        logger.info(
            f"📊 时效性评测完成:\n"
            f"   综合准确率: {result.accuracy:.2%}\n"
            f"   人流预测: {result.crowd_accuracy:.2%} (n={crowd_total})\n"
            f"   活动预测: {result.activity_accuracy:.2%} (n={activity_total})\n"
            f"   用户满意度: {result.user_satisfaction_score:.2f}/5\n"
            f"   点击率: {result.click_through_rate:.2%}"
        )

        return result

    def reset(self):
        """清空评测数据"""
        self._samples.clear()
        self._feedback_buffer.clear()

    @staticmethod
    def _crowd_close(pred: str, actual: str) -> bool:
        """判断人流预测是否接近"""
        # low 和 medium 算接近，medium 和 high 算接近
        order = {"low": 0, "medium": 1, "high": 2}
        p = order.get(pred.lower(), -1)
        a = order.get(actual.lower(), -1)
        return abs(p - a) == 1


# ==================== RAGAS 集成 ====================

def extract_timeliness_from_response(response: str) -> Dict[str, Optional[str]]:
    """
    从模型回复中提取时效性相关的预测
    使用简单的启发式规则（生产环境可用 LLM 提取）

    Returns:
        {"crowd_level": "low"|"medium"|"high"|None,
         "best_time": "下午4点"|None,
         "activity": "路边音乐会"|None}
    """
    result = {"crowd_level": None, "best_time": None, "activity": None}

    response_lower = response.lower()

    # 人流等级检测
    if any(kw in response_lower for kw in ["人少", "人流较少", "很空", "不拥挤", "🟢"]):
        result["crowd_level"] = "low"
    elif any(kw in response_lower for kw in ["人多", "拥挤", "全是人", "人满", "🔴"]):
        result["crowd_level"] = "high"
    elif any(kw in response_lower for kw in ["适中", "一般", "🟡"]):
        result["crowd_level"] = "medium"

    # 时间建议检测
    import re
    time_patterns = [
        r'(上午|下午|晚上|傍晚)\d{1,2}[点时]',
        r'\d{1,2}[点时]再去',
        r'错峰.*?(\d{1,2}[点时])',
    ]
    for pat in time_patterns:
        match = re.search(pat, response)
        if match:
            result["best_time"] = match.group(0)
            break

    # 活动检测
    activity_keywords = ["音乐会", "音乐节", "市集", "夜市", "展览", "演出", "赛事"]
    for kw in activity_keywords:
        if kw in response:
            result["activity"] = kw
            break

    return result
