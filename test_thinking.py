import unittest
from unittest.mock import patch

import app as m


class FakeResponse:
    def __init__(self, payload):
        self.status_code = 200
        self.text = ""
        self._payload = payload

    def json(self):
        return self._payload


def payload_with_content(content):
    return {"choices": [{"message": {"content": content}}]}


class TestNoThink(unittest.TestCase):
    """Qwen3 思考模型：配置 disable_thinking 时注入 /no_think，让 content 直接出答案。"""

    @patch("app.requests.post")
    def test_disable_thinking_injects_no_think(self, post):
        post.return_value = FakeResponse(payload_with_content("答案"))
        cfg = {"base_url": "http://x/v1", "model": "qwen3-8b",
               "disable_thinking": True}
        messages = [{"role": "system", "content": "你是老师"},
                    {"role": "user", "content": "什么是光合作用"}]
        m.call_api(cfg, messages)
        sent = post.call_args[1]["json"]["messages"]
        # 第一条 user 消息应以 /no_think 开头
        first_user = next(x for x in sent if x["role"] == "user")
        self.assertTrue(first_user["content"].startswith("/no_think"))

    @patch("app.requests.post")
    def test_thinking_disabled_by_default(self, post):
        post.return_value = FakeResponse(payload_with_content("答案"))
        cfg = {"base_url": "http://x/v1", "model": "qwen3-8b"}
        messages = [{"role": "user", "content": "你好"}]
        m.call_api(cfg, messages)
        sent = post.call_args[1]["json"]["messages"]
        self.assertFalse(sent[0]["content"].startswith("/no_think"))


if __name__ == "__main__":
    unittest.main()
