import unittest
from unittest.mock import patch

import app as m


class TestChatRoute(unittest.TestCase):
    def setUp(self):
        m.app.config["TESTING"] = True
        self.client = m.app.test_client()

    @patch("app.call_api", return_value="你好，我是老师")
    def test_chat_returns_reply(self, call):
        resp = self.client.post("/api/chat", json={
            "persona": "teacher",
            "messages": [{"role": "user", "content": "你好"}],
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["reply"], "你好，我是老师")
        # 第一条应是 system 人设，说明人设注入生效
        sent = call.call_args[0][1]
        self.assertEqual(sent[0]["role"], "system")

    def test_chat_requires_messages(self):
        resp = self.client.post("/api/chat", json={"persona": "teacher"})
        self.assertEqual(resp.status_code, 400)

    @patch("app.call_api", side_effect=m.APIError("上游挂了"))
    def test_chat_returns_502_on_api_error(self, call):
        resp = self.client.post("/api/chat", json={
            "persona": "default",
            "messages": [{"role": "user", "content": "hi"}],
        })
        self.assertEqual(resp.status_code, 502)
        self.assertIn("error", resp.get_json())


if __name__ == "__main__":
    unittest.main()
