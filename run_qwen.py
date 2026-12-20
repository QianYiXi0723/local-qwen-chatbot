"""第二版，用本地 Qwen 的三次独立初答开始一次辩论。"""

import json
import time
from datetime import datetime
from pathlib import Path

import requests

from debate.cloud import DEEPSEEK
from debate.engine import run_debate
from debate.qwen import INITIAL_FORMAT, MODEL, ask_model


# 换题时改这四行。这里没有预设任何人的答案。
TOPIC = {
    "question": "教室没有外网，期末演示选本地版还是云端版？",
    "constraints": ["教室没有外网"],
    "focus": ["网络"],
    "options": ["本地版", "云端版"],
}


def run_live(topic, model=MODEL, on_step=None, *, participants=None, all_speak=False, initial_answers=None):
    records = []
    start = time.monotonic()

    # 开始后固定每人的模型。即使调用失败，也不换人代投。
    if participants is None:
        participants = {person: model for person in "ABC"}

    def ask_participant(person, stage, data):
        print(f"{stage} · {person} 正在回答……", flush=True)
        selected = participants[person]
        record = {"person": person, "model": selected, "stage": stage, "input": data}
        task = "全员交流" if all_speak and stage == "交流" else stage
        records.append(record)
        begin = time.monotonic()
        try:
            if on_step:
                on_step({"type": "start", "person": person, "stage": stage})

                def preview(point):
                    on_step({"type": "text", "person": person, "stage": stage, "point": point})

                response = ask_model(person, task, data, selected, preview)
            else:
                response = ask_model(person, task, data, selected)
            record["usage"] = response.get("usage")
            content = response["choices"][0]["message"]["content"]
            record["reply"] = content
            return json.loads(content)
        except requests.Timeout:
            record["error"] = "模型超时"
            raise TimeoutError()
        except requests.RequestException as error:
            status = error.response.status_code if error.response is not None else "连接失败"
            message = f"{selected} 请求失败（{status}）"
            record["error"] = message if selected == DEEPSEEK else str(error)
            raise ConnectionError(message)
        except (ConnectionError, TimeoutError) as error:
            record["error"] = str(error) or "模型超时"
            raise
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            record["error"] = "没有收到可读的 JSON 回答"
            raise ValueError(record["error"])
        finally:
            record["seconds"] = round(time.monotonic() - begin, 2)

    report = {"model": model, "participants": participants, "mock": False, "topic": topic, "requests": records}
    # 升级后可从报告区分初答提示版本。实际输出顺序以原始 reply 为准。
    report["initial_fields"] = list(json.loads(INITIAL_FORMAT))
    try:
        report["result"] = run_debate(topic, list(participants), ask_participant, on_step,
                                      all_speak=all_speak, initial_answers=initial_answers)
    except ValueError as error:
        report["error"] = str(error)
    report["seconds"] = round(time.monotonic() - start, 2)
    return report


def show_result(result):
    print("\n第一步 · 独立回答")
    for person, answer in result["initial"].items():
        print(person, answer.get("vote", "缺失"), answer.get("point", answer.get("error")))
    print("初票", result["before"]["scores"], result["before"]["status"])

    print("\n第二步 · 交流")
    for person, action in result["actions"].items():
        print(person, action["action"], action.get("point", action.get("error", "")))
        if "detail" in action:
            print("  ", action["detail"])

    print("\n第三步 · 独立复投")
    for person, answer in result["final"].items():
        old_vote = result["initial"][person].get("vote", "缺失")
        new_vote = answer.get("vote", "缺失")
        print(person, old_vote, "→", new_vote, answer.get("reason", answer.get("error")))
    print("复票", result["after"]["scores"], result["after"]["status"])
    print("实际请求", result["calls"])


RESULTS = Path(__file__).resolve().parents[1] / "experiments" / "results"


def save_report(report):
    # 存在仓库外，避免把私有选票和原始回答放到网页目录。
    RESULTS.mkdir(parents=True, exist_ok=True)
    filename = datetime.now().strftime("qwen-%Y%m%d-%H%M%S-%f.json")
    path = RESULTS / filename
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    print("本机 Qwen3-8B · 同一模型，三个独立参与者")
    print(TOPIC["question"])
    report = run_live(TOPIC)
    print("记录已保存到", save_report(report))
    if "error" in report:
        print(report["error"], "请检查模型是否已启动，或查看记录里的错误。")
        raise SystemExit(1)
    show_result(report["result"])
    print("共用时", report["seconds"], "秒")
