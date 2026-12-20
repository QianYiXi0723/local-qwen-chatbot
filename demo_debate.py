"""在 PyCharm 里直接运行这个文件。无需联网，也无需启动 Qwen。"""

import sys

from debate.engine import run_debate


# 这些是题目和模拟回答。票数、谁该发言，都由程序算出来。
TOPIC = {
    "question": "教室没有外网，期末演示选本地版还是云端版？",
    "constraints": ["教室没有外网"],
    "focus": ["网络"],
    "options": ["本地版", "云端版"],
}

FIRST = {
    "A": {"vote": "云端版", "factor": "速度", "point": "云端版生成速度更快。"},
    "B": {"vote": "本地版", "factor": "网络", "point": "本地版可离线运行。"},
    "C": {"vote": "云端版", "factor": "速度", "point": "云端版生成速度更快。"},
}

SPEECH = {
    "A": {"kind": "PASS"},
    "B": {
        "kind": "约束",
        "factor": "网络",
        "point": "教室没有外网，云端接口不可达。",
        "detail": "建议提前下载模型，并在断网状态下试运行。",
    },
    "C": {"kind": "PASS"},  # 默认不会用到。改动 C 的初答后，可以看到它被邀请。
}

LAST = {
    "A": {"vote": "本地版", "reason": "连不上云端，速度再快也没用。"},
    "B": {"vote": "本地版", "reason": "本地版满足离线条件。"},
    "C": {"vote": "本地版", "reason": "看到 B 提醒教室断网，我改投本地版。"},
}


def ask_demo(person, stage, request):
    """模拟一次提问。request 是这个人本次能看到的材料。"""
    if stage == "初答":
        return FIRST[person]
    if stage == "交流":
        return SPEECH[person]
    return LAST[person]


def show_result(result):
    names = {
        "PASS": "主动沉默", "SKIP": "未被邀请", "FILTER": "内容重复",
        "SUPPLEMENT": "简短补充", "SPEAK": "完整发言", "ERROR": "异常",
    }
    print("【离线模拟】", TOPIC["question"])
    print("初票", result["before"]["scores"])
    for person, action in result["actions"].items():
        state = action["action"]
        print(person, state, names[state], action.get("point", ""))
        if "detail" in action:
            print("  ", action["detail"])

    print("复票", result["after"]["scores"])
    for person, answer in result["final"].items():
        old_vote = result["initial"][person].get("vote", "缺失")
        new_vote = answer.get("vote", "缺失")
        print(person, old_vote, "→", new_vote, answer.get("reason", answer.get("error")))

    calls = result["calls"]
    print("模拟请求", calls, "合计", sum(calls.values()), "次，实际模型调用 0 次")


if __name__ == "__main__":
    result = run_debate(TOPIC, ["A", "B", "C"], ask_demo)
    show_result(result)
    # 双击 .py 时让窗口停下来。通过启动脚本运行时，由脚本负责暂停。
    if sys.stdin and sys.stdin.isatty() and "--no-pause" not in sys.argv:
        input("\n演示结束，按回车键关闭窗口。")
