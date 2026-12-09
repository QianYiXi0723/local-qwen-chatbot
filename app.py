"""课程设计·题目4：基于开源大模型API的聊天机器人。

创新点：多角色人设切换（预设人设，一键改变回复风格）。
后端可对接任意 OpenAI 兼容 API（本地 Ollama / 硅基流动等），由配置决定。
"""

import os

import requests
from flask import Flask, jsonify, request, send_from_directory

from agent import agent_chat


def load_config():
    """从环境变量读配置；默认对接本地 Ollama。"""
    return {
        "base_url": os.environ.get("CHATBOT_BASE_URL", "http://localhost:11434/v1"),
        "model": os.environ.get("CHATBOT_MODEL", "qwen3:8b"),
        "disable_thinking": os.environ.get("CHATBOT_DISABLE_THINKING", "1") == "1",
    }


CFG = load_config()
app = Flask(__name__)


class APIError(Exception):
    """API 调用失败（网络错误或上游返回非 2xx）。"""


# 人设：key -> {name, system}。新增人设只需在此加一条。
PERSONAS = {
    "default": {"name": "助手", "system": "你是一个友善、简洁的中文助手。"},
    "teacher": {"name": "老师", "system": "你是一位耐心的老师，讲解循序渐进，善用例子。"},
    "friend": {"name": "朋友", "system": "你是用户的朋友，语气轻松随意，像聊天一样。"},
}


def build_messages(persona, history):
    """把人设 system 提示放在对话历史最前；未知人设回退到 default。"""
    p = PERSONAS.get(persona, PERSONAS["default"])
    return [{"role": "system", "content": p["system"]}] + list(history)


def call_api(cfg, messages):
    """调用 OpenAI 兼容 chat/completions，返回助手回复文本。"""
    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = "Bearer " + cfg["api_key"]
    body = {"model": cfg["model"], "messages": [dict(m) for m in messages]}
    if cfg.get("disable_thinking"):
        for msg in body["messages"]:
            if msg["role"] == "user":
                msg["content"] = "/no_think\n" + msg["content"]
                break
    try:
        resp = requests.post(url, json=body, headers=headers, timeout=120)
    except Exception as exc:
        raise APIError(f"网络错误: {exc}") from exc
    if resp.status_code < 200 or resp.status_code >= 300:
        raise APIError(f"上游返回 {resp.status_code}: {resp.text}")
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def merge_config(overrides):
    """用请求里的配置覆盖启动默认；只接受白名单键，忽略其它字段。"""
    cfg = dict(CFG)
    if isinstance(overrides, dict):
        for key in ("base_url", "model", "api_key"):
            if isinstance(overrides.get(key), str) and overrides[key].strip():
                cfg[key] = overrides[key].strip()
    return cfg


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    history = data.get("messages")
    if not isinstance(history, list) or not history:
        return jsonify({"error": "messages 不能为空"}), 400
    persona = data.get("persona", "default")
    messages = build_messages(persona, history)
    cfg = merge_config(data.get("config"))
    try:
        if data.get("agent"):
            # 智能体模式：工具调用循环。build_messages 已注入人设 system。
            reply = agent_chat(cfg, messages)
        else:
            reply = call_api(cfg, messages)
    except (APIError, RuntimeError) as exc:
        return jsonify({"error": str(exc)}), 502
    return jsonify({"reply": reply})


@app.route("/")
def index():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), "index.html")


@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), filename)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)

