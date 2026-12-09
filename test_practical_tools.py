import unittest

import agent


class TestPracticalTools(unittest.TestCase):
    def test_random_choice(self):
        out = agent.run_tool("random_choice", {"options": "苹果,香蕉,橘子"})
        self.assertTrue(any(x in out for x in ["苹果", "香蕉", "橘子"]))

    def test_random_choice_requires_two(self):
        out = agent.run_tool("random_choice", {"options": "只有一个"})
        self.assertIn("至少", out)

    def test_random_password(self):
        out = agent.run_tool("random_password", {"length": "12"})
        self.assertEqual(len(out), 12)
        self.assertTrue(any(c.isalpha() for c in out))
        self.assertTrue(any(c.isdigit() for c in out))

    def test_password_bounds(self):
        out = agent.run_tool("random_password", {"length": "999"})
        self.assertIn("范围", out)

    def test_weight_kg_to_lb(self):
        out = agent.run_tool("convert_weight",
                             {"value": "1", "from_unit": "kg", "to_unit": "lb"})
        self.assertIn("2.2", out)

    def test_duration_hour_to_min(self):
        out = agent.run_tool("convert_duration",
                             {"value": "2", "from_unit": "h", "to_unit": "min"})
        self.assertIn("120", out)

    def test_all_in_schema(self):
        names = [t["function"]["name"] for t in agent.TOOLS]
        for n in ["random_choice", "random_password", "convert_weight", "convert_duration"]:
            self.assertIn(n, names)


if __name__ == "__main__":
    unittest.main()
