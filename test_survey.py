"""离线验证问卷和本轮辩论之间的数据传递。"""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from debate.survey import clean_list, prepare
from debate_web import app
from run_qwen import proposal_conflict
from debate.search import mentions_candidate, candidate_query
from demo_debate import TOPIC, ask_demo


def response(data):
    return {"choices": [{"message": {"content": json.dumps(data)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}}


class SurveyTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_lookup_matches_model_boundaries(self):
        hit = {"title": "Example HD599", "snippet": ""}
        self.assertTrue(mentions_candidate("HD 599", hit))
        self.assertFalse(mentions_candidate("HD 59", hit))
        self.assertEqual(candidate_query("索尼 WH-1000XM5", None), "WH-1000XM5")

    def test_headphones_exclude_earbuds(self):
        topic = {"constraints": ["头戴式耳机"]}
        self.assertTrue(proposal_conflict(topic, {"vote": "Example Ultra Earbuds"}))
        self.assertFalse(proposal_conflict(topic, {"vote": "Example Ultra Headphones"}))

    def test_clean_list(self):
        self.assertEqual(clean_list([" 速度", "速度", None, "", "稳定性"]), ["速度", "稳定性"])

    @patch("debate.survey.ask_model", return_value=response(None))
    def test_bad_reply_allows_manual_input(self, ask):
        draft, record = prepare("测试问题", "qwen3-8b")
        self.assertEqual(draft["options"], [])
        self.assertIn("error", record)
        ask.assert_called_once()

    @patch("debate.survey.ask_model")
    def test_plain_chat_only(self, ask):
        with patch("debate_web.requests.post") as post:
            post.return_value.status_code = 200
            post.return_value.content = b'{"reply":"ok"}'
            reply = self.client.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
            self.assertEqual(reply.json["reply"], "ok")
        ask.assert_not_called()

    @patch("debate_web.available_models", return_value=["qwen3-8b"])
    @patch("debate.survey.ask_model", return_value=response(TOPIC))
    @patch("run_qwen.ask_model")
    @patch("debate_web.save_report", return_value=Path("qwen-test.json"))
    def test_one_survey_per_round(self, save, ask, survey, models):
        ask.side_effect = lambda person, stage, data, model, preview: response(ask_demo(person, stage, data))
        topic = dict(TOPIC, model="qwen3-8b", focus=[], note="只有一台电脑")
        draft = self.client.post("/prepare", json=topic).json
        topic["survey_id"] = draft["survey_id"]
        ask.assert_not_called()
        invalid = dict(topic, options=["甲"])
        self.assertEqual(self.client.post("/stream", json=invalid).status_code, 400)

        stream = self.client.post("/stream", json=topic)
        report = json.loads(stream.data.splitlines()[-1])["report"]
        self.assertEqual(report["request_count"], 1 + ask.call_count)
        self.assertEqual(report["input_tokens"], 10 * report["request_count"])
        for call in ask.call_args_list:
            data = call.args[2]
            self.assertEqual(data["focus"], [])
            self.assertEqual(data["note"], topic["note"])
            self.assertEqual(data["constraints"], topic["constraints"])
            self.assertNotIn("survey_id", data)
        self.assertEqual(self.client.post("/stream", json=topic).status_code, 400)
        survey.assert_called_once()
        save.assert_called_once()

    @patch("debate.survey.ask_model")
    def test_options_are_not_both_required(self, ask):
        options = ["入耳式耳机", "头戴式耳机"]
        ask.return_value = response(dict(options=options, constraints=options + ["戴眼镜"], focus=["舒适度"]))
        draft, _ = prepare("我戴眼镜，入耳式耳机和头戴式耳机哪个好？", "qwen3-8b")
        self.assertEqual(draft["constraints"], ["戴眼镜"])
        self.assertEqual(draft["options"], options)

    @patch("debate.survey.ask_model")
    def test_fixed_category(self, ask):
        ask.return_value = response(dict(options=["轻量头戴式耳机", "降噪头戴式耳机"],
                                         constraints=["头戴式耳机", "戴眼镜"], focus=["舒适度"]))
        draft, _ = prepare("我戴眼镜，想买头戴式耳机", "qwen3-8b")
        self.assertIn("头戴式耳机", draft["constraints"])

    @patch("debate_web.available_models", return_value=["local"])
    @patch("debate_web.save_report", return_value=Path("qwen-test.json"))
    @patch("run_qwen.lookup", return_value=([], "没有查到资料"))
    @patch("run_qwen.ask_model")
    @patch("debate.survey.ask_model")
    def test_independent_proposals_then_followup(self, survey, ask, lookup, save, models):
        survey.return_value = response(dict(options=["记忆棉", "网布"], constraints=["头戴式耳机"],
                                            focus=["舒适度"], search_query="头戴式耳机 型号"))

        def answer(person, stage, data, model, preview=None):
            if stage == "提案":
                self.assertFalse(data["options"])
                self.assertNotIn("proposals", data)
                return response(dict(vote="测试型号", factor="舒适度", point=person + "的理由"))
            if stage == "交流":
                self.assertEqual(data["options"], ["测试型号"])
                return response({"kind": "PASS"})
            if stage == "初答":
                return response(dict(vote="测试型号", factor="舒适度", point="沿用本题候选"))
            return response(dict(vote="测试型号", reason="综合考虑"))

        ask.side_effect = answer
        topic = dict(question="推荐头戴式耳机", model="local", workbench=True)
        draft = self.client.post("/prepare", json=topic).json
        self.assertEqual(draft["options"], [])
        payload = {**topic, **draft}
        first = self.client.post("/stream", json=payload)
        report = json.loads(first.data.splitlines()[-1])["report"]
        self.assertNotIn("error", report["result"])
        self.assertEqual(len(report["topic"]["proposals"]), 3)
        second = self.client.post("/stream", json={**report["topic"], "model":"local",
                                                   "previous":"上轮推荐测试型号"})
        result = json.loads(second.data.splitlines()[-1])["report"]
        self.assertIsNone(result["error"])
        self.assertTrue(result["topic"]["independent"])
        survey.assert_called_once()
        self.assertEqual(lookup.call_count, 3)
        self.assertEqual(lookup.call_args_list[1].args, ("测试型号",))
