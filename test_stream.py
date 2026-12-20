"""不启动大模型也能验证流式消息、折叠前后的数据来源和投票保密。"""

import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from debate.qwen import read_stream
from debate_web import app, page_data
from demo_debate import TOPIC, ask_demo
from debate.rules import compare_answers


def fake_stream(parts):
    lines = []
    for text in parts:
        packet = {"choices": [{"delta": {"content": text}}]}
        lines.append(b"data: " + json.dumps(packet).encode())
    lines.append(b'data: {"choices":[],"usage":{"prompt_tokens":42}}')
    lines.append(b"data: [DONE]")
    response = Mock()
    response.iter_lines.return_value = lines
    return response


class StreamTests(unittest.TestCase):
    def test_explain_invitations_without_showing_votes(self):
        initial = {
            "A": {"vote": "甲", "factor": "速度", "point": "运行快"},
            "B": {"vote": "甲", "factor": "速度", "point": "运行很快"},
            "C": {"vote": "甲", "factor": "速度", "point": "运行快。"},
            "D": {"error": "超时"},
        }
        decisions = compare_answers(initial)
        self.assertTrue(decisions["A"]["invited"])
        self.assertTrue(decisions["B"]["invited"])
        self.assertIn("文字不同", decisions["B"]["why"])
        self.assertFalse(decisions["C"]["invited"])
        self.assertIn("与 A 重复", decisions["C"]["why"])
        self.assertFalse(decisions["D"]["invited"])
        self.assertNotIn("甲", str(decisions))

    def test_old_record_does_not_change(self):
        old = {"initial": {"A": {"vote": "甲", "factor": "网络", "point": "可离线"}}}
        report = {"model": "原模型", "result": old, "mock": False, "topic": TOPIC}
        page = page_data(report)
        self.assertTrue(page["result"]["reconstructed"])
        self.assertTrue(page["result"]["invitations"]["A"]["invited"])
        self.assertNotIn("invitations", old)

    def test_stream_only_shows_public_point(self):
        parts = ['{"vote":"云端版","factor":"网络","point":"', '现场', '无网', '"}']
        updates = []
        response = read_stream(fake_stream(parts), updates.append, "初答", [])
        self.assertEqual(updates, ["现场", "现场无网"])
        self.assertEqual(response["usage"]["prompt_tokens"], 42)
        self.assertEqual(response["choices"][0]["message"]["content"], "".join(parts))

    def test_vote_after_point_stays_private(self):
        parts = ['{"factor":"网络","point":"', '现场', '无网', '","vote":"', '本地版', '"}']
        updates = []
        response = read_stream(fake_stream(parts), updates.append, "初答", [])
        self.assertEqual(updates, ["现场", "现场无网"])
        reply = json.loads(response["choices"][0]["message"]["content"])
        self.assertEqual(reply["vote"], "本地版")

    def test_hide_duplicate_and_unapproved_detail(self):
        parts = ['{"kind":"补充","factor":"网络","point":"', '现场', '无网', '。","detail":"隐藏', '"}']
        updates = []
        public = [{"point": "现场无网"}]
        read_stream(fake_stream(parts), updates.append, "交流", public)
        self.assertEqual(updates, [])

    def test_new_speech_appears_while_being_written(self):
        parts = ['{"kind":"补充","factor":"网络","point":"', '现场', '有局域网', '可用', '"}']
        updates = []
        read_stream(fake_stream(parts), updates.append, "交流", [{"point": "现场无网"}])
        self.assertEqual(updates, ["现场有局域网", "现场有局域网可用"])

    @patch("debate_web.available_models", return_value=["本机关联模型"])
    def test_reject_unavailable_model(self, models):
        response = app.test_client().post("/stream", json=dict(TOPIC, model="未知"))
        self.assertEqual(response.status_code, 400)

    @patch("debate_web.save_report", return_value=Path("qwen-test.json"))
    @patch("debate_web.available_models", return_value=["甲模型", "乙模型"])
    @patch("run_qwen.ask_model")
    def test_stream_timeline(self, ask, models, save):
        def answer(person, stage, data, model, preview):
            if stage == "初答":
                preview("正在发言")
            content = json.dumps(ask_demo(person, stage, data))
            return {"choices": [{"message": {"content": content}}]}

        ask.side_effect = answer
        response = app.test_client().post("/stream", json=dict(TOPIC, model="乙模型"))
        events = [json.loads(line) for line in response.data.splitlines()]
        self.assertEqual(events[0]["type"], "start")
        self.assertEqual(events[1]["type"], "text")
        self.assertEqual(events[-1]["type"], "finish")
        self.assertEqual(events[-1]["report"]["result"]["after"]["scores"]["本地版"], 3)
        self.assertNotIn("requests", events[-1]["report"])
        for call in ask.call_args_list:
            self.assertEqual(call.args[3], "乙模型")
        for event in events[:-1]:
            if event["type"] == "invitations":
                continue
            self.assertTrue(set(event) <= {"type", "stage", "person", "action", "point", "factor", "detail"})
        plans = [e for e in events if e["type"] == "invitations"]
        self.assertEqual(len(plans), 1)
        index = events.index(plans[0])
        self.assertEqual(events[index-1]["stage"], "初答")
        self.assertEqual(events[index-1]["person"], "C")
        self.assertEqual(events[index+1]["type"], "start")
        self.assertEqual(events[index+1]["stage"], "交流")
        decisions = plans[0]["decisions"]
        self.assertEqual(decisions, events[-1]["report"]["result"]["invitations"])
        self.assertEqual([p for p in decisions if decisions[p]["invited"]], ["A", "B"])
        self.assertNotIn("本地版", str(decisions))
        self.assertNotIn("云端版", str(decisions))
        steps = [e for e in events if e["type"] == "step"]
        self.assertEqual(len(steps), 9)
        self.assertEqual(steps[5]["action"], "SKIP")
        self.assertEqual([e["stage"] for e in steps[-3:]], ["复投"] * 3)
