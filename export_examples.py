"""运行此脚本，按当前规则重新生成给前端的 JSON 示例。"""

import json
from pathlib import Path

from debate.engine import run_debate
from demo_debate import TOPIC, ask_demo


def ask_tie(person, stage, request):
    """A 维持云端，B 维持本地，C 弃权。"""
    if stage == "复投" and person == "A":
        return {"vote": "云端版", "reason": "我仍看重生成速度，但需要解决网络问题。"}
    if stage == "复投" and person == "C":
        return {"vote": "弃权", "reason": "希望先看本地版的断网实测。"}
    return ask_demo(person, stage, request)


def ask_timeout(person, stage, request):
    """C 没有返回复票，用来演示缺失与弃权的区别。"""
    if stage == "复投" and person == "C":
        raise TimeoutError()
    return ask_demo(person, stage, request)


def save(name, data):
    folder = Path(__file__).parent / "examples"
    folder.mkdir(exist_ok=True)
    path = folder / (name + ".json")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def example_result(ask):
    result = run_debate(TOPIC, ["A", "B", "C"], ask)
    result["round_id"] = "demo-001"
    result["mock"] = True
    return result


if __name__ == "__main__":
    save("prepare_request", {"question": TOPIC["question"]})
    save("prepare_response", {
        "mock": True,
        "factors": ["网络", "速度", "成本"],
        "constraints": TOPIC["constraints"],
        "options": TOPIC["options"],
    })
    save("run_request", {"round_id": "demo-001", **TOPIC})
    save("run_normal", example_result(ask_demo))
    save("run_tie", example_result(ask_tie))
    save("run_timeout", example_result(ask_timeout))
    print("已生成问卷和三种辩论结果，见 examples 文件夹。")
