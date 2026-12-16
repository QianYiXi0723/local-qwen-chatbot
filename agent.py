"""智能体模式：工具调用循环（模型决定调工具 → 执行 → 结果喂回 → 再答）。

参考：Unsloth《Tool Calling Guide for Local LLMs》与 Microsoft 手动 agent loop 示例。
只提供只读/安全工具：当前时间、算术计算。不提供终端/exec 等危险能力。
"""

import json
import re
import secrets
import string
from datetime import datetime

import requests


# 工具定义（OpenAI 兼容 JSON Schema）。新增工具：加定义 + 在 run_tool 里加分支。
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "获取当前的日期和时间。",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "计算数学表达式，如 2+3*4。只支持数字与 + - * / ( ) . 空格。",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "要计算的算术表达式"}
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "count_chars",
            "description": "统计一段文本的字符数：总字符数、汉字数、非空格字符数。",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "要统计的文本"}
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "random_choice",
            "description": "从多个选项中随机选一个，帮用户做决定（真随机）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "options": {"type": "string", "description": "用逗号分隔的选项，如 苹果,香蕉,橘子"}
                },
                "required": ["options"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "random_password",
            "description": "生成随机密码，包含大小写字母和数字。",
            "parameters": {
                "type": "object",
                "properties": {
                    "length": {"type": "string", "description": "密码长度，8-64，默认 12"}
                },
                "required": [],
            },
        },
    },
]


def run_tool(name, arguments):
    """执行工具，返回字符串结果。未知工具或非法参数返回可读错误，不抛异常。"""
    if name == "get_current_time":
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if name == "calculate":
        expr = arguments.get("expression", "")
        # 白名单：只放行算术字符，杜绝 __import__/open 等注入；
        # 额外禁止 **（幂运算可生成超大整数导致 DoS）。
        if (not isinstance(expr, str)
                or not re.fullmatch(r"[0-9+\-*/().\s]+", expr or "")
                or "**" in expr):
            return "表达式含不支持的字符（仅允许数字和 + - * / ( ) .）"
        try:
            value = eval(expr, {"__builtins__": {}}, {})  # 受限 eval，已白名单校验
            return str(value)
        except Exception as exc:
            return f"计算失败：{exc}"
    if name == "count_chars":
        text = arguments.get("text")
        if not isinstance(text, str) or not text:
            return "未提供要统计的文本"
        total = len(text)
        han = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
        no_space = sum(1 for c in text if not c.isspace())
        return f"共 {total} 个字符（含空格），其中汉字 {han} 个，非空格字符 {no_space} 个。"
    if name == "random_choice":
        raw = str(arguments.get("options") or "")
        opts = [o.strip() for o in re.split(r"[,，、]", raw) if o.strip()]
        if len(opts) < 2:
            return "请至少提供两个选项（用逗号分隔）"
        return f"随机选择：{secrets.choice(opts)}（共 {len(opts)} 个选项）"
    if name == "random_password":
        try:
            n = int(arguments.get("length", 12))
        except (TypeError, ValueError):
            n = 12
        if n < 8 or n > 64:
            return "密码长度须在 8-64 范围内"
        alphabet = string.ascii_letters + string.digits
        # 保证至少一个字母、一个数字，其余随机
        chars = [secrets.choice(string.ascii_letters), secrets.choice(string.digits)]
        chars += [secrets.choice(alphabet) for _ in range(n - 2)]
        secrets.SystemRandom().shuffle(chars)
        return "".join(chars)
    return f"未知工具：{name}"


def _post(cfg, messages):
    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = "Bearer " + cfg["api_key"]
    body = {
        "model": cfg["model"],
        "messages": messages,
        "tools": TOOLS,
        "tool_choice": "auto",
    }
    try:
        resp = requests.post(url, json=body, headers=headers, timeout=120)
    except Exception as exc:
        raise RuntimeError(f"网络错误: {exc}") from exc
    if resp.status_code < 200 or resp.status_code >= 300:
        raise RuntimeError(f"上游返回 {resp.status_code}: {resp.text}")
    return resp.json()["choices"][0]["message"]


def agent_chat(cfg, messages, max_rounds=5):
    """工具调用循环；返回最终回答文本。最多 max_rounds 轮，防止死循环。"""
    msgs = [dict(m) for m in messages]
    if cfg.get("disable_thinking"):
        for msg in msgs:
            if msg["role"] == "user":
                msg["content"] = "/no_think\n" + (msg.get("content") or "")
                break
    for _ in range(max_rounds):
        msg = _post(cfg, msgs)
        calls = msg.get("tool_calls") or []
        if not calls:
            return msg.get("content") or ""
        msgs.append({
            "role": "assistant",
            "content": msg.get("content") or "",
            "tool_calls": calls,
        })
        for call in calls:
            fn = call.get("function", {})
            name = fn.get("name", "")
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except (ValueError, TypeError):
                args = {}
            result = run_tool(name, args)
            msgs.append({
                "role": "tool",
                "tool_call_id": call.get("id", ""),
                "name": name,
                "content": result,
            })
    return "（工具调用轮数超限，已停止）"
