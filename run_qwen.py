"""第二版，用本地 Qwen 的三次独立初答开始一次辩论。"""

import json
import re
import time
from datetime import datetime
from pathlib import Path

import requests

from debate.cloud import DEEPSEEK
from debate.engine import run_debate, check_answer, required_text
from debate.search import lookup, candidate_query, mentions_candidate
from debate.qwen import INITIAL_FORMAT, MODEL, ask_model


# 换题时改这四行。这里没有预设任何人的答案。
TOPIC = {
    "question": "教室没有外网，期末演示选本地版还是云端版？",
    "constraints": ["教室没有外网"],
    "focus": ["网络"],
    "options": ["本地版", "云端版"],
}


def proposal_conflict(topic, answer):
    """核对明确限定的商品类别，避免将耳塞加入头戴式候选。"""
    if not isinstance(answer, dict):
        return "提案格式无效"
    if answer.get("meets_constraints") is False:
        return "请换一个满足全部硬条件的具体候选"
    required = " ".join(topic["constraints"])
    if "头戴式" in required and "入耳式" not in required:
        name = str(answer.get("vote", "")) + " " + str(answer.get("lookup_name", ""))
        if re.search(r"earbuds?|in[- ]ear|入耳式|耳塞式|耳挂式|耳塞|\w+buds\b", name, re.I):
            return "仅允许头戴式耳机，重新选择一款包耳式头戴耳机的准确型号"
    return ""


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
            if on_step and stage not in ("提案", "检索词"):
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
        if topic.get("workbench") and topic.get("new_update"):
            try:
                plan = ask_participant(next(iter(participants)), "检索词", {
                    "question": topic["question"], "updates": topic["updates"],
                    "options": topic["options"], "previous": topic.get("previous", "")})
                query = plan.get("query") if isinstance(plan, dict) else None
                if isinstance(query, str) and query.strip():
                    topic["search_query"] = query.strip()[:160]
            except (ValueError, ConnectionError, TimeoutError):
                pass
        if topic.get("workbench") and topic.get("search_query"):
            topic["sources"], topic["search_status"] = lookup(topic["search_query"])
            if on_step:
                on_step({"type": "research", "status": topic["search_status"], "sources": topic["sources"]})
        if topic.get("workbench") and not topic["options"]:
            initial_answers = {}
            proposals = []
            checked_names = {}
            shared_context = dict(topic, sources=list(topic.get('sources', [])))
            for person in participants:
                try:
                    answer = ask_participant(person, "提案", shared_context)
                    conflict = proposal_conflict(topic, answer)
                    if conflict:
                        retry = dict(shared_context, correction=conflict)
                        answer = ask_participant(person, "提案", retry)
                        conflict = proposal_conflict(topic, answer)
                        if conflict:
                            raise ValueError(conflict)
                    name = required_text(answer, "vote")
                    row = check_answer(answer, "初答", [name])
                    if name == "弃权":
                        raise ValueError("未提出具体候选")
                    lookup_name = answer.get("lookup_name")
                    if topic.get("search_query"):
                        key = candidate_query(name, lookup_name)
                        if key not in checked_names:
                            hits, _ = lookup(key)
                            matches = [hit for hit in hits if mentions_candidate(key, hit)]
                            compact = re.sub(r"\s+", "", key)
                            if not matches and compact != key and any(c.isdigit() for c in key):
                                hits, _ = lookup(compact)
                                matches = [hit for hit in hits if mentions_candidate(key, hit)]
                            checked_names[key] = bool(matches)
                            if matches:
                                topic["search_status"] = "已取得候选名称相关网页摘要"
                            for hit in matches[:2]:
                                if hit not in topic["sources"]:
                                    topic["sources"].append(hit)
                            if on_step and matches:
                                on_step({"type": "research", "status": key + " 的检索来源", "sources": matches[:2]})
                        if not checked_names[key]:
                            row["point"] = "型号待核实。" + row["point"]
                    proposals.append({"person": person, **row})
                    row["point"] = name + "：" + row["point"]
                except (ValueError, ConnectionError, TimeoutError) as error:
                    row = {"error": str(error) or "提案失败", "action": "ERROR"}
                initial_answers[person] = row
                if on_step:
                    on_step({"type": "step", "stage": "初答", "person": person,
                             "factor": row.get("factor"), "action": row.get("action"),
                             "point": row.get("point", row.get("error"))})
            topic["options"] = list(dict.fromkeys(row["vote"] for row in proposals))
            topic["proposals"] = proposals
            if len(proposals) < 2:
                raise ValueError("有效提案不足两份，请重试本题")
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
