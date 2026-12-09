import unittest
from unittest.mock import patch

import app as m


class TestAgentRoute(unittest.TestCase):
    def setUp(self):
        m.app.config["TESTING"] = True
        self.client = m.app.test_client()

    def test_agent_flag_routes_to_agent_chat(self):
        with patch("app.agent_chat", return_value="工具结果答案") as ac, \
             patch("app.call_api", return_value="普通答案") as ca:
            resp = self.client.post("/api/chat", json={
                "agent": True,
                "messages": [{"role": "user", "content": "几点了"}],
            })
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.get_json()["reply"], "工具结果答案")
            self.assertTrue(ac.called)
            self.assertFalse(ca.called)

    def test_agent_network_error_returns_502(self):
        """agent 模式网络异常必须像普通模式一样返回 502 JSON，不能冒泡成 500。"""
        with patch("agent.requests.post", side_effect=Exception("conn refused")):
            resp = self.client.post("/api/chat", json={
                "agent": True,
                "messages": [{"role": "user", "content": "hi"}],
            })
            self.assertEqual(resp.status_code, 502)
            self.assertIn("error", resp.get_json())

    def test_default_still_uses_normal_chat(self):
        with patch("app.agent_chat", return_value="工具答案") as ac, \
             patch("app.call_api", return_value="普通答案") as ca:
            resp = self.client.post("/api/chat", json={
                "messages": [{"role": "user", "content": "你好"}],
            })
            self.assertEqual(resp.get_json()["reply"], "普通答案")
            self.assertFalse(ac.called)
            self.assertTrue(ca.called)


if __name__ == "__main__":
    unittest.main()
