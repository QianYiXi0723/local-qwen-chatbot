import unittest

import agent


class TestMoreTools(unittest.TestCase):
    def test_count_chars(self):
        out = agent.run_tool("count_chars", {"text": "你好abc 世界"})
        self.assertIn("字符", out)
        self.assertIn("汉字", out)

    def test_count_chars_empty(self):
        out = agent.run_tool("count_chars", {})
        self.assertIn("未提供", out)

    def test_temperature_c_to_f(self):
        out = agent.run_tool("convert_temperature",
                             {"value": "100", "from_unit": "C", "to_unit": "F"})
        self.assertIn("212", out)

    def test_temperature_f_to_c(self):
        out = agent.run_tool("convert_temperature",
                             {"value": "32", "from_unit": "F", "to_unit": "C"})
        self.assertIn("0", out)

    def test_length_km_to_m(self):
        out = agent.run_tool("convert_length",
                             {"value": "2", "from_unit": "km", "to_unit": "m"})
        self.assertIn("2000", out)

    def test_length_unknown_unit(self):
        out = agent.run_tool("convert_length",
                             {"value": "1", "from_unit": "kg", "to_unit": "m"})
        self.assertIn("不支持", out)

    def test_tools_schema_has_all(self):
        names = [t["function"]["name"] for t in agent.TOOLS]
        for n in ["get_current_time", "calculate", "count_chars",
                  "convert_temperature", "convert_length"]:
            self.assertIn(n, names)


if __name__ == "__main__":
    unittest.main()
