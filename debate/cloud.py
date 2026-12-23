"""云端参与者。只处理本次提问，不复用上一位的会话。"""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

DEEPSEEK = "deepseek-flash"
CODEX = "codex:gpt-6.1-sol"
DSH = "deepseek-cli"


def codex_command():
    executable = shutil.which("codex")
    if executable or os.name != "nt":
        return executable
    # 从资源管理器启动时，PATH 可能不包含桌面版的版本目录。
    local = os.environ.get("LOCALAPPDATA")
    if local:
        folder = Path(local) / "OpenAI/Codex/bin"
        candidates = [path for path in folder.glob("*/codex.exe") if path.is_file()]
        if candidates:
            return str(max(candidates, key=lambda path: path.stat().st_mtime))
    return None


def codex_options():
    """只从本机账号目录列出版本，不接受网页传入任意命令。"""
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    installed = bool(codex_command())
    options = {}
    try:
        cache = json.loads((home / "models_cache.json").read_text(encoding="utf8"))
        for entry in cache["models"]:
            slug = entry["slug"]
            version = slug.split("-")[1] if slug.startswith("gpt-") else ""
            if version in ("6.3", "6.2", "6.1", "6", "5.6"):
                options["codex:" + slug] = installed and entry.get("visibility") == "list"
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return options or {CODEX: installed}



def cloud_options():
    return {
        DEEPSEEK: bool(os.environ.get("DEEPSEEK_API_KEY", "").strip()),
        DSH: bool(dsh_command() and os.environ.get("DEEPSEEK_API_KEY", "").strip()),
        **codex_options(),
    }


def ask_codex(instruction, question, model=CODEX):
    if not codex_options().get(model):
        raise ConnectionError("此 Codex 版本未在本机启用")
    # 独立临时目录，关闭命令和应用工具。不要把 DeepSeek 密钥传给子进程。
    env = os.environ.copy()
    env.pop("DEEPSEEK_API_KEY", None)
    command = [
        codex_command(), "exec", "--model", model.split(":")[1], "--json",
        "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
        "--sandbox", "read-only", "--disable", "shell_tool", "--disable", "apps",
        "--disable", "multi_agent", "-",
    ]
    prompt = instruction + "\n只输出纯 JSON，不要 Markdown，不调用工具。以下是数据：\n" + question
    try:
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(command, cwd=folder, env=env, input=prompt,
                                    encoding="utf-8", capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        raise TimeoutError()
    except OSError:
        raise ConnectionError("无法启动 Codex，请检查安装")
    if result.returncode:
        raise ConnectionError("Codex 调用失败，请检查登录、模型权限和额度")

    content = ""
    usage = None
    for line in result.stdout.splitlines():
        event = json.loads(line)
        item = event.get("item", {})
        if event["type"] == "item.completed" and item.get("type") == "agent_message":
            content = item["text"]
        if event["type"] == "turn.completed" and event.get("usage"):
            counts = event["usage"]
            usage = {"prompt_tokens": counts.get("input_tokens"),
                     "completion_tokens": counts.get("output_tokens")}
    return {"choices": [{"message": {"content": content}}], "usage": usage}


def dsh_command():
    # Windows 桌面版自带 Node 和命令行入口，不需要全局安装。
    node = Path.home() / ".dsh/dsh-runtimes/dsh-next-primary-runtime/dependencies/node/bin/node.exe"
    cli = Path(os.environ.get("LOCALAPPDATA", ".")) / "Programs/DSH NEXT/resources/app/node_modules/@deepseek-ai/dsh/lib/bin.js"
    if node.is_file() and cli.is_file():
        return [str(node), str(cli)]
    return ["dsh"] if shutil.which("dsh") else []


def ask_dsh(instruction, question):
    command = dsh_command()
    if not command:
        raise ConnectionError("找不到 DeepSeek CLI")
    patch = Path(__file__).with_name("dsh-no-tools.yml").resolve()
    command += ["headless", "--patch", str(patch), "--permission-mode", "workspace-write",
                "--approval-policy", "never", "--json", "-"]
    prompt = instruction + "\n只输出纯 JSON，不调用工具。以下是数据：\n" + question
    env = os.environ.copy()
    env.pop("OPENAI_API_KEY", None)
    try:
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(command, cwd=folder, env=env, input=prompt,
                                    encoding="utf-8", capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        raise TimeoutError()
    except OSError:
        raise ConnectionError("DeepSeek CLI 启动失败")
    if result.returncode:
        raise ConnectionError("DeepSeek CLI 请求失败，请检查版本、密钥和额度")
    steps = []
    content = ""
    for line in result.stdout.splitlines():
        event = json.loads(line)
        if event.get("phase") == "step_end":
            steps.append(event.get("usage"))
        if event.get("type") == "final":
            content = event.get("text", "")
    usage = None
    if steps and all(steps):
        usage = {"prompt_tokens": sum(s["inputTokens"] + s.get("cacheReadTokens", 0)
                                      + s.get("cacheWriteTokens", 0) for s in steps),
                 "completion_tokens": sum(s["outputTokens"] for s in steps)}
    return {"choices": [{"message": {"content": content}}], "usage": usage}
