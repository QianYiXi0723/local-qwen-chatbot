"""只测工作台接线，不请求真实模型，也不写入历史记录。"""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import debate_web
from unittest.mock import patch

from debate_web import app
from demo_debate import TOPIC, ask_demo
from debate.qwen import ask_model


class WorkbenchTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_dashboard(self):
        with self.client.get("/experiments") as response:
            self.assertIn("30 道开放题", response.get_data(as_text=True))

    @patch("debate_web.available_models", return_value=["qwen3-8b"])
    @patch("debate_web.save_report", return_value=Path("test.json"))
    @patch("run_qwen.ask_model")
    def test_seats(self, ask, save, local):
        def answer(person, stage, data, *args):
            reply = ask_demo(person if person in "ABC" else "A", stage, data)
            return {"choices": [{"message": {"content": json.dumps(reply)}}]}
        ask.side_effect = answer
        for people in ("A", "AB", "ABCD", "ABCDEF", "ABCDEFG", "AC"):
            seats = dict.fromkeys(people, "qwen3-8b")
            payload = dict(TOPIC, model="qwen3-8b", participants=seats)
            response = self.client.post("/stream", json=payload)
            if people in ("A", "ABCDEFG", "AC"):
                self.assertEqual(response.status_code, 400)
                continue
            report = json.loads(response.data.splitlines()[-1])["report"]
            self.assertEqual(set(report["result"]["final"]), set(people))
            self.assertEqual(report["result"]["after"]["valid"], len(people))

    @patch("debate.qwen.ask_codex")
    def test_selected_version(self, codex):
        ask_model("A", "初答", TOPIC, "codex:gpt-6.3-astra")
        self.assertEqual(codex.call_args.args[-1], "codex:gpt-6.3-astra")

    def test_invalid_survey(self):
        self.assertEqual(self.client.post("/suggest", json={}).status_code, 400)

    def test_delete_one_record(self):
        with TemporaryDirectory() as folder, patch("debate_web.RESULTS", Path(folder)):
            name = "qwen-20261220-111111-123456"
            path = Path(folder) / (name + ".json")
            path.write_text("sample")
            other = Path(folder) / "other.json"
            other.write_text("keep")
            url = "/history/" + name
            headers = {"Origin": debate_web.ORIGIN}
            self.assertEqual(self.client.delete(url).status_code, 403)
            self.assertEqual(self.client.delete("/history/other", headers=headers).status_code, 400)
            self.assertTrue(path.exists())
            self.assertEqual(self.client.delete(url, headers=headers).status_code, 200)
            self.assertFalse(path.exists())
            self.assertEqual((path.parent / ".trash" / path.name).read_text(), "sample")
            self.assertEqual(other.read_text(), "keep")
            self.assertEqual(self.client.delete(url, headers=headers).status_code, 404)
