"""离线验收。每个 test_ 开头的函数验证一条规则。"""

import unittest

from debate.engine import run_debate
from debate.rules import decide_speech, invite_speakers, tally
from demo_debate import TOPIC, FIRST, ask_demo
from export_examples import ask_tie, ask_timeout


class DebateTests(unittest.TestCase):
    def test_three_people(self):
        result = run_debate(TOPIC, "ABC", ask_demo)
        self.assertEqual(result["before"]["scores"], {"本地版": 1, "云端版": 2})
        self.assertEqual(result["after"]["scores"], {"本地版": 3, "云端版": 0})
        self.assertEqual(result["calls"], {"初答": 3, "交流": 2, "复投": 3})
        self.assertEqual(result["actions"]["A"]["action"], "PASS")
        self.assertEqual(result["actions"]["B"]["action"], "SPEAK")
        self.assertEqual(result["actions"]["C"]["action"], "SKIP")
        for person in ["A", "C"]:
            self.assertEqual(result["initial"][person]["vote"], "云端版")
            self.assertEqual(result["final"][person]["vote"], "本地版")

    def test_duplicate_person(self):
        result = run_debate(TOPIC, "ABCC", ask_demo)
        self.assertEqual(result["after"]["valid"], 3)
        self.assertEqual(result["calls"]["初答"], 3)

    def test_tie_with_abstention(self):
        result = run_debate(TOPIC, "ABC", ask_tie)
        self.assertEqual(result["after"]["status"], "平票")
        self.assertEqual(result["after"]["abstain"], 1)
        self.assertEqual(result["after"]["valid"], 2)

    def test_timeout_is_not_abstention(self):
        result = run_debate(TOPIC, "ABC", ask_timeout)
        self.assertEqual(result["after"]["missing"], 1)
        self.assertEqual(result["after"]["abstain"], 0)
        self.assertEqual(result["after"]["scores"]["云端版"], 0)
        self.assertIn("结果不完整", result["after"]["status"])

    def test_everyone_abstains(self):
        def abstain(person, stage, request):
            if stage == "交流":
                return {"kind": "PASS"}
            return {"vote": "弃权", "factor": "网络", "point": "证据不足", "reason": "待核实"}

        result = run_debate(TOPIC, "ABC", abstain)
        for stage in ["before", "after"]:
            self.assertEqual(result[stage]["status"], "无有效票")
            self.assertEqual(result[stage]["abstain"], 3)
            self.assertEqual(result[stage]["valid"], 0)

    def test_invalid_votes(self):
        votes = {"A": {"vote": "未知选项"}, "B": {"error": "超时"}}
        after = tally(TOPIC["options"], votes)
        self.assertEqual(after["missing"], 2)
        self.assertEqual(after["status"], "结果不完整 · 无有效票")

    def test_too_few_answers(self):
        def timeout(person, stage, request):
            raise TimeoutError()

        with self.assertRaisesRegex(ValueError, "初答不足"):
            run_debate(TOPIC, "ABC", timeout)

    def test_final_vote_after_failure(self):
        def unreliable(person, stage, request):
            if person == "A" and stage == "初答":
                return {"vote": "不知道"}
            if person == "B" and stage == "交流":
                return {"kind": "证据"}
            return ask_demo(person, stage, request)

        result = run_debate(TOPIC, "ABC", unreliable)
        self.assertEqual(result["before"]["missing"], 1)
        self.assertEqual(result["actions"]["B"]["action"], "ERROR")
        self.assertEqual(result["after"]["valid"], 3)

    def test_private_votes(self):
        received = {}

        def record(person, stage, request):
            received[stage, person] = request
            return ask_demo(person, stage, request)

        topic = dict(TOPIC, private_note="不公开")
        result = run_debate(topic, "ABC", record)
        self.assertNotIn(("交流", "C"), received)
        for person in "ABC":
            self.assertEqual(received["初答", person], TOPIC)
            last = received["复投", person]
            self.assertEqual(last["public"], result["public"])
            self.assertEqual(last["own_vote"], FIRST[person]["vote"])
            self.assertEqual(set(last), set(TOPIC) | {"own_vote", "public"})
        for message in result["public"]:
            self.assertTrue(set(message) <= {"person", "point", "factor", "detail"})
        self.assertEqual(len(received["交流", "A"]["public"]), 2)
        self.assertEqual(len(result["public"]), 3)

    def test_later_speaker_reads_earlier_message(self):
        def supplement(person, stage, request):
            if stage == "交流" and person == "A":
                return {"kind": "补充", "factor": "速度", "point": "测速是昨天做的"}
            if stage == "交流" and person == "B":
                self.assertEqual(request["public"][-1]["point"], "测速是昨天做的")
            return ask_demo(person, stage, request)

        run_debate(TOPIC, "ABC", supplement)

    def test_changed_numbers_and_conditions(self):
        answers = FIRST.copy()
        answers["A"] = {"vote": "云端版", "factor": "速度", "point": "冷启动 45 秒"}
        for point in ["冷启动 75 秒", "冷启动 45 分钟", "冷启动不到 45 秒", "预热后启动 45 秒"]:
            answers["C"] = {"vote": "云端版", "factor": "速度", "point": point}
            self.assertIn("C", invite_speakers(answers))

    def test_new_detail_survives(self):
        public = [{"point": "本地可离线。"}]
        speech = {"kind": "证据", "factor": "网络", "point": "本地可离线"}
        self.assertEqual(decide_speech(speech, public, [])["action"], "FILTER")
        speech["detail"] = "第二台电脑断网冷启动成功"
        action = decide_speech(speech, public, ["网络"])
        self.assertEqual(action["action"], "SUPPLEMENT")
        self.assertEqual(action["point"], speech["detail"])
        public.append(action)
        self.assertEqual(decide_speech(speech, public, [])["action"], "FILTER")

    def test_empty_detail_is_not_new_evidence(self):
        public = [{"point": "已测试", "detail": "速度正常"}]
        speech = {"kind": "补充", "factor": "速度", "point": "已测试"}
        self.assertEqual(decide_speech(speech, public, [])["action"], "FILTER")

    def test_focus_changes_length_not_votes(self):
        speech = {"kind": "证据", "factor": "时间", "point": "在限时内", "detail": "实测45秒"}
        self.assertEqual(decide_speech(speech, [], [])["action"], "SUPPLEMENT")
        self.assertEqual(decide_speech(speech, [], ["时间"])["action"], "SPEAK")

    def test_no_history_from_previous_round(self):
        result = run_debate(TOPIC, "ABC", ask_demo)
        result["public"].append({"point": "上一次的内容"})
        next_round = run_debate(TOPIC, "ABC", ask_demo)
        self.assertNotIn({"point": "上一次的内容"}, next_round["public"])

    def test_invalid_options(self):
        for options in [[], ["甲"], ["甲", " 甲"], ["甲", "弃权"], ["甲", " "]]:
            with self.assertRaises(ValueError):
                run_debate(dict(TOPIC, options=options), "ABC", ask_demo)
