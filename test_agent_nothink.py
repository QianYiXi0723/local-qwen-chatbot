import unittest
from unittest.mock import patch

import agent


class FakeResp:
    status_code = 200
    text = ""

    def json(self):
        # 无 tool_calls，直接给最终答案
        return {"choices": [{"message": {"role": "assistant", "content": "答案"}}]}


class TestAgentNoThink(unittest.TestCase):
    @patch("agent.requests.post")
    def test_injects_no_think_when_enabled(self, post):
        post.return_value = FakeResp()
        cfg = {"base_url": "http://x/v1", "model": "m",
               "disable_thinking": True}
        agent.agent_chat(cfg, [{"role": "user", "content": "几点了"}])
        sent = post.call_args[1]["json"]["messages"]
        first_user = next(m for m in sent if m["role"] == "user")
        self.assertTrue(first_user["content"].startswith("/no_think"))

    @patch("agent.requests.post")
    def test_does_not_mutate_caller_messages(self, post):
        post.return_value = FakeResp()
        cfg = {"base_url": "http://x/v1", "model": "m",
               "disable_thinking": True}
        msgs = [{"role": "user", "content": "几点了"}]
        agent.agent_chat(cfg, msgs)
        self.assertEqual(msgs[0]["content"], "几点了")

    @patch("agent.requests.post")
    def test_no_injection_when_disabled(self, post):
        post.return_value = FakeResp()
        cfg = {"base_url": "http://x/v1", "model": "m", "disable_thinking": False}
        agent.agent_chat(cfg, [{"role": "user", "content": "几点了"}])
        sent = post.call_args[1]["json"]["messages"]
        self.assertFalse(sent[0]["content"].startswith("/no_think"))


if __name__ == "__main__":
    unittest.main()
