import unittest
from unittest.mock import patch, MagicMock

from app import call_api, APIError


class FakeResponse:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code = status
        self._payload = payload or {}
        self.text = text

    def json(self):
        return self._payload


def openai_payload(content="你好呀"):
    return {"choices": [{"message": {"role": "assistant", "content": content}}]}


class TestCallApi(unittest.TestCase):
    """API 调用层：构造 OpenAI 兼容请求并取回回复文本。"""

    @patch("app.requests.post")
    def test_posts_correct_payload_and_returns_text(self, post):
        post.return_value = FakeResponse(200, openai_payload("收到"))
        cfg = {"base_url": "http://localhost:11434/v1", "model": "qwen3:8b"}
        messages = [{"role": "user", "content": "hi"}]
        text = call_api(cfg, messages)
        self.assertEqual(text, "收到")
        args, kwargs = post.call_args
        self.assertEqual(args[0], "http://localhost:11434/v1/chat/completions")
        self.assertEqual(kwargs["json"]["model"], "qwen3:8b")
        self.assertEqual(kwargs["json"]["messages"], messages)
        # 本地 API 无需 token：请求头不应带 Authorization
        self.assertNotIn("Authorization", kwargs["headers"])

    @patch("app.requests.post")
    def test_http_error_raises_APIError(self, post):
        post.return_value = FakeResponse(500, {"error": "boom"})
        cfg = {"base_url": "http://x/v1", "model": "m"}
        with self.assertRaises(APIError):
            call_api(cfg, [])

    @patch("app.requests.post")
    def test_network_error_raises_APIError(self, post):
        post.side_effect = Exception("connection refused")
        cfg = {"base_url": "http://x/v1", "model": "m"}
        with self.assertRaises(APIError):
            call_api(cfg, [])


if __name__ == "__main__":
    unittest.main()
