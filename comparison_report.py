"""从保存的 JSON 复算表格，无需启动模型。"""

import json
import sys
from collections import Counter
from pathlib import Path

from debate.rules import normalize, tally


def token_sum(records, field):
    total = 0
    for record in records:
        value = (record.get("usage") or {}).get(field)
        if not isinstance(value, int):
            return "未知"
        total += value
    return total


def cost(records):
    seconds = sum(r["seconds"] for r in records)
    inputs = token_sum(records, "prompt_tokens")
    outputs = token_sum(records, "completion_tokens")
    return f"{len(records)} | {inputs} | {outputs} | {seconds:.2f}"


def repeat_count(public):
    # 只数完全相同的要点，不尝试判断同义改写。
    points = [normalize(row["point"]) for row in public]
    return len(points) - len(set(points))


def write_report(folder):
    groups = {"B": [], "C": [], "D": []}
    correct = dict.fromkeys(groups, 0)
    actions = {"C": Counter(), "D": Counter()}
    rows = []
    for path in sorted(folder.glob("case-*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        if "error" in case:
            raise ValueError(f"{path.name} 中止，无法做完整配对。{case['error']}")
        c, d = case["C"]["result"], case["D"]["result"]
        if c["initial"] != d["initial"] or case["C"]["topic"] != case["D"]["topic"]:
            raise ValueError(f"{path.name} 初答或题目不一致")
        options = case["C"]["topic"]["options"]
        # 初答实际只支付一次。估算单独运行任一组的成本时，都要计入这份开销。
        first = case[case["order"][0]]
        shared = [r for r in first["requests"] if r["stage"] == "初答"]
        votes = {"B": c["initial"], "C": c["final"], "D": d["final"]}
        for group, ballots in votes.items():
            records = shared.copy()
            repeats = "—"
            if group != "B":
                report = case[group]
                actions[group].update(row["action"] for row in report["result"]["actions"].values())
                records.extend(r for r in report["requests"] if r["stage"] != "初答")
                repeats = repeat_count(report["result"]["public"])
            groups[group].extend(records)
            result = tally(options, ballots)
            status = result["status"]
            if status == "领先：" + case["answer"]:
                correct[group] += 1
            rows.append(f"| [{case['number']}]({path.name}) | {case['answer']} | {group} | {status} | {repeats} | {cost(records)} |")

    count = len(rows) // 3
    if not count:
        raise ValueError("没有找到实验记录")
    lines = ["# 本地 Qwen3-8B 辩论实验", "",
             "B 直接计初票，C 全员发言后复投，D 选择性发言后复投。每组都计入相同的初答。", "",
             "| 组别 | 正确题数 | 请求 | 输入 Token | 输出 Token | 请求用时（秒） |",
             "|---|---|---|---|---|---|"]
    for group, records in groups.items():
        lines.append(f"| {group} | {correct[group]}/{count} | {cost(records)} |")
    lines.extend(["", "## 交流阶段", "",
                  "SKIP 没有发送交流请求。PASS 和 FILTER 都已调用模型。", ""])
    for group, counts in actions.items():
        lines.append(f"- {group} 组 " + "，".join(f"{key} {n} 次" for key, n in counts.items()))
    lines.extend(["", "仅在选票完整且标准答案单独领先时计为正确。重复数统计公开要点中与前文文字相同的条数，只忽略首尾空白和末尾中文句号。", "",
                  "| 题号 | 答案 | 组别 | 计票结果 | 重复数 | 请求 | 输入 Token | 输出 Token | 请求用时（秒） |",
                  "|---|---|---|---|---|---|---|---|---|"])
    (folder / "结果.md").write_text("\n".join(lines + rows) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write_report(Path(sys.argv[1]))
