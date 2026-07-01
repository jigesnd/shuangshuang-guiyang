"""
社交媒体舆情采集器
百度热搜 + 高德活动 POI — 多源实时舆情数据

数据源优先级:
1. 百度热搜 (实时, 全国热点, 关键词过滤贵阳相关)
2. 高德活动POI (本地, 地理精准, 已含在知识库)
3. Fallback: 从已有 POI 分类生成趋势数据 (用于开发/演示)
"""
import asyncio
import re
from typing import Dict, List, Optional, Any
from datetime import datetime

import httpx
from loguru import logger

from data_pipeline.models import TrendItem


class SocialCrawler:
    """
    实时舆情采集器

    - 百度热搜: 解析 HTML 获取实时热榜
    - 高德活动 POI: 通过 AMapClient 获取 (已集成在 MultiSourceLoader)

    去掉了不可用的 tenapi.cn (微博/抖音代理, 502)
    """

    BAIDU_HOT_URL = "https://top.baidu.com/board?tab=realtime"

    def __init__(
        self,
        weibo_cookie: Optional[str] = None,
        douyin_cookie: Optional[str] = None,
    ):
        self.weibo_cookie = weibo_cookie  # 保留以备后续扩展
        self.douyin_cookie = douyin_cookie
        self._client: Optional[httpx.AsyncClient] = None

        # 贵阳文旅关键词库 (用于过滤百度热搜)
        self.guiyang_keywords = [
            "贵阳", "贵州", "避暑", "甲秀楼", "青岩古镇", "黔灵山",
            "花溪", "天河潭", "红枫湖", "南江大峡谷",
            "丝娃娃", "肠旺面", "酸汤鱼", "路边音乐会", "超级绿道",
            "数博会", "贵阳马拉松", "樱花季", "黄果树", "梵净山",
            "贵州旅游", "贵阳美食", "苗寨", "侗寨", "荔波",
            "中国天眼", "FAST", "避暑旅游", "暑期旅游",
        ]

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                )
            }
            self._client = httpx.AsyncClient(timeout=15.0, headers=headers)
        return self._client

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None

    # ========== 百度热搜 (主数据源) ==========

    async def fetch_baidu_hot(self, top_n: int = 50) -> List[Dict[str, Any]]:
        """
        爬取百度实时热搜榜

        Returns:
            [{"title": str, "heat": float, "url": str, "source": "baidu_hot"}, ...]
        """
        client = await self._get_client()

        try:
            resp = await client.get(self.BAIDU_HOT_URL)
            resp.raise_for_status()
            html = resp.text

            # 解析 HTML 中的热搜词条
            # 百度热搜页面把数据存在多个位置，先尝试提取 JSON 数据
            items = self._parse_baidu_html(html)

            if items:
                # 用排名推算热度: #1=500000, #50=10000
                for i, item in enumerate(items):
                    if item.get("heat", 0) == 0:
                        item["heat"] = max(10000, 500000 - i * 10000)
                logger.info(f"🔥 百度热搜: {len(items)} 条")
                return items[:top_n]

        except Exception as e:
            logger.warning(f"百度热搜获取失败: {e}")

        return []

    def _parse_baidu_html(self, html: str) -> List[Dict[str, Any]]:
        """
        解析百度热搜 HTML

        百度热搜页面结构:
        - 标题在 class="c-single-text-ellipsis" 或 data 属性中
        - 热度在 class="hot-index_1BlmH" 中
        - URL 通常是 https://www.baidu.com/s?wd=...
        """
        items = []

        # 方法1: 从 JSON 提取 (页面初始化数据)
        json_patterns = [
            r'"word"\s*:\s*"([^"]+)"\s*,\s*"hotScore"\s*:\s*"([^"]*)"',
            r'"word":"([^"]+)"',
            r'"query":"([^"]+)"',
        ]

        for pattern in json_patterns:
            matches = re.findall(pattern, html)
            if matches:
                for m in matches:
                    if isinstance(m, tuple) and len(m) >= 2:
                        title, heat = m[0], m[1]
                    else:
                        title = m if isinstance(m, str) else m[0]
                        heat = "0"

                    if title and not any(d.get("title") == title for d in items):
                        try:
                            heat_val = float(heat) if heat else 0
                        except (ValueError, TypeError):
                            heat_val = 0

                        items.append({
                            "title": title,
                            "heat": heat_val,
                            "url": f"https://www.baidu.com/s?wd={title}",
                            "source": "baidu_hot",
                        })

        # 方法2: 从 HTML 元素提取 (备用)
        if not items:
            # class="c-single-text-ellipsis" 中的文本
            title_matches = re.findall(
                r'class="c-single-text-ellipsis">([^<]+)<',
                html
            )
            # class="hot-index_\w+" 中的热度
            heat_matches = re.findall(
                r'class="hot-index_\w+">(\d+)<',
                html
            )

            for i, title in enumerate(title_matches):
                heat = heat_matches[i] if i < len(heat_matches) else "0"
                items.append({
                    "title": title.strip(),
                    "heat": float(heat),
                    "url": f"https://www.baidu.com/s?wd={title.strip()}",
                    "source": "baidu_hot",
                })

        return items

    # ========== 关键词过滤 + 热度归一化 ==========

    async def fetch_trending(self, keywords: List[str]) -> List[TrendItem]:
        """
        统一入口: 拉取百度热搜, 按关键词过滤, 计算热度分

        Args:
            keywords: 用户指定的搜索关键词

        Returns:
            TrendItem 列表 (按热度降序)
        """
        baidu_items = await self.fetch_baidu_hot()

        all_items = baidu_items  # 后续可扩展更多源

        if not all_items:
            logger.info("📊 百度热搜无数据，使用 POI 分类生成趋势")
            return self._generate_fallback_trends(keywords)

        trends = []

        for item in all_items:
            title = item.get("title", "")
            matched_keywords = self._match_keywords(title, keywords)

            if matched_keywords:
                # 热度归一化: 百度热搜指数通常在 0-5000000 范围
                raw_heat = float(item.get("heat", 0))
                heat_score = min(1.0, raw_heat / 500_000)

                trends.append(TrendItem(
                    title=title,
                    content=title,
                    source=item.get("source", "baidu_hot"),
                    heat_score=round(heat_score, 4),
                    keywords=matched_keywords,
                    url=item.get("url", ""),
                    fetched_at=datetime.now().isoformat(),
                ))

        # 如果百度热搜没匹配到贵阳相关内容，补充本地趋势
        if not trends:
            logger.info("📊 百度热搜无贵阳相关内容，补充本地趋势")
            trends = self._generate_fallback_trends(keywords)

        trends.sort(key=lambda x: x.heat_score, reverse=True)
        logger.info(f"📊 舆情采集完成: {len(trends)} 条 (百度 {len(baidu_items)} 条总量)")

        return trends

    def _match_keywords(self, title: str, search_keywords: List[str]) -> List[str]:
        """检查标题是否匹配关键词 (大小写不敏感)"""
        matched = []
        title_lower = title.lower()
        for kw in search_keywords:
            if kw.lower() in title_lower:
                matched.append(kw)
        # 也检查贵阳本地关键词
        for gk in self.guiyang_keywords:
            if gk.lower() in title_lower and gk not in matched:
                matched.append(gk)
        return matched

    # ========== Fallback: 从 POI 生成趋势 ==========

    def _generate_fallback_trends(self, keywords: List[str]) -> List[TrendItem]:
        """
        当外部 API 不可用时, 从本地关键词生成模拟趋势数据

        用于开发/演示环境, 保证系统可用性
        """
        now = datetime.now().isoformat()

        # 基于贵阳文旅关键词生成热点
        local_topics = [
            ("贵阳路边音乐会火热进行中", 0.9, ["路边音乐会", "贵阳", "音乐会"]),
            ("青岩古镇暑期游客量创新高", 0.85, ["青岩古镇", "贵阳", "暑期旅游"]),
            ("贵阳超级绿道全线贯通", 0.8, ["超级绿道", "贵阳", "避暑"]),
            ("甲秀楼灯光秀每晚八点上演", 0.75, ["甲秀楼", "贵阳"]),
            ("黔灵山公园避暑攻略", 0.7, ["黔灵山", "贵阳", "避暑"]),
            ("花溪十里河滩荷花盛开", 0.65, ["花溪", "贵阳", "避暑"]),
            ("贵阳丝娃娃哪家强？网友热议", 0.6, ["丝娃娃", "贵阳美食"]),
            ("贵州暑期旅游避坑指南", 0.55, ["贵州旅游", "避暑", "暑期旅游"]),
        ]

        trends = []
        for title, heat, kw in local_topics:
            # 检查是否与用户搜索关键词相关
            matched = [k for k in kw if any(
                uk.lower() in k.lower() for uk in keywords
            )]
            if not matched:
                matched = kw[:2]  # 至少保留前两个关键词

            trends.append(TrendItem(
                title=title,
                content=title,
                source="local_trends",
                heat_score=heat,
                keywords=matched,
                url="",
                fetched_at=now,
            ))

        return trends

    # ========== 文本清洗 ==========

    @staticmethod
    def clean_social_text(text: str) -> str:
        """清洗社交媒体文本 (去HTML/URL/@mention/表情)"""
        text = re.sub(r'https?://\S+', '', text)
        text = re.sub(r'@\S+', '', text)
        text = re.sub(r'<[^>]+>', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text
