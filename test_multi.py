"""这些测试不访问云端，也不消耗额度。"""

import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from debate.cloud import DEEPSEEK, CODEX
from debate.qwen import ask_model
from debate_web import app
from demo_debate import TOPIC, ask_demo


class MultiTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.seats = {"A": "qwen3-8b", "B": DEEPSEEK, "C": CODEX}
        self.data = dict(TOPIC, model="qwen3-8b", participants=self.seats)

    @patch("debate_web.available_models", return_value=["qwen3-8b"])
    @patch("debate_web.cloud_options", return_value={DEEPSEEK: True, CODEX: True})
    @patch("debate_web.save_report", return_value=Path("sample.json"))
    @patch("run_qwen.ask_model")
    def test_round(self, ask, save, cloud, local):
        def answer(person, stage, data, model, preview):
            content = json.dumps(ask_demo(person, stage, data))
            return {"choices": [{"message": {"content": content}}]}

        ask.side_effect = answer
        self.assertEqual(self.client.post("/stream", json=self.data).status_code, 400)
        ask.assert_not_called()
        response = self.client.post("/stream", json=dict(self.data, allow_cloud=True))
        report = json.loads(response.data.splitlines()[-1])["report"]
        self.assertEqual(report["participants"], self.seats)
        self.assertEqual(report["result"]["after"]["scores"]["本地版"], 3)
        for record in save.call_args.args[0]["requests"]:
            self.assertEqual(record["model"], self.seats[record["person"]])
        for call in ask.call_args_list:
            self.assertEqual(call.args[3], self.seats[call.args[0]])

    @patch("debate_web.available_models", return_value=["qwen3-8b"])
    @patch("debate_web.cloud_options", return_value={DEEPSEEK: False, CODEX: True})
    def test_missing_key(self, cloud, local):
        response = self.client.post("/stream", json=dict(self.data, allow_cloud=True))
        self.assertEqual(response.status_code, 400)

    @patch.dict(os.environ, DEEPSEEK_API_KEY="example-only")
    @patch("debate.qwen.requests.post")
    def test_deepseek(self, post):
        ask_model("B", "初答", TOPIC, DEEPSEEK)
        self.assertEqual(post.call_args.args[0], "https://api.deepseek.com/chat/completions")
        args = post.call_args.kwargs
        self.assertEqual(args["headers"]["Authorization"], "Bearer example-only")
        self.assertNotIn("example-only", str(args["json"]))
        self.assertNotIn("chat_template_kwargs", args["json"])
        self.assertEqual(args["json"]["model"], DEEPSEEK)
