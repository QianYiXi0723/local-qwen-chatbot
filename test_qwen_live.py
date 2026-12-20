"""模拟模型接口来检查程序。真实运行的记录放在 experiments/results。"""

import json
import unittest
from unittest.mock import patch

import requests

from debate_web import app
from debate.qwen import ask_model
from demo_debate import ask_demo
from run_qwen import TOPIC, run_live


class QwenTests(unittest.TestCase):
    @patch("debate.qwen.requests.post")
    def test_initial_prompt_puts_vote_last(self, post):
        ask_model("A", "初答", TOPIC)
        prompt = post.call_args.kwargs["json"]["messages"][0]["content"]
        self.assertIn('{"factor":"因素","point":"理由","vote":"方案名"}', prompt)

    @patch("run_qwen.ask_model")
    def test_model_inputs_and_record(self, model):
        def answer(person, stage, data, model):
            text = json.dumps(ask_demo(person, stage, data))
            return {"choices": [{"message": {"content": text}}]}

        model.side_effect = answer
        report = run_live(TOPIC)
        self.assertEqual(report["initial_fields"], ["factor", "point", "vote"])
        self.assertEqual(model.call_count, 8)
        self.assertEqual(report["result"]["after"]["scores"]["本地版"], 3)
        self.assertEqual(len(report["requests"]), 8)
        for record in report["requests"]:
            if record["stage"] == "初答":
                self.assertNotIn("public", record["input"])
            if record["stage"] == "复投":
                self.assertEqual(record["input"]["public"], report["result"]["public"])
                self.assertNotIn("vote", record["input"]["public"][0])

    @patch("run_qwen.ask_model")
    def test_not_running(self, model):
        model.side_effect = requests.ConnectionError("offline")
        report = run_live(TOPIC)
        self.assertIn("初答不足", report["error"])
        self.assertEqual(report["requests"][0]["error"], "offline")
        self.assertNotIn("result", report)

    @patch("run_qwen.ask_model")
    def test_invalid_json(self, model):
        model.return_value = {"choices": [{"message": {"content": "不是 JSON"}}]}
        report = run_live(TOPIC)
        self.assertIn("error", report)
        self.assertEqual(report["requests"][0]["reply"], "不是 JSON")

    @patch("run_qwen.ask_model")
    def test_demo_never_calls_model(self, model):
        page = app.test_client().get("/?id=demo")
        self.assertEqual(page.status_code, 200)
        self.assertIn("第一版 · 预设回答", page.get_data(as_text=True))
        model.assert_not_called()

    @patch("run_qwen.ask_model")
    def test_invalid_options(self, model):
        report = run_live(dict(TOPIC, options=["甲", "甲"]))
        self.assertIn("重复", report["error"])
        model.assert_not_called()
