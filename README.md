# 🏙️ 爽爽贵阳 · 实时文旅舆情与行程规划助手

> **一句话 Slogan：** 让大模型不仅知道"哪里好玩"，更知道"现在哪里人少、哪里有活动"。

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green.svg)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2+-orange.svg)](https://langchain.com/)
[![RAGAS](https://img.shields.io/badge/RAGAS-0.2+-purple.svg)](https://docs.ragas.io/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 🎯 项目背景

### 核心痛点（2026 暑期旅游场景）

| 痛点 | 具体表现 | 传统方案局限 |
|------|---------|-------------|
| **静态知识过时** | 训练数据里的甲秀楼是老样子，现实中刚修好"超级绿道" | LLM 只依赖训练数据，不知道最新动态 |
| **人流不可控** | 暑期高峰推荐青岩古镇 → 用户到了全是人 | 纯文本 RAG 不考虑实时人流 |
| **信息碎片化** | 微博热搜、抖音热榜、文旅局公告分散各处 | 缺乏统一的多源数据融合能力 |

### 解决方案

构建 **"数据感知 → 实时检索 → 动态规划 → 反馈优化"** 闭环系统：

```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│  Data In      │───▶│  Retrieval   │───▶│  Generation  │───▶│  Feedback    │
│  多源异构数据  │    │  时空混合检索 │    │  动态Prompt  │    │  RAGAS+反馈  │
└──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
```

---

## 🏗️ 系统架构

```
                         ┌─────────────────────────────┐
                         │     React 前端 Dashboard      │
                         │  舆情面板 │ 行程面板 │ 地图   │
                         └─────────────┬───────────────┘
                                       │ HTTP/SSE
                         ┌─────────────▼───────────────┐
                         │     FastAPI 服务层           │
                         │  /chat  /trends  /itinerary  │
                         └─────────────┬───────────────┘
                                       │
        ┌──────────────┬───────────────┼───────────────┬──────────────┐
        │              │               │               │              │
   ┌────▼────┐   ┌─────▼─────┐  ┌─────▼─────┐  ┌──────▼──────┐  ┌───▼───┐
   │ 高德POI  │   │ 微博/抖音  │  │  MCP      │  │  RAGFlow    │  │ LLM   │
   │ 文旅局   │   │ 实时热搜   │  │  Bridge   │  │  + ChromaDB │  │DeepSeek│
   │ 小红书   │   │           │  │  数据适配  │  │  向量检索    │  │Claude │
   └─────────┘   └───────────┘  └───────────┘  └─────────────┘  └───────┘
        │              │               │               │
        └──────────────┴───────────────┴───────────────┘
                        数据层 (Multi-Source Data Pipeline)
```

---

## 📂 项目结构

```
shuangshuang-guiyang/
├── config/                     # 配置管理
│   ├── __init__.py
│   └── settings.py             # Pydantic Settings 统一配置
│
├── data_pipeline/              # 数据采集与预处理
│   ├── __init__.py
│   ├── multi_source_loader.py  # 多源数据加载器（主入口）
│   ├── amap_client.py          # 高德地图 POI/天气/热力 API
│   ├── social_crawler.py       # 微博/抖音 舆情采集
│   └── knowledge_embedder.py   # 文本 → 向量 Embedding
│
├── retrieval/                  # 检索核心（⭐ 技术亮点）
│   ├── __init__.py
│   ├── geo_temporal_ranker.py  # 时空感知混合重排序
│   ├── vector_store.py         # ChromaDB/Milvus 向量库管理
│   └── hybrid_retriever.py     # 混合检索器（向量+关键词+时空）
│
├── mcp_bridge/                 # MCP 协议适配层（⭐ 技术亮点）
│   ├── __init__.py
│   ├── real_time_bridge.py     # 实时数据 → 标准化 Context
│   └── tools.py                # MCP Tool 定义与注册
│
├── generation/                 # 生成与 Prompt 工程
│   ├── __init__.py
│   ├── dynamic_prompt.py       # 动态 Prompt 模板引擎
│   └── llm_service.py          # LLM 调用封装（DeepSeek/Claude）
│
├── evaluation/                 # 评测闭环（⭐ 技术亮点）
│   ├── __init__.py
│   ├── ragas_pipeline.py       # RAGAS 自动化评测流水线
│   └── timeliness_metric.py    # 自定义"时效性准确率"指标
│
├── api/                        # Web 服务层
│   ├── __init__.py
│   ├── main.py                 # FastAPI 入口
│   ├── schemas.py              # Pydantic 数据模型
│   └── routes/
│       ├── __init__.py
│       ├── chat.py             # 对话接口（SSE 流式）
│       ├── trends.py           # 舆情查询接口
│       └── itinerary.py        # 行程规划接口
│
├── frontend/                   # React 前端
│   ├── package.json
│   ├── public/index.html
│   └── src/
│       ├── App.jsx
│       ├── index.js
│       └── components/
│           ├── Dashboard.jsx       # 主面板
│           ├── TrendPanel.jsx      # 实时舆情面板
│           ├── ItineraryPanel.jsx  # 行程推荐面板
│           ├── MapView.jsx         # 高德地图可视化
│           └── FeedbackButton.jsx  # 用户反馈组件
│
├── tests/                      # 测试
│   ├── __init__.py
│   ├── test_retrieval.py
│   ├── test_mcp_bridge.py
│   └── test_evaluation.py
│
├── scripts/                    # 运维脚本
│   ├── init_knowledge_base.py  # 初始化知识库
│   └── run_evaluation.py       # 批量运行评测
│
├── data/                       # 数据目录
│   ├── raw/                    # 原始数据
│   ├── processed/              # 处理后数据
│   └── vector_store/           # 向量持久化
│
├── .env.example                # 环境变量模板
├── .gitignore
├── requirements.txt
├── docker-compose.yml          # Docker 编排
└── README.md                   # 本文件
```

---

## 🚀 快速开始

### 1. 环境准备

```bash
# 克隆项目
git clone <repo-url>
cd shuangshuang-guiyang

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# .venv\Scripts\activate   # Windows

# 安装依赖
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env
# 编辑 .env 填入 API Key
```

### 2. 初始化知识库

```bash
python scripts/init_knowledge_base.py
```

### 3. 启动服务

```bash
# 启动后端 API
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

# 启动前端（新终端）
cd frontend && npm install && npm run dev
```

### 4. 使用 Docker 一键启动

```bash
docker-compose up -d
```

---

## 🔥 三大技术亮点

### 1. 时空感知的混合检索 (Geo-Temporal RAG)

```
传统 RAG:  query → Embedding → 向量相似度 TopK → 返回
本系统:    query → Embedding → 向量相似度 ①
                  ├→ GPS 距离加权 ②
                  ├→ 实时人流热度加权 ③
                  └→ BGE-Reranker ④ → 融合排序 → 返回
```

**核心代码：** `retrieval/geo_temporal_ranker.py`

```python
final_score = α × semantic_sim + β × (1 / distance) + γ × realtime_heat
```

### 2. MCP 实时舆情桥接 (MCP RealTime Bridge)

将微博/抖音的非结构化实时数据，通过 MCP 协议标准化为 RAG 可读取的 Context：

**核心代码：** `mcp_bridge/real_time_bridge.py`

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐
│ 微博热搜 API  │────▶│ MCP Bridge   │────▶│ RAG Context  │
│ 抖音热榜 API  │     │ 清洗/结构化   │     │ 标准文本格式   │
│ 高德交通 API  │     │              │     │              │
└─────────────┘     └──────────────┘     └──────────────┘
```

### 3. RAGAS 扩展"时效性准确率"

在标准 RAGAS 三维度（检索命中率、回答忠实度、答案相关性）基础上，新增第四维度：

**核心代码：** `evaluation/timeliness_metric.py`

| 指标 | 测量内容 | 反馈来源 |
|------|---------|---------|
| 检索命中率 | 检索到的文档是否相关 | 自动评测 |
| 回答忠实度 | 生成内容是否忠于检索文档 | 自动评测 |
| 答案相关性 | 回答是否满足用户需求 | 自动评测 |
| **⏱️ 时效性准确率** | **预测的人流/活动是否准确** | **用户显式+隐式反馈** |

---

## 🛠️ 技术栈

| 层级 | 技术 |
|------|------|
| **LLM** | DeepSeek / Claude API |
| **Agent 编排** | LangGraph |
| **RAG 引擎** | RAGFlow + ChromaDB |
| **Embedding** | BGE-large-zh-v1.5 |
| **Reranker** | BGE-Reranker-v2-m3 |
| **后端** | FastAPI + SSE 流式 |
| **前端** | React + 高德地图 JS API |
| **评测** | RAGAS + 自定义 Metric |
| **协议适配** | MCP (Model Context Protocol) |
| **缓存** | Redis |
| **部署** | Docker Compose |

---

## 📊 项目路线图

- [x] Phase 1: 项目骨架搭建 ← 当前阶段
- [ ] Phase 2: 数据管道 — 贵阳 POI 知识库 + 社交媒体爬虫
- [ ] Phase 3: 检索核心 — 时空加权重排序实现
- [ ] Phase 4: MCP Bridge — 实时数据标准化适配
- [ ] Phase 5: Prompt 工程 — 动态模板 + LLM 生成
- [ ] Phase 6: RAGAS 评测 — 自动化流水线 + 时效性指标
- [ ] Phase 7: 前端 Dashboard — React 双面板交互
- [ ] Phase 8: 容器化部署 — Docker Compose 一键启动

---

## 📄 License

MIT License

---

**Made with ❤️ in 贵阳**
