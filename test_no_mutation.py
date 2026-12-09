import unittest
from unittest.mock import patch

import app as m


class FakeResp:
    status_code = 200
    text = ""

    def json(self):
        return {"choices": [{"message": {"content": "ok"}}]}


class TestNoMutation(unittest.TestCase):
    """注入 /no_think 不能污染调用方传入的 messages（否则 history 会累积前缀）。"""

    @patch("app.requests.post")
    def test_caller_messages_unchanged(self, post):
        post.return_value = FakeResp()
        cfg = {"base_url": "http://x/v1", "model": "m",
               "disable_thinking": True}
        messages = [{"role": "user", "content": "原始问题"}]
        m.call_api(cfg, messages)
        self.assertEqual(messages[0]["content"], "原始问题")


if __name__ == "__main__":
    unittest.main()
