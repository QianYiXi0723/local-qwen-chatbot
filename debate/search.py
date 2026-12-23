"""检索公开网页摘要，保留来源供工作台核对。"""
from xml.etree import ElementTree
from urllib.parse import urlsplit

import re

import requests


def keywords(text):
    terms = set(re.findall(r"[a-z0-9]{2,}", text.lower()))
    for word in re.findall(r"[\u3400-\u9fff]+", text):
        terms.update(word[i:i+2] for i in range(len(word) - 1))
    return terms


def lookup(query):
    try:
        response = requests.get("https://cn.bing.com/search",
                                params={"format": "rss", "q": query}, timeout=10)
        response.raise_for_status()
        root = ElementTree.fromstring(response.content)
        sources = []
        for item in root.findall("./channel/item"):
            url = item.findtext("link", "")
            text = item.findtext("title", "") + " " + item.findtext("description", "")
            if not keywords(query).intersection(keywords(text)):
                continue
            if urlsplit(url).scheme in ("http", "https"):
                sources.append({"title": item.findtext("title", "")[:160], "url": url,
                                "snippet": item.findtext("description", "")[:400]})
            if len(sources) == 5:
                break
        return sources, "已取得网页摘要" if sources else "没有查到资料，相关事实待核实"
    except (requests.RequestException, ElementTree.ParseError, ValueError):
        return [], "联网查询失败，相关事实待核实"


def candidate_query(name, lookup_name):
    """优先检索带数字的完整型号，避免品牌名掩盖型号。"""
    label = lookup_name.strip() if isinstance(lookup_name, str) else ""
    label = label or name
    for token in re.findall(r"[A-Za-z0-9]+(?:[-.][A-Za-z0-9]+)+", label):
        if any(char.isdigit() for char in token) and any(char.isalpha() for char in token):
            return token
    return label[:100]


def mentions_candidate(query, hit):
    text = hit["title"] + " " + hit["snippet"]
    parts = re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", query.lower())
    if not parts:
        return False
    # 允许网页用空格代替连字符，避免把相邻型号当成同一款。
    pattern = r"[\s-]*".join(parts)
    return bool(re.search(r"(?<![a-z0-9])" + pattern + r"(?![a-z0-9])", text.lower()))

# 摘要即使提到了旧对象，也可能整篇都在介绍替代品。
OTHER_SUBJECT = re.compile(
    r"successors? to|replac(?:es|ement for)|predecessor|supersedes|"
    r"后继|继任|取代|升级[版款]|替代品|上一代|下一代", re.I)


def search_terms(name, label):
    """尝试原始名称、缩写或紧凑写法、精确短语。"""
    key = candidate_query(name, label)
    terms = [key]
    # 例如 OpenProject 12 可以用 OP12 扩大召回，缩写本身不能证明身份。
    match = re.search(r"([A-Z][a-z]+(?:[A-Z][a-z]+)+)\s*(\d+)$", key)
    if match:
        terms.append("".join(re.findall("[A-Z]", match[1])) + match[2])
    compact = re.sub(r"\s+", "", key)
    if compact != key and any(c.isdigit() for c in key):
        terms.append(compact)
    terms.extend([f'"{key}"', f'"{key}" documentation'])
    return list(dict.fromkeys(terms))[:3]


def review_sources(name, key, hits, needs, review):
    """只允许引用原文片段，拒绝审核模型生成的链接或自行补写的资料。"""
    pages = []
    for hit in hits:
        if OTHER_SUBJECT.search(hit["title"] + " " + hit["snippet"]):
            continue
        version = re.search(r"\b\d+(?:nd|rd|th|st) gen(?:eration)?\b|第[一二三四五六七八九0-9]+代", hit["title"], re.I)
        if version and version[0].lower() not in name.lower():
            continue
        title = dict(hit, snippet="")
        if mentions_candidate(key, title) or mentions_candidate(name, title):
            pages.append(hit)
    if not pages:
        return []
    data = {"candidate": name, "needs": needs,
            "pages": [{"id": i, "title": h["title"], "snippet": h["snippet"]}
                      for i, h in enumerate(pages)]}
    result = review(data)
    scores = result.get("scores") if isinstance(result, dict) else None
    if not isinstance(scores, list) or len(scores) != len(pages):
        return []
    accepted = []
    for page, score in zip(pages, scores):
        if type(score) is int and score in (1, 2):
            accepted.append({**page, "candidate": name, "relevant": score == 2})
    return accepted


def research(candidates, needs, review, search=lookup):
    sources = []
    checks = []
    cache = {}
    for name, label in candidates.items():
        terms = search_terms(name, label)
        context = needs.get("search_query")
        if context:
            terms[-1] = f'"{terms[0]}" {context}'
        seen = set()
        evidence = []
        attempts = []
        for term in terms:
            if term not in cache:
                cache[term] = search(term)
            hits, status = cache[term]
            fresh = [hit for hit in hits if hit["url"] not in seen]
            seen.update(hit["url"] for hit in fresh)
            try:
                matches = review_sources(name, terms[0], fresh, needs, review)
            except (ValueError, ConnectionError, TimeoutError):
                status = "审核失败"
                matches = []
            attempts.append({"query": term, "status": status, "accepted": len(matches)})
            evidence.extend(matches)
            if any(hit["relevant"] for hit in evidence):
                break
        evidence.sort(key=lambda hit: not hit["relevant"])
        sources.extend(evidence[:2])
        state = "未找到直接资料"
        if evidence:
            state = "有需求相关摘录" if evidence[0]["relevant"] else "仅找到对象资料，关键需求待核实"
        checks.append({"candidate": name, "state": state, "attempts": attempts})
    return sources, checks
