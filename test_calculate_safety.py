import unittest

import agent


class TestCalculateSafety(unittest.TestCase):
    def test_power_operator_blocked(self):
        """** 会产生超大整数导致 DoS，必须拒绝。"""
        out = agent.run_tool("calculate", {"expression": "9**9"})
        self.assertIn("不支持", out)

    def test_normal_arithmetic_still_works(self):
        self.assertEqual(agent.run_tool("calculate", {"expression": "2+3*4"}), "14")

    def test_division_by_zero_is_reported(self):
        out = agent.run_tool("calculate", {"expression": "1/0"})
        self.assertIn("计算失败", out)


if __name__ == "__main__":
    unittest.main()
