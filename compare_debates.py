"""运行两组真实辩论。每题只做一次初答，标准答案仅供事后核对。"""

import json
from datetime import datetime

from debate.qwen import MODEL, available_models
from comparison_report import write_report
from run_qwen import RESULTS, run_live


# 每行依次是问题、备选项、关注点、标准答案。固定偏好，两组均不生成问卷。
QUESTIONS = [
    ("教室没有外网。本地版完全离线，云端版必须联网。哪一版能运行？",
     ["本地版", "云端版"], "网络条件", "本地版"),
    ("预算不超过600元。甲标价580元另收运费25元，乙标价610元包邮并立减15元。哪个能买？",
     ["甲", "乙", "都能买", "都不能买"], "含运费总价", "乙"),
    ("图书馆有120本书，先借出总数的四分之一，又归还10本。还剩多少本？",
     ["80本", "90本", "100本", "110本"], "剩余数量", "100本"),
    ("同时抛两枚公平且独立的硬币，已知至少有一枚正面，两枚都是正面的概率是多少？",
     ["1/4", "1/3", "1/2"], "条件概率", "1/3"),
    ("跑步时我超过了当时排名第二的人，其他名次没有变化。现在我排第几？",
     ["第一", "第二", "第三"], "名次", "第二"),
    ("一次测验，甲班10人平均90分，乙班30人平均70分。两班合并后的平均分是多少？",
     ["75分", "80分", "85分"], "人数权重", "75分"),
]


def compare_one(number, question):
    text, options, focus, answer = question
    topic = {"question": text, "options": options, "focus": [focus], "constraints": []}
    # 轮流先跑 C 和 D。第二组只拿到初答，讨论记录重新开始。
    order = "CD" if number % 2 else "DC"
    case = {"number": number, "answer": answer, "order": order}
    initial = None
    for group in order:
        report = run_live(topic, all_speak=(group == "C"), initial_answers=initial)
        case[group] = report
        if "error" in report:
            case["error"] = report["error"]
            break
        if initial is None:
            initial = report["result"]["initial"]
    return case


def run_batch():
    if MODEL not in available_models():
        raise RuntimeError("请先启动本地 Qwen3-8B")
    folder = RESULTS.parent / "comparison" / datetime.now().strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    print("实验保存在", folder, flush=True)
    for number, question in enumerate(QUESTIONS, 1):
        print(f"第 {number} 题", question[0], flush=True)
        case = compare_one(number, question)
        path = folder / f"case-{number:02}.json"
        path.write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
    return folder


if __name__ == "__main__":
    write_report(run_batch())
