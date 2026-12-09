import unittest
from unittest.mock import patch

import app


class FakeResp:
    status_code = 200
    text = ""

    def json(self):
        return {"choices": [{"message": {"content": "回复"}}]}


class TestConfigOverride(unittest.TestCase):
    """模型 API 配置可从请求体覆盖；api_key 可选，填了才加 Authorization。"""

    def setUp(self):
        app.app.config["TESTING"] = True
        self.client = app.app.test_client()

    @patch("app.requests.post")
    def test_request_config_overrides_default(self, post):
        post.return_value = FakeResp()
        self.client.post("/api/chat", json={
            "messages": [{"role": "user", "content": "hi"}],
            "config": {"base_url": "https://api.example.com/v1",
                       "model": "cloud-model"},
        })
        args, kwargs = post.call_args
        self.assertTrue(args[0].startswith("https://api.example.com/v1"))
        self.assertEqual(kwargs["json"]["model"], "cloud-model")
        self.assertNotIn("Authorization", kwargs["headers"])

    @patch("app.requests.post")
    def test_api_key_adds_auth_header(self, post):
        post.return_value = FakeResp()
        self.client.post("/api/chat", json={
            "messages": [{"role": "user", "content": "hi"}],
            "config": {"base_url": "https://api.example.com/v1",
                       "model": "m", "api_key": "sk-test"},
        })
        kwargs = post.call_args[1]
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer sk-test")

    @patch("agent.requests.post")
    def test_agent_path_uses_request_config(self, post):
        post.return_value = type("R", (), {
            "status_code": 200, "text": "",
            "json": lambda s: {"choices": [{"message": {"content": "智能体回复"}}]}
        })()
        resp = self.client.post("/api/chat", json={
            "agent": True,
            "messages": [{"role": "user", "content": "hi"}],
            "config": {"base_url": "https://cloud.example/v1",
                       "model": "cloud-m", "api_key": "sk-abc"},
        })
        self.assertEqual(resp.status_code, 200)
        kwargs = post.call_args[1]
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer sk-abc")
        self.assertEqual(kwargs["json"]["model"], "cloud-m")


if __name__ == "__main__":
    unittest.main()
