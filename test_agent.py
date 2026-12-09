import unittest
from unittest.mock import patch

import agent


class TestTools(unittest.TestCase):
    def test_get_current_time(self):
        out = agent.run_tool("get_current_time", {})
        self.assertRegex(out, r"\d{4}-\d{2}-\d{2}")   # 含日期

    def test_calculate(self):
        self.assertEqual(agent.run_tool("calculate", {"expression": "2+3*4"}), "14")

    def test_unknown_tool(self):
        out = agent.run_tool("no_such_tool", {})
        self.assertIn("未知工具", out)

    def test_calculate_rejects_unsafe(self):
        out = agent.run_tool("calculate", {"expression": "__import__('os').system('echo x')"})
        self.assertIn("不支持", out)

    def test_tools_have_valid_schema(self):
        names = [t["function"]["name"] for t in agent.TOOLS]
        self.assertIn("get_current_time", names)
        self.assertIn("calculate", names)
        for t in agent.TOOLS:
            self.assertEqual(t["type"], "function")
            self.assertIn("parameters", t["function"])


class FakeResp:
    status_code = 200
    text = ""

    def __init__(self, msg):
        self._msg = msg

    def json(self):
        return {"choices": [{"message": self._msg}]}


class TestAgentChat(unittest.TestCase):
    @patch("agent.requests.post")
    def test_loop_executes_tool_then_returns_final(self, post):
        tool_call = {"id": "call_1", "type": "function",
                     "function": {"name": "calculate", "arguments": '{"expression":"6*7"}'}}
        post.side_effect = [
            FakeResp({"role": "assistant", "content": "", "tool_calls": [tool_call]}),
            FakeResp({"role": "assistant", "content": "答案是 42", "tool_calls": None}),
        ]
        reply = agent.agent_chat({"base_url": "http://x/v1", "model": "m"},
                                 [{"role": "user", "content": "6乘7等于几"}])
        self.assertEqual(reply, "答案是 42")
        self.assertEqual(post.call_count, 2)
        # 第二轮请求里应含工具结果
        second = post.call_args_list[1][1]["json"]["messages"]
        tool_msgs = [m for m in second if m["role"] == "tool"]
        self.assertEqual(len(tool_msgs), 1)
        self.assertEqual(tool_msgs[0]["content"], "42")


if __name__ == "__main__":
    unittest.main()
