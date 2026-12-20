"""用离线答案验证实验分组，不会请求本地模型。"""

import json
import unittest
from unittest.mock import patch

from comparison_report import repeat_count, token_sum
from debate.engine import run_debate
from demo_debate import TOPIC, ask_demo
from run_qwen import run_live


class ComparisonTests(unittest.TestCase):
    @patch("run_qwen.ask_model")
    def test_reuse_initial_without_sharing_discussion(self, model):
        def answer(person, stage, data, model):
            if stage == "全员交流":
                result = {"kind": "证据", "factor": "网络", "point": "全员组独有内容"}
            else:
                result = ask_demo(person, stage, data)
            return {"choices": [{"message": {"content": json.dumps(result)}}]}

        model.side_effect = answer
        c = run_live(TOPIC, all_speak=True)
        d = run_live(TOPIC, initial_answers=c["result"]["initial"])
        self.assertEqual(c["result"]["initial"], d["result"]["initial"])
        self.assertEqual(len(c["requests"]), 9)
        self.assertEqual(len(d["requests"]), 5)
        self.assertEqual(c["result"]["calls"]["交流"], 3)
        self.assertEqual(d["result"]["actions"]["C"]["action"], "SKIP")
        self.assertNotIn("全员组独有内容", str(d))
        self.assertEqual(repeat_count(c["result"]["public"]), 3)

    def test_reverse_order_and_failed_speech(self):
        d = run_debate(TOPIC, "ABC", ask_demo)
        c = run_debate(TOPIC, "ABC", ask_demo, initial_answers=d["initial"], all_speak=True)
        self.assertEqual(c["calls"], {"初答": 0, "交流": 3, "复投": 3})
        self.assertEqual(c["actions"]["A"]["action"], "ERROR")
        self.assertEqual(d["actions"]["A"]["action"], "PASS")

    def test_unknown_usage_is_not_zero(self):
        records = [{"usage": {"prompt_tokens": 30}}, {"usage": None}]
        self.assertEqual(token_sum(records, "prompt_tokens"), "未知")
