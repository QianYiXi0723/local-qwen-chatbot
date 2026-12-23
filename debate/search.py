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
