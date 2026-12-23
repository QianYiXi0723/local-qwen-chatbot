"""每场辩论前，只请求一次问卷。用户确认之后才会进入初答。"""

import json
import time

import requests

from debate.qwen import ask_model


def clean_list(values):
    """去空白、去重复，保留原来的顺序。"""
    result = []
    if isinstance(values, list):
        for value in values:
            if isinstance(value, str) and value.strip() and value.strip() not in result:
                result.append(value.strip())
    return result


def prepare(question, model):
    start = time.monotonic()
    record = {"stage": "问卷", "input": {"question": question}, "model": model}
    survey = {"options": [], "constraints": [], "focus": []}
    try:
        response = ask_model("问卷助手", "问卷", record["input"], model)
        record["usage"] = response.get("usage")
        record["reply"] = response["choices"][0]["message"]["content"]
        data = json.loads(record["reply"])
        for key in survey:
            survey[key] = clean_list(data.get(key))
        # “甲还是乙”中的两项都是备选，不能把它们同时当成必须满足的条件。
        survey["options"] = [item for item in survey["options"] if item in question][:4]
        query = data.get("search_query")
        survey["search_query"] = query.strip()[:160] if isinstance(query, str) else ""
        options = survey["options"]
        constraints = survey["constraints"]
        if len(options) >= 2 and all(item in constraints for item in options):
            survey["constraints"] = [item for item in constraints if item not in options]
        survey["focus"] = survey["focus"][:8]
        if not survey["focus"]:
            record["error"] = "没有生成关注因素，可以直接填写补充。"
    except (requests.RequestException, ValueError, TypeError, AttributeError, KeyError, IndexError):
        record["error"] = "问卷生成失败，请手动核对方案和条件，仍可继续。"
    record["seconds"] = round(time.monotonic() - start, 2)
    return survey, record
