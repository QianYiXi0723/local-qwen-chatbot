"""独立的辩论查看页。原聊天服务仍然使用 5000 端口。"""

import json
import re
import sys
import webbrowser
from pathlib import Path
from secrets import token_hex
from queue import Queue
from threading import Thread

import requests
from flask import Flask, Response, jsonify, redirect, render_template, request, url_for, send_from_directory

from debate.cloud import cloud_options
from debate.engine import check_topic, run_debate
from debate.rules import compare_answers
from debate.qwen import available_models
from debate.survey import prepare
from demo_debate import TOPIC, ask_demo
from run_qwen import RESULTS, run_live, save_report


# 多模型版使用独立端口，旧窗口无需关闭。
PORT = 5002 if "--multi" in sys.argv else 5001
if "--workbench" in sys.argv:
    PORT = 5003
ORIGIN = f"http://127.0.0.1:{PORT}"
app = Flask(__name__, static_folder="debate_ui", static_url_path="/assets")
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["MAX_CONTENT_LENGTH"] = 16000
app.json.sort_keys = False  # 历史页的选项顺序与直播一致
FRONT = Path(__file__).resolve().parent / "front" / "qwen-frontend"
pending = {}  # 保留问卷用量，开始辩论时按编号取回一次


@app.get("/experiments")
def experiment_dashboard():
    # 只提供已经整理好的静态报告，不开放整个实验目录。
    folder = FRONT.parents[1] / "experiments" / "comparison" / "defense30"
    return send_from_directory(folder, "答辩看板.html")


@app.get("/front/")
@app.get("/front/<filename>")
def frontend(filename="index.html"):
    return send_from_directory(FRONT, filename)


@app.post("/api/chat")
def chat():
    """普通对话沿用原来的 5000 服务，不进入问卷。"""
    request.max_content_length = 1024 * 1024
    if not request.is_json or request.headers.get("Origin") not in (None, ORIGIN):
        return jsonify(error="请从本机页面提交。"), 403
    try:
        response = requests.post("http://127.0.0.1:5000/api/chat", json=request.get_json(), timeout=150)
        return Response(response.content, status=response.status_code, mimetype="application/json")
    except requests.RequestException:
        return jsonify(error="请检查本机聊天服务。"), 503


@app.post("/prepare")
def questionnaire():
    if request.headers.get("Origin") not in (None, ORIGIN):
        return jsonify(error="请从本机页面提交。"), 403
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("question"), str):
        return jsonify(error="请输入问题。"), 400
    question = data["question"].strip()
    model = data.get("model")
    if not 1 <= len(question) <= 500:
        return jsonify(error="问题应为 1 到 500 字。"), 400
    try:
        if model not in available_models():
            return jsonify(error="模型不可用，请重新选择。"), 400
    except requests.RequestException:
        return jsonify(error="无法连接本地 Qwen。"), 503
    survey, record = prepare(question, model)
    key = token_hex(16)
    if len(pending) >= 64:
        pending.pop(next(iter(pending)), None)
    pending[key] = record
    return jsonify(**survey, survey_id=key, warning=record.get("error"))


@app.post("/suggest")
def suggest():
    """只在用户要求或问卷缺选项时，再请本地千问拟选项。"""
    if request.headers.get("Origin") not in (None, ORIGIN):
        return jsonify(error="请从本机页面提交。"), 403
    data = request.get_json(silent=True)
    key = data.get("survey_id") if isinstance(data, dict) else None
    record = pending.get(key) if isinstance(key, str) else None
    if not record:
        return jsonify(error="问卷已失效，请重新发送问题。"), 400
    question = record["input"]["question"]
    extra = " ".join(str(data.get(k, ""))[:500] for k in ("constraints", "note", "existing"))
    survey, attempt = prepare(question + " 补充材料：" + extra +
                              " 请拟定两种可以直接投票的不同做法，写入 options。", record["model"])
    attempt["stage"] = "拟定选项"
    record.setdefault("suggestions", []).append(attempt)
    options = [x for x in survey["options"] if x != "弃权" and "," not in x and "，" not in x]
    if len(options) < 2:
        return jsonify(error="暂时没能拟出两项。可以补充用途后再点「帮我拟选项」。"), 422
    return jsonify(options=options[:4])


def split_items(text):
    """允许用中文或英文逗号分开多个选项。"""
    items = []
    for item in text.replace("，", ",").split(","):
        if item.strip():
            items.append(item.strip())
    return items


def token_count(records, field):
    total = 0
    for record in records:
        usage = record.get("usage")
        if not usage or not isinstance(usage.get(field), int):
            return "未知"
        total += usage[field]
    return total


def page_data(report):
    """整场结束后才发送票数，模型的原始请求留在本地。"""
    records = report.get("requests", [])
    result = report.get("result")
    # 旧记录没有保存邀请过程。用当时的初答按相同规则复算，不改原文件。
    if result and "invitations" not in result:
        result = result.copy()
        result["invitations"] = compare_answers(result["initial"])
        result["reconstructed"] = True
    return {
        "topic": report["topic"], "model": report.get("model"), "mock": report["mock"],
        "seconds": report.get("seconds"), "error": report.get("error"),
        "participants": report.get("participants"),
        "result": result,
        "request_count": len(records),
        "input_tokens": token_count(records, "prompt_tokens"),
        "output_tokens": token_count(records, "completion_tokens"),
    }


@app.get("/")
def index():
    # 只读取本机结果目录里实际存在的记录，不接受任意文件路径。
    files = sorted(RESULTS.glob("qwen-*.json"), reverse=True)
    history = {}
    saved = {}
    for path in files:
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            history[path.stem] = report["topic"]["question"]
            saved[path.stem] = report
        except (OSError, ValueError, KeyError, TypeError):
            continue
    selected = request.args.get("id")
    if not selected:
        selected = next(iter(history), "new")

    report = saved.get(selected)
    if selected == "demo":
        report = {"mock": True, "topic": TOPIC, "result": run_debate(TOPIC, "ABC", ask_demo)}

    data = page_data(report) if report else None
    return render_template("debate.html", report=data, history=history, selected=selected)


@app.delete("/history/<record_id>")
def delete_history(record_id):
    """只移动一份工作台报告，保留可恢复的本地副本。"""
    if request.headers.get("Origin") != ORIGIN:
        return jsonify(error="请从本机工作台删除。"), 403
    if not re.fullmatch(r"qwen-[0-9]{8}-[0-9]{6}-[0-9]{6}", record_id):
        return jsonify(error="记录编号无效。"), 400
    source = RESULTS / (record_id + ".json")
    trash = RESULTS / ".trash"
    if not source.is_file() or source.is_symlink():
        return jsonify(error="记录已不存在，刷新后可更新列表。"), 404
    try:
        trash.mkdir(exist_ok=True)
        if trash.resolve().parent != RESULTS.resolve() or trash.is_symlink():
            return jsonify(error="回收目录不可用。"), 409
        source.rename(trash / source.name)
    except OSError:
        return jsonify(error="移动记录失败，请检查文件是否被占用。"), 409
    return jsonify(deleted=record_id)


@app.get("/models")
def models():
    try:
        return jsonify(models=available_models(), cloud=cloud_options())
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return jsonify(error="无法连接本机模型，请启动 Qwen 后重试。"), 503


def stream_events(topic, model, survey=None, participants=None):
    """每场使用独立队列。工作线程执行辩论，网页逐行读取公开进度。"""
    events = Queue()

    def work():
        try:
            report = run_live(topic, model, events.put, participants=participants)
            if survey:
                preparation = [survey, *survey.pop("suggestions", [])]
                report["requests"][:0] = preparation
                report["seconds"] = round(report["seconds"] + sum(item["seconds"] for item in preparation), 2)
            path = save_report(report)
            events.put({"type": "finish", "id": path.stem, "report": page_data(report)})
        except Exception:
            app.logger.exception("辩论运行或保存失败")
            events.put({"type": "error", "message": "运行或保存失败，请检查模型和启动窗口。"})

    Thread(target=work, daemon=True).start()
    while True:
        event = events.get()
        yield json.dumps(event, ensure_ascii=False) + "\n"
        if event["type"] in ["finish", "error"]:
            break


@app.post("/stream")
def stream():
    if request.headers.get("Origin") not in (None, ORIGIN):
        return jsonify(error="请从本机辩论页面提交。"), 403
    data = request.get_json(silent=True)
    try:
        workbench = isinstance(data, dict) and data.get("workbench") is True
        if workbench:
            data = {k: v for k, v in data.items() if k not in ("sources", "search_status", "proposals")}
        topic = check_topic(data, workbench=workbench)
        model = data.get("model")
        local = available_models()
        if model not in local:
            return jsonify(error="模型不可用，请重新选择。"), 400
        participants = data.get("participants", {person: model for person in "ABC"})
        if (not isinstance(participants, dict) or not 2 <= len(participants) <= 6
                or set(participants) != set("ABCDEF"[:len(participants)])):
            return jsonify(error="请选择 2 到 6 位参与者。"), 400
        participants = dict(sorted(participants.items()))
        cloud = cloud_options()
        for choice in participants.values():
            if not isinstance(choice, str) or (choice not in local and not cloud.get(choice)):
                return jsonify(error="参与模型不可用，请检查密钥或 Codex 安装。"), 400
            if choice in cloud and data.get("allow_cloud") is not True:
                return jsonify(error="请确认本轮允许使用云端模型。"), 400
    except requests.RequestException:
        return jsonify(error="连接模型失败，请检查本机 8080 端口。"), 503
    except ValueError as error:
        return jsonify(error=str(error)), 400
    survey = None
    if "survey_id" in data:
        key = data["survey_id"]
        survey = pending.pop(key, None) if isinstance(key, str) else None
        if not survey or survey["model"] != model or survey["input"]["question"] != topic["question"]:
            return jsonify(error="问卷已使用或已失效，请重新发起。"), 400
    return Response(stream_events(topic, model, survey, participants), mimetype="application/x-ndjson",
                    headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.post("/run")
def start():
    if request.headers.get("Origin") not in (None, ORIGIN):
        return "请从本机辩论页面提交。", 403
    topic = {
        "question": request.form["question"].strip(),
        "options": split_items(request.form["options"]),
        "constraints": split_items(request.form["constraints"]),
        "focus": split_items(request.form["focus"]),
    }
    report = run_live(topic)
    file = save_report(report)
    # 刷新结果页只会读记录，不会重复调用模型。
    return redirect(url_for("index", id=file.stem))


if __name__ == "__main__":
    # 先绑定端口再打开网页，避免浏览器抢在服务启动之前访问。
    from werkzeug.serving import make_server
    import os
    from getpass import getpass
    import requests

    url = ORIGIN + "/"
    if "--front" in sys.argv:
        url += "front/#debate"
    try:
        page = requests.get(url, timeout=3)
        if page.ok and ("圆桌辩论" in page.text or "features.js" in page.text):
            if "--multi" in sys.argv:
                print("多模型版已运行。如需更换密钥，请关闭原多模型窗口再启动。")
                if "--no-browser" not in sys.argv:
                    webbrowser.open(url)
                sys.exit(0)
            if "--no-browser" not in sys.argv:
                webbrowser.open(url)
            sys.exit(0)
    except requests.RequestException:
        pass
    if "--multi" in sys.argv and not os.environ.get("DEEPSEEK_API_KEY"):
        # 复用当前 Windows 用户已配置的加密密钥，绝不写入网页或实验记录。
        key = ""
        keyfile = Path(os.environ.get("LOCALAPPDATA", ".")) / "QwenReviewExperiment/deepseek.dpapi"
        if keyfile.is_file() and os.name == "nt":
            import subprocess
            try:
                script = """Add-Type -AssemblyName System.Security
$f = Join-Path $env:LOCALAPPDATA 'QwenReviewExperiment/DeepSeek.dpapi'
$bytes = [Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($f),$null,'CurrentUser')
[Console]::Write([Text.Encoding]::UTF8.GetString($bytes))"""
                key = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive",
                                               "-Command", script], stderr=subprocess.DEVNULL,
                                              timeout=10, encoding="utf8").strip()
            except (OSError, subprocess.SubprocessError):
                pass
        if not key and "--background" not in sys.argv:
            key = getpass("输入 DeepSeek API Key（不回显，直接回车跳过）：").strip()
        if key:
            os.environ["DEEPSEEK_API_KEY"] = key
    server = make_server("127.0.0.1", PORT, app, threaded=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    server.serve_forever()
