"""Generate a public URL for demo using Gradio share"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

import gradio as gr
import requests

API = "http://localhost:8000/api/v1"

def chat_fn(message, history):
    if not message.strip():
        yield "Please enter a message"
        return
    try:
        r = requests.post(f"{API}/chat", json={
            "query": message, "user_lat": 26.586, "user_lng": 106.714
        }, timeout=90)
        if r.status_code == 200:
            d = r.json()
            yield d["answer"] + f"\n\n> {d['retrieved_count']} docs, {d['retrieval_time_ms']}ms"
        else:
            yield f"Backend error: {r.status_code}"
    except Exception as e:
        yield f"Cannot connect: {e}"

with gr.Blocks(title="Shuangshuang Guiyang") as demo:
    gr.Markdown("# Shuangshuang Guiyang · Travel Assistant")
    gr.Chatbot(label="Chat", height=500, type="messages")
    msg = gr.Textbox(label="Ask anything about Guiyang travel...")
    msg.submit(chat_fn, [msg, gr.Chatbot()], gr.Chatbot()).then(lambda: "", None, msg)

print("Generating public URL...")
demo.launch(
    server_name="127.0.0.1", server_port=7860,
    share=True, show_error=True,
)
