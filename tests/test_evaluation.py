"""
评测模块单元测试
"""
import pytest

from evaluation.timeliness_metric import (
    TimelinessAccuracy,
    TimelinessSample,
    TimelinessResult,
    extract_timeliness_from_response,
)


class TestTimelinessAccuracy:
    """测试时效性准确率评测器"""

    @pytest.fixture
    def evaluator(self):
        return TimelinessAccuracy()

    def test_empty_samples_returns_zero(self, evaluator):
        """测试无样本时返回零"""
        result = evaluator.compute()
        assert result.total_samples == 0
        assert result.accuracy == 0

    def test_crowd_accuracy_perfect(self, evaluator):
        """测试人流预测完全正确"""
        evaluator.record_prediction(
            "甲秀楼人多吗",
            "甲秀楼目前人流较多，建议错峰前往",
            predicted_crowd="high",
        )
        # 模拟用户反馈
        for s in evaluator._samples:
            s.actual_crowd_level = "high"

        result = evaluator.compute()
        assert result.crowd_accuracy == 1.0
        assert result.total_samples == 1

    def test_crowd_accuracy_partial(self, evaluator):
        """测试人流预测部分正确"""
        evaluator.record_prediction("query1", "人少", predicted_crowd="low")
        evaluator.record_prediction("query2", "人多", predicted_crowd="high")

        evaluator._samples[0].actual_crowd_level = "low"    # ✅
        evaluator._samples[1].actual_crowd_level = "medium"  # 🤏 部分对

        result = evaluator.compute()
        # sample0: 1.0, sample1: 0.5 (low→medium = close)
        assert result.crowd_accuracy == 0.75
        assert result.total_samples == 2

    def test_user_satisfaction(self, evaluator):
        """测试用户满意度计算"""
        evaluator.record_prediction("query", "答案", predicted_crowd="low")
        evaluator._samples[0].user_feedback_score = 5

        result = evaluator.compute()
        assert result.user_satisfaction_score == 5.0

    def test_click_through_rate(self, evaluator):
        """测试点击率计算"""
        evaluator.record_prediction("q1", "a1")
        evaluator.record_prediction("q2", "a2")

        evaluator._samples[0].user_clicked_navigation = True
        evaluator._samples[1].user_clicked_navigation = False

        result = evaluator.compute()
        assert result.click_through_rate == 0.5

    def test_reset(self, evaluator):
        """测试重置功能"""
        evaluator.record_prediction("query", "answer")
        assert evaluator._samples
        evaluator.reset()
        assert not evaluator._samples


class TestExtractTimeliness:
    """测试从回复中提取时效性信息"""

    def test_extract_crowd_low(self):
        """测试提取'人少'"""
        response = "青岩古镇目前人少，是游览的好时机，建议前往。"
        info = extract_timeliness_from_response(response)
        assert info["crowd_level"] == "low"

    def test_extract_crowd_high(self):
        """测试提取'人多'"""
        response = "甲秀楼现在全是人，非常拥挤，建议下午4点再去。"
        info = extract_timeliness_from_response(response)
        assert info["crowd_level"] == "high"

    def test_extract_time(self):
        """测试提取时间建议"""
        response = "建议您下午4点再去，现在人比较多。"
        info = extract_timeliness_from_response(response)
        assert info["best_time"] is not None
        assert "4" in info["best_time"]

    def test_extract_activity(self):
        """测试提取活动信息"""
        response = "今晚在花溪有路边音乐会，非常推荐去体验一下。"
        info = extract_timeliness_from_response(response)
        assert info["activity"] == "音乐会"

    def test_extract_empty(self):
        """测试空响应"""
        info = extract_timeliness_from_response("这是一个普通的景点介绍。")
        assert info["crowd_level"] is None
        assert info["activity"] is None
