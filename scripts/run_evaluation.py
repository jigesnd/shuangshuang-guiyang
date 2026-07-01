"""
批量运行评测脚本

使用预定义的 50+ 贵阳文旅测试 Query，
一键执行完整的 RAGAS + 时效性评测

运行: python scripts/run_evaluation.py
"""
import sys
import asyncio
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from evaluation.ragas_pipeline import RAGASEvaluationPipeline
from evaluation.timeliness_metric import TimelinessAccuracy
from config.settings import settings


# 贵阳文旅测试 Query 集（50+ 条，覆盖多种场景）
TEST_QUERIES = [
    # === 实时查询类（10条） ===
    {"query": "现在甲秀楼人多吗？适合去拍照吗？", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "今天贵阳天气怎么样，适合户外活动吗？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "青岩古镇现在堵车吗？从市区开车要多久？", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "黔灵山公园这会儿人多不多？", "user_lat": 26.60, "user_lng": 106.70},
    {"query": "花溪公园附近现在有停车位吗？", "user_lat": 26.43, "user_lng": 106.66},
    {"query": "现在贵阳哪里人少又凉快？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "天河潭今天开园吗？有活动吗？", "user_lat": 26.45, "user_lng": 106.57},
    {"query": "红枫湖现在适合去吗？水位怎么样？", "user_lat": 26.52, "user_lng": 106.42},
    {"query": "南江大峡谷漂流今天开放吗？", "user_lat": 26.95, "user_lng": 106.95},
    {"query": "贵阳现在有哪里在搞路边音乐会？", "user_lat": 26.65, "user_lng": 106.63},

    # === 行程规划类（12条） ===
    {"query": "帮我规划一个贵阳一日游，重点避暑", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "带老人和小孩，贵阳半天怎么安排？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "我是大学生，预算300，推荐贵阳2日游", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "第一次来贵阳，经典路线怎么走？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "贵阳夜景去哪里看？推荐一条晚上逛的路线", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "雨天在贵阳能去哪里玩？给我一个室内方案", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "从贵阳北站出发，4小时能去哪？", "user_lat": 26.62, "user_lng": 106.67},
    {"query": "情侣约会，贵阳有什么浪漫的地方推荐？", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "我最喜欢拍照，推荐贵阳几个出片的地方", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "贵阳周边一日自驾游路线", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "中午到贵阳，下午和晚上怎么玩？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "贵阳3日深度游，不用太赶的节奏", "user_lat": 26.58, "user_lng": 106.72},

    # === 美食推荐类（8条） ===
    {"query": "贵阳哪家肠旺面最正宗？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "在贵阳想吃地道的酸汤鱼，推荐去哪？", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "贵阳有什么必吃的小吃街？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "丝娃娃哪家好吃？要本地人常去的那种", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "贵阳早点吃什么？推荐几个当地人去的店", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "花溪牛肉粉哪家强？", "user_lat": 26.43, "user_lng": 106.66},
    {"query": "贵阳哪里有夜市？晚上11点还开的那种", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "预算100块，在贵阳能吃些什么特色？", "user_lat": 26.65, "user_lng": 106.63},

    # === 活动/事件类（6条） ===
    {"query": "这个周末贵阳有什么好玩的活动？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "贵阳最近有演唱会或者音乐节吗？", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "贵阳哪个地方经常有路边表演？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "暑假贵阳有什么特色节庆活动？", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "贵阳数博会是什么时候？值得去看吗？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "贵阳马拉松一般什么时候举办？路线经过哪里？", "user_lat": 26.58, "user_lng": 106.72},

    # === 交通/避坑类（6条） ===
    {"query": "贵阳老城区和观山湖区，住哪里更方便旅游？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "贵阳地铁能到哪些景点？", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "从贵阳去黄果树瀑布怎么走最方便？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "贵阳7月份旅游有什么需要避坑的？", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "贵阳哪些景点对老年人免票？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "在贵阳打车方便还是坐公交方便？", "user_lat": 26.58, "user_lng": 106.72},

    # === 休闲/自然类（8条） ===
    {"query": "贵阳附近有哪些可以爬山的地方？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "推荐几个贵阳可以露营的地方", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "贵阳有没有适合跑步的绿道或公园？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "想带小孩去贵阳的动物园或者科技馆", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "贵阳哪里可以泡温泉？", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "贵阳周边有哪些古镇值得去？", "user_lat": 26.58, "user_lng": 106.72},
    {"query": "推荐贵阳几个免费的景点", "user_lat": 26.65, "user_lng": 106.63},
    {"query": "贵阳哪里可以看到漂亮的日落？", "user_lat": 26.58, "user_lng": 106.72},
]


async def main():
    logger.info("=" * 60)
    logger.info("  📊 爽爽贵阳 · RAGAS 评测流水线")
    logger.info(f"  测试 Query 数: {len(TEST_QUERIES)}")
    logger.info("=" * 60)

    # 初始化评测流水线（不连真实服务，仅做语义/结构评测）
    pipeline = RAGASEvaluationPipeline()

    # 运行评测
    report = await pipeline.run(TEST_QUERIES, save_report=True)

    logger.info("\n✅ 评测完成！")
    logger.info(f"综合得分: {report.overall_score:.2%}")

    # 输出详细的子维度得分
    if report.timeliness.total_samples > 0:
        t = report.timeliness
        logger.info(f"时效性准确率: {t.accuracy:.2%}")
        logger.info(f"  ├ 人流预测: {t.crowd_accuracy:.2%}")
        logger.info(f"  └ 活动预测: {t.activity_accuracy:.2%}")


if __name__ == "__main__":
    asyncio.run(main())
