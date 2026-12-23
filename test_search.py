"""用固定摘要复现旧型号误匹配，避免测试依赖搜索排名。"""
import unittest
from unittest.mock import Mock

from debate.search import research, review_sources


class SearchTests(unittest.TestCase):
    def test_successor_rejected_before_review_and_retry_finds_target(self):
        successor = {"title": "Shop QuietComfort Noise Cancelling Headphones | Bose",
                     "snippet": "Bose QuietComfort Headphones are the successors to QuietComfort 45 Headphones.",
                     "url": "https://example.org/new"}
        target = {"title": "Bose QuietComfort 45", "snippet": "QC45 为头戴式耳机",
                  "url": "https://example.org/old"}
        search = Mock(side_effect=[([successor], "ok"), ([target], "ok"), ([], "empty")])
        review = Mock(return_value={"scores": [1]})
        sources, checks = research({"Bose QuietComfort 45": "QuietComfort 45"}, {}, review, search)
        self.assertEqual([item["url"] for item in sources], [target["url"]])
        self.assertEqual([attempt["accepted"] for attempt in checks[0]["attempts"]], [0, 1, 0])
        self.assertIn("待核实", checks[0]["state"])
        review.assert_called_once()

    def test_only_exact_quotes_for_matching_versions(self):
        hit = {"title": "ExampleLib 12", "snippet": "支持离线运行", "url": "https://example.org/docs"}
        review = Mock(return_value={"scores": [2], "quote": "支持实时同步"})
        sources = review_sources("ExampleLib 12", "ExampleLib 12", [hit], {}, review)
        self.assertEqual(sources[0]["snippet"], hit["snippet"])
        self.assertFalse(review_sources("ExampleLib 1", "ExampleLib 1", [hit], {}, review))
        review.assert_called_once()

    def test_review_timeout_never_publishes_unchecked_data(self):
        hit = {"title": "Test Framework", "url": "https://example.org", "snippet": "Offline"}
        search = Mock(return_value=([hit], "ok"))
        sources, checks = research({"Test Framework": ""}, {}, Mock(side_effect=TimeoutError), search)
        self.assertEqual(sources, [])
        self.assertEqual(len(checks[0]["attempts"]), 3)
        self.assertEqual(checks[0]["attempts"][0]["status"], "审核失败")
