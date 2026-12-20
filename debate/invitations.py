"""第一层沉默，只决定交流邀请，不修改初票和复投名单。"""
import logging
from itertools import combinations

from debate.rules import compare_answers, normalize
from debate.similarity import tfidf, load_embedding

LOW = 0.05
HIGH = 0.35
VECTOR_LIMIT = 0.90  # 仅在中间区间复查，严格超过才跳过


def select_speakers(initial):
    # 第一步沿用旧规则，排除无效初答和逐字重复的回答。
    decisions = compare_answers(initial)
    for item in decisions.values():
        item["strategy"] = "staged"
    candidates = [p for p in initial if decisions[p]["invited"]]
    pairs = []
    for p, q in combinations(candidates, 2):
        a, b = initial[p], initial[q]
        if a["vote"] == b["vote"] and normalize(a["factor"]) == normalize(b["factor"]):
            pairs.append((p, q))
    if not pairs:
        return decisions

    # 和实验保持一致，用本题全部有效初答计算词频。
    people = [p for p in initial if "error" not in initial[p]]
    texts = [initial[p]["point"] for p in people]
    scores = tfidf(texts)
    similarities = {}
    pending = set()
    for p, q in pairs:
        score = round(scores[people.index(p)][people.index(q)], 6)
        similarities[p, q] = score
        if LOW <= score <= HIGH:
            pending.update([p, q])

    # 只把不确定的句子交给本地 BGE。每人每题最多编码一次。
    names = [p for p in people if p in pending]
    vectors = None
    if names:
        try:
            encode = load_embedding()
            vectors = encode([initial[p]["point"] for p in names])
        except Exception:
            logging.exception("向量复查不可用，保留未确定的邀请")

    # 已被跳过的人不能代表下一位。原因会展示给用户，不写出具体选票。
    for (p, q), score in similarities.items():
        if not decisions[p]["invited"] or not decisions[q]["invited"]:
            continue
        reason = f"与 {p} 比较，TF-IDF {score:.6f}"
        duplicate = score > HIGH
        if LOW <= score <= HIGH:
            if vectors is None:
                reason += "，向量复查不可用"
            else:
                value = vectors[names.index(p)][names.index(q)]
                duplicate = value > VECTOR_LIMIT
                reason += f"，向量相似度 {value:.6f}"
        if duplicate:
            decisions[q]["invited"] = False
            decisions[q]["why"] = reason + f"，理由相似，由 {p} 代表发言。"
        else:
            decisions[q]["why"] = reason + "，保留发言机会。"
    return decisions
