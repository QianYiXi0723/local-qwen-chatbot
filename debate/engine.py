"""每场辩论都从 run_debate 开始。先读这一个函数即可。"""

from copy import deepcopy

from debate.rules import decide_speech, tally
from debate.invitations import select_speakers


def run_debate(topic, people, ask, on_step=None, *, all_speak=False, initial_answers=None):
    """ask 是负责取回答的函数。离线演示时，它直接读取事先写好的答案。"""
    topic = check_topic(topic, workbench=topic.get("workbench") is True)
    options = topic["options"]

    # 同一个代号只处理一次。每场都重新准备空记录，避免串场。
    participants = []
    for person in people:
        if person not in participants:
            participants.append(person)
    calls = {"初答": 0, "交流": 0, "复投": 0}
    initial = {}  # 每个人的初答和初票
    actions = {}  # 每个人的交流状态
    final = {}    # 每个人的复票和原因
    public = []   # 所有人可以阅读的消息，按发言顺序排列

    def publish(stage, person, answer):
        # 网页只接收公开内容。即使模型已投票，也不提前发送 vote 或 reason。
        if on_step is None:
            return
        event = {"type": "step", "stage": stage, "person": person}
        for field in ["action", "factor", "point", "detail"]:
            if field in answer:
                event[field] = answer[field]
        on_step(event)

    # 第一步：每个人只看到题目，没有其他人的答案。
    for person in participants:
        if initial_answers is None:
            initial[person] = get_answer(ask, person, "初答", topic, calls)
        else:
            # 对照实验复用另一组的初答，不重复调用模型。
            initial[person] = deepcopy(initial_answers[person])
        if initial_answers is None or not topic.get("proposals"):
            publish("初答", person, initial[person])

    before = tally(options, initial)
    if len(participants) - before["missing"] < 2:
        raise ValueError("合规初答不足两份，停止辩论")

    # 第二步：只公开匿名理由。先检查投票和关注因素，再分阶段比较理由。
    if all_speak:
        invitations = {}
        for person in participants:
            if "error" not in initial[person]:
                invitations[person] = {"invited": True, "why": "全员交流对照组"}
            else:
                invitations[person] = {"invited": False, "why": "初答无效"}
    else:
        invitations = select_speakers(initial)
    if on_step:
        on_step({"type": "invitations", "decisions": invitations})
    for person in participants:
        if invitations[person]["invited"]:
            public.append(public_message(person, initial[person]))

    # 第三步：按顺序交流。后面的人能看到前面新增的公开内容。
    for person in participants:
        if "error" in initial[person]:
            actions[person] = {"action": "ERROR", "error": "初答失败"}
        elif not invitations[person]["invited"]:
            actions[person] = {"action": "SKIP"}
        else:
            request = topic.copy()
            request["public"] = public
            proposal = get_answer(ask, person, "交流", request, calls)
            if "error" in proposal:
                actions[person] = proposal
            elif all_speak:
                # 对照组原样公开每个人的一次发言，不过滤重复内容。
                if proposal["kind"] == "PASS":
                    actions[person] = {"action": "ERROR", "error": "未按要求发言"}
                else:
                    actions[person] = {"action": "SPEAK", **proposal}
                    public.append(public_message(person, proposal))
            else:
                action = decide_speech(proposal, public, topic["focus"])
                actions[person] = action
                if action["action"] in ["SUPPLEMENT", "SPEAK"]:
                    public.append(public_message(person, action))
        publish("交流", person, actions[person])

    # 第四步：遍历所有人，包括没被邀请的 C。每人只多看到自己的初票。
    for person in participants:
        request = topic.copy()
        request["public"] = public
        request["own_vote"] = initial[person].get("vote")
        final[person] = get_answer(ask, person, "复投", request, calls)
        publish("复投", person, final[person])

    return {
        "initial": initial, "before": before,
        "invitations": invitations,
        "actions": actions, "public": public,
        "final": final, "after": tally(options, final),
        "calls": calls,
    }


def check_topic(topic, *, workbench=False):
    """只把题目和用户确认的材料交给参与者。"""
    if not isinstance(topic, dict) or not isinstance(topic.get("options"), list):
        raise ValueError("候选方案必须放在列表里")
    question = required_text(topic, "question")
    for field in ["constraints", "focus"]:
        if not isinstance(topic.get(field), list):
            raise ValueError(field + " 必须是列表")
        for item in topic[field]:
            if not isinstance(item, str) or not item.strip():
                raise ValueError(field + " 中存在无效内容")

    options = []
    for item in topic["options"]:
        if not isinstance(item, str) or item.strip() in ["", "弃权"]:
            raise ValueError("请提供有效的候选方案")
        option = item.strip()
        if option in options:
            raise ValueError("候选方案不能重复")
        options.append(option)
    if not ((0 <= len(options) <= 6) if workbench else (2 <= len(options) <= 4)):
        raise ValueError("请提供 2 到 4 个不同的方案")
    note = topic.get("note", "")
    if not isinstance(note, str) or len(note) > 500:
        raise ValueError("自由补充请控制在 500 字以内")
    result = {
        "question": question,
        "constraints": topic["constraints"],
        "focus": topic["focus"],
        "options": options,
    }
    if workbench:
        result["workbench"] = True
        result["new_update"] = topic.get("new_update") is True
        result["independent"] = not options or topic.get("independent") is True
        for key, limit in [("search_query", 160), ("updates", 3000), ("previous", 3000)]:
            value = topic.get(key, "")
            if not isinstance(value, str) or len(value) > limit:
                raise ValueError("讨论上下文过长或格式无效")
            if value:
                result[key] = value
        # 外部摘要仅由服务器写入，供后续阶段沿用。
        for key in ("sources", "search_status", "proposals"):
            if key in topic:
                result[key] = topic[key]
    if note.strip():
        result["note"] = note.strip()
    return result


def public_message(person, answer):
    """只挑允许公开的字段。选票和改票理由留在内部。"""
    message = {"person": person, "factor": answer["factor"], "point": answer["point"]}
    if "detail" in answer:
        message["detail"] = answer["detail"]
    return message


def get_answer(ask, person, stage, request, calls):
    """一次尝试记一次。超时或格式错误单独记录，不代替本人投票。"""
    calls[stage] += 1
    try:
        # 复制一份数据，避免接收者修改别人的材料。
        answer = ask(person, stage, deepcopy(request))
        return check_answer(answer, stage, request["options"])
    except TimeoutError:
        return {"action": "ERROR", "error": "超时"}
    except (ValueError, ConnectionError) as error:
        return {"action": "ERROR", "error": str(error)}


def required_text(data, field):
    """取出一个必填字段，例如从回答中取出 vote。"""
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("缺少有效字段 " + field)
    return value.strip()


def check_answer(answer, stage, options):
    """检查每个阶段必须有的字段，只保留约定的数据。"""
    if not isinstance(answer, dict):
        raise ValueError("回答格式错误")

    if stage == "交流":
        kind = required_text(answer, "kind")
        if kind == "PASS":
            return {"kind": "PASS"}
        if kind not in ["纠错", "反例", "约束", "证据", "补充"]:
            raise ValueError("未知发言类型")
        detail = answer.get("detail", "")
        if not isinstance(detail, str):
            raise ValueError("说明必须是文字")
        return {
            "kind": kind,
            "factor": required_text(answer, "factor"),
            "point": required_text(answer, "point"),
            "detail": detail.strip(),
        }

    vote = required_text(answer, "vote")
    if vote not in options and vote != "弃权":
        raise ValueError("未知选项")
    if stage == "初答":
        return {
            "vote": vote,
            "factor": required_text(answer, "factor"),
            "point": required_text(answer, "point"),
        }
    return {"vote": vote, "reason": required_text(answer, "reason")}
