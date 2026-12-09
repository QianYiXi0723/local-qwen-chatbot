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
            "name": "convert_temperature",
            "description": "温度单位换算，支持 C(摄氏度)、F(华氏度)、K(开尔文)。",
            "parameters": {
                "type": "object",
                "properties": {
                    "value": {"type": "string", "description": "数值，如 100"},
                    "from_unit": {"type": "string", "description": "原单位 C/F/K"},
                    "to_unit": {"type": "string", "description": "目标单位 C/F/K"},
                },
                "required": ["value", "from_unit", "to_unit"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "convert_length",
            "description": "长度单位换算，支持 mm/cm/m/km/inch/ft（英寸/英尺）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "value": {"type": "string", "description": "数值，如 2"},
                    "from_unit": {"type": "string", "description": "原单位 mm/cm/m/km/inch/ft"},
                    "to_unit": {"type": "string", "description": "目标单位 mm/cm/m/km/inch/ft"},
                },
                "required": ["value", "from_unit", "to_unit"],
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
    {
        "type": "function",
        "function": {
            "name": "convert_weight",
            "description": "重量单位换算，支持 mg/g/kg/t/oz/lb（盎司/磅）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "value": {"type": "string", "description": "数值"},
                    "from_unit": {"type": "string", "description": "原单位 mg/g/kg/t/oz/lb"},
                    "to_unit": {"type": "string", "description": "目标单位 mg/g/kg/t/oz/lb"},
                },
                "required": ["value", "from_unit", "to_unit"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "convert_duration",
            "description": "时长单位换算，支持 s/min/h/day（秒/分/小时/天）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "value": {"type": "string", "description": "数值"},
                    "from_unit": {"type": "string", "description": "原单位 s/min/h/day"},
                    "to_unit": {"type": "string", "description": "目标单位 s/min/h/day"},
                },
                "required": ["value", "from_unit", "to_unit"],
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
    if name == "convert_temperature":
        try:
            v = float(arguments.get("value"))
        except (TypeError, ValueError):
            return "数值无效，请提供数字"
        src, dst = str(arguments.get("from_unit", "")).upper(), str(arguments.get("to_unit", "")).upper()
        # 先统一转成摄氏度
        if src == "C":
            c = v
        elif src == "F":
            c = (v - 32) * 5 / 9
        elif src == "K":
            c = v - 273.15
        else:
            return f"不支持的原单位：{src}（仅支持 C/F/K）"
        if dst == "C":
            out = c
        elif dst == "F":
            out = c * 9 / 5 + 32
        elif dst == "K":
            out = c + 273.15
        else:
            return f"不支持的目标单位：{dst}（仅支持 C/F/K）"
        return f"{v}{src} = {round(out, 2)}{dst}"
    if name == "convert_length":
        try:
            v = float(arguments.get("value"))
        except (TypeError, ValueError):
            return "数值无效，请提供数字"
        to_m = {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0,
                "inch": 0.0254, "ft": 0.3048}
        src = str(arguments.get("from_unit", "")).lower()
        dst = str(arguments.get("to_unit", "")).lower()
        if src not in to_m:
            return f"不支持的原单位：{src}（支持 mm/cm/m/km/inch/ft）"
        if dst not in to_m:
            return f"不支持的目标单位：{dst}（支持 mm/cm/m/km/inch/ft）"
        meters = v * to_m[src]
        return f"{v}{src} = {round(meters / to_m[dst], 4)}{dst}"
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
    if name == "convert_weight":
        try:
            v = float(arguments.get("value"))
        except (TypeError, ValueError):
            return "数值无效，请提供数字"
        to_kg = {"mg": 1e-6, "g": 0.001, "kg": 1.0, "t": 1000.0,
                 "oz": 0.0283495, "lb": 0.453592}
        src, dst = str(arguments.get("from_unit", "")).lower(), str(arguments.get("to_unit", "")).lower()
        if src not in to_kg:
            return f"不支持的原单位：{src}（支持 mg/g/kg/t/oz/lb）"
        if dst not in to_kg:
            return f"不支持的目标单位：{dst}（支持 mg/g/kg/t/oz/lb）"
        return f"{v}{src} = {round(v * to_kg[src] / to_kg[dst], 4)}{dst}"
    if name == "convert_duration":
        try:
            v = float(arguments.get("value"))
        except (TypeError, ValueError):
            return "数值无效，请提供数字"
        to_s = {"s": 1, "min": 60, "h": 3600, "day": 86400}
        src, dst = str(arguments.get("from_unit", "")).lower(), str(arguments.get("to_unit", "")).lower()
        if src not in to_s:
            return f"不支持的原单位：{src}（支持 s/min/h/day）"
        if dst not in to_s:
            return f"不支持的目标单位：{dst}（支持 s/min/h/day）"
        return f"{v}{src} = {round(v * to_s[src] / to_s[dst], 4)}{dst}"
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
