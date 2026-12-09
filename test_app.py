import unittest

from app import build_messages, PERSONAS


class TestBuildMessages(unittest.TestCase):
    """人设注入：给定人设与对话历史，应把人设 system 提示放在最前。"""

    def test_persona_system_prompt_is_first(self):
        messages = build_messages("teacher", [{"role": "user", "content": "你好"}])
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("老师", messages[0]["content"])

    def test_history_is_preserved_after_system(self):
        history = [
            {"role": "user", "content": "1+1"},
            {"role": "assistant", "content": "2"},
            {"role": "user", "content": "那 2+2 呢"},
        ]
        messages = build_messages("friend", history)
        self.assertEqual(messages[1:], history)
        self.assertEqual(messages[0]["role"], "system")

    def test_unknown_persona_falls_back_to_default(self):
        messages = build_messages("no-such-persona", [])
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn(PERSONAS["default"]["name"], messages[0]["content"])


if __name__ == "__main__":
    unittest.main()
