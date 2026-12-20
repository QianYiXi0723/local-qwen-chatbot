"""只用模拟分数验证边界，不需要联网。"""
import unittest
from unittest.mock import patch
from debate.invitations import select_speakers, VECTOR_LIMIT
from debate.engine import run_debate
from demo_debate import TOPIC, ask_demo


def answers():
    return {
        "A": dict(vote="本地版", factor="速度", point="本地启动快"),
        "B": dict(vote="本地版", factor="速度", point="本地启动较快"),
        "C": dict(vote="云端版", factor="速度", point="云端响应快"),
    }


class InvitationTests(unittest.TestCase):
    @patch("debate.invitations.load_embedding")
    @patch("debate.invitations.tfidf", return_value=[[1, 0.14]])
    def test_conservative_vector_limit(self, score, load):
        for value, keep in [(0.887351, True), (0.90, True), (0.900001, False)]:
            load.return_value.return_value = [[1, value]]
            self.assertEqual(select_speakers(answers())["B"]["invited"], keep)

    @patch("debate.invitations.tfidf")
    def test_check_vote_and_factor_first(self, score):
        initial = answers()
        initial["B"]["factor"] = "网络"
        self.assertTrue(all(d["invited"] for d in select_speakers(initial).values()))
        score.assert_not_called()

    @patch("debate.invitations.load_embedding")
    @patch("debate.invitations.tfidf")
    def test_vector_only_for_uncertain_answers(self, score, load):
        for value in (0.05, 0.35):
            score.return_value = [[1, value]]
            load.return_value.return_value = [[1, VECTOR_LIMIT]]
            self.assertTrue(select_speakers(answers())["B"]["invited"])
            load.return_value.assert_called_with(["本地启动快", "本地启动较快"])
            load.return_value.return_value = [[1, 0.93]]
            self.assertFalse(select_speakers(answers())["B"]["invited"])

    @patch("debate.invitations.load_embedding", side_effect=ImportError)
    @patch("debate.invitations.tfidf", return_value=[[1, 0.2]])
    def test_fallback(self, score, load):
        with self.assertLogs(level="ERROR"):
            b = select_speakers(answers())["B"]
        self.assertTrue(b["invited"])
        self.assertIn("不可用", b["why"])

    @patch("debate.invitations.load_embedding")
    @patch("debate.invitations.tfidf", return_value=[[1,.8,.01],[.8,1,.9]])
    def test_skip_is_not_a_representative(self, score, load):
        initial = answers()
        initial["C"]["vote"] = "本地版"
        d = select_speakers(initial)
        self.assertFalse(d["B"]["invited"])
        self.assertTrue(d["C"]["invited"])
        load.assert_not_called()

    @patch("debate.invitations.tfidf", return_value=[[1, 0.6]])
    def test_skipped_person_still_votes(self, score):
        def ask(person, stage, data):
            if stage == "初答":
                return answers()[person]
            if stage == "交流":
                self.assertNotEqual(person, "B")
                return {"kind": "PASS"}
            return ask_demo(person, stage, data)
        result = run_debate(TOPIC, "ABC", ask)
        self.assertEqual(result["calls"], {"初答":3, "交流":2, "复投":3})
        self.assertEqual(result["actions"]["B"]["action"], "SKIP")
