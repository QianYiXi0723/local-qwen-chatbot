"""这里的函数只做判断和统计，不调用模型。"""


def tally(options, ballots):
    """统计一轮投票。ballots 用代号做键，例如 {"A": {"vote": "本地版"}}。"""
    scores = {}
    for option in options:
        scores[option] = 0

    abstain = 0  # 主动弃权
    missing = 0  # 没拿到合法选票
    for answer in ballots.values():
        vote = answer.get("vote")
        if vote == "弃权":
            abstain += 1
        elif vote in options:
            scores[vote] += 1
        else:
            missing += 1

    # 先找到最高票数，再看有几项并列第一。
    highest = max(scores.values())
    leaders = []
    for option in options:
        if scores[option] == highest:
            leaders.append(option)

    if highest == 0:
        status = "无有效票"
    elif len(leaders) > 1:
        status = "平票"
    else:
        status = "领先：" + leaders[0]

    if missing > 0:
        status = "结果不完整 · " + status

    return {
        "scores": scores,
        "valid": sum(scores.values()),
        "abstain": abstain,
        "missing": missing,
        "status": status,
    }


def normalize(text):
    """只忽略首尾空白、末尾句号。保留数字、单位、否定词。"""
    return text.strip().rstrip("。").strip()


def compare_answers(initial):
    """给每个人留一条邀请记录。网页和调度器使用同一份判断结果。"""
    decisions = {}
    seen = {}  # 每种组合第一次由谁提出
    factors = set()
    points = set()
    for person, answer in initial.items():
        if "error" in answer:
            decisions[person] = {"invited": False, "why": "初答无效，不能参加本轮交流。"}
            continue

        factor = normalize(answer["factor"])
        point = normalize(answer["point"])
        key = (answer["vote"], factor, point)
        if key in seen:
            first = seen[key]
            decisions[person] = {
                "invited": False,
                "why": f"三项均与 {first} 重复，由 {first} 代表发言。",
            }
            continue

        if not seen:
            why = "首份有效初答，作为比较起点。"
        elif factor not in factors:
            why = f"首次提出「{factor}」这一因素。"
        elif point not in points:
            why = f"同样关注「{factor}」，但依据的文字不同。"
        else:
            why = "未满足三项同时重复的条件。"

        decisions[person] = {"invited": True, "why": why}
        seen[key] = person
        factors.add(factor)
        points.add(point)
    return decisions


def invite_speakers(initial):
    """单独查看获邀名单时使用。"""
    invited = []
    for person, decision in compare_answers(initial).items():
        if decision["invited"]:
            invited.append(person)
    return invited


def decide_speech(proposal, public, focus):
    """收到发言后，决定让大家看到哪些内容。"""
    if proposal["kind"] == "PASS":
        return {"action": "PASS"}

    known = set()
    for message in public:
        known.add(normalize(message["point"]))
        if message.get("detail"):
            known.add(normalize(message["detail"]))

    point = proposal["point"]
    detail = proposal.get("detail", "")
    factor = proposal["factor"]
    kind = proposal["kind"]

    # 例如“本地可离线”已说过，但“另一台机器断网实测成功”是新信息。
    point_text = normalize(point)
    detail_text = normalize(detail)
    new_detail = bool(detail_text) and detail_text not in known and detail_text != point_text

    if point_text in known:
        if not new_detail:
            return {"action": "FILTER"}
        return {"action": "SUPPLEMENT", "factor": factor, "point": detail}

    important = kind in ["纠错", "反例", "约束"]
    if kind == "证据" and factor in focus:
        important = True

    if important and new_detail:
        return {"action": "SPEAK", "factor": factor, "point": point, "detail": detail}

    return {"action": "SUPPLEMENT", "factor": factor, "point": point}
