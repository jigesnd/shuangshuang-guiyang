"""
爽爽贵阳 · Gradio 前端
Python 原生 Web 界面，无需 Node.js，直接可用

启动: python frontend/gradio_app.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import gradio as gr
import requests

API_BASE = "http://localhost:8000/api/v1"


def chat(message, history):
    """调用后端 /chat 接口 (Gradio 6 compatible)"""
    if not message.strip():
        yield "请说点什么吧~"
        return

    # Build conversation context from history
    history_text = ""
    if history:
        recent = history[-6:]  # last 3 turns
        for h in recent:
            role = "用户" if h.get("role") == "user" else "爽爽"
            content = h.get("content", "")[:200]
            history_text += f"{role}: {content}\n"

    try:
        resp = requests.post(
            f"{API_BASE}/chat",
            json={
                "query": message,
                "user_lat": 26.586,
                "user_lng": 106.714,
            },
            timeout=90,
        )
        if resp.status_code == 200:
            data = resp.json()
            answer = data["answer"]
            info = (
                f"\n\n> 检索 {data['retrieved_count']} 条 · "
                f"{data['retrieval_time_ms']}ms · "
                f"{data.get('realtime_note', '')}"
            )
            yield answer + info
        else:
            yield f"服务异常 ({resp.status_code})，请确认后端已启动"
    except requests.exceptions.ConnectionError:
        yield "无法连接后端，请在终端运行: `uvicorn api.main:app --port 8000`"
    except Exception as e:
        yield f"出错: {e}"


def get_trends():
    """获取实时舆情"""
    try:
        resp = requests.get(f"{API_BASE}/trends?limit=10", timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            trends = data.get("trends", [])
            if not trends:
                return "暂无实时舆情数据"
            lines = ["### 📊 实时舆情\n"]
            for t in trends:
                emoji = "🧣" if "weibo" in t.get("source", "") else "🎵" if "douyin" in t.get("source", "") else "🔥"
                lines.append(
                    f"- {emoji} **{t['title'][:40]}** "
                    f"(热度: {t['heat_score']:.2f})"
                )
                if t.get("keywords"):
                    lines.append(f"  标签: {', '.join(t['keywords'][:3])}")
            return "\n".join(lines)
        return "舆情数据获取中..."
    except Exception:
        return "舆情服务暂不可用"


def get_health():
    """获取服务状态"""
    try:
        resp = requests.get("http://localhost:8000/health", timeout=5)
        data = resp.json()
        return (
            f"### ⚙️ 系统状态\n"
            f"- 🗄️ 知识库: **{data['knowledge_base_count']}** 条 POI\n"
            f"- 🧠 模型: **{data['llm_model']}**\n"
            f"- 📦 向量库: **{data['vector_db']}**\n"
            f"- ⏱ 运行时间: **{data['uptime_seconds']:.0f}** 秒"
        )
    except Exception:
        return "后端未启动"


# ==================== Gradio 界面 ====================

css = """
.gradio-container { max-width: 1000px !important; margin: auto !important; }
footer { display: none !important; }
"""

with gr.Blocks(title="爽爽贵阳 · 实时文旅助手") as demo:
    gr.Markdown(
        """
        # 🏙️ 爽爽贵阳 · 实时文旅助手
        > 让大模型不仅知道"哪里好玩"，更知道**"现在哪里人少、哪里有活动"**
        """
    )

    with gr.Row():
        with gr.Column(scale=3):
            chatbot = gr.Chatbot(label="对话", height=480)
            msg = gr.Textbox(
                label="输入",
                placeholder='试试："推荐一个凉快人少的地方" / "帮我规划半天行程"',
                lines=2,
            )
            with gr.Row():
                send_btn = gr.Button("📤 发送", variant="primary")
                clear_btn = gr.Button("🗑️ 清空")

        with gr.Column(scale=1):
            health_display = gr.Markdown("加载中...")
            trend_display = gr.Markdown("加载中...")

    # 示例问题
    gr.Examples(
        examples=[
            "推荐一个贵阳凉快人少的地方",
            "帮我规划一个贵阳半日游，重点避暑",
            "最近贵阳有什么好玩的活动",
            "贵阳哪家肠旺面最正宗",
            "现在甲秀楼人多吗",
            "带老人和小孩，贵阳半天怎么安排",
            "预算100块在贵阳能吃啥",
        ],
        inputs=msg,
    )

    # 事件绑定
    send_btn.click(
        fn=chat,
        inputs=[msg, chatbot],
        outputs=chatbot,
    ).then(fn=lambda: "", outputs=msg)

    msg.submit(
        fn=chat,
        inputs=[msg, chatbot],
        outputs=chatbot,
    ).then(fn=lambda: "", outputs=msg)

    clear_btn.click(
        fn=lambda: ([], ""),
        outputs=[chatbot, msg],
    )

    # 页面加载时刷新状态
    demo.load(fn=get_health, outputs=health_display)
    demo.load(fn=get_trends, outputs=trend_display)


if __name__ == "__main__":
    import sys, io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

    print()
    print("=" * 50)
    print("  Shuangshuang Guiyang · Realtime Travel Assistant")
    print("  Gradio frontend starting...")
    print("=" * 50)

    # Check backend
    try:
        r = requests.get("http://localhost:8000/health", timeout=3)
        kb = r.json().get("knowledge_base_count", 0)
        print(f"  [OK] Backend connected ({kb} POI)")
    except Exception:
        print("  [WARN] Backend not running. Start with:")
        print("     uvicorn api.main:app --port 8000")
        print()

    demo.launch(
        server_name="127.0.0.1",
        server_port=7860,
        share=False,
        inbrowser=False,
        theme=gr.themes.Soft(primary_hue="blue"),
        css=css,
    )
