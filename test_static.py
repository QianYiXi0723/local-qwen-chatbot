import unittest

import app as m


class TestStatic(unittest.TestCase):
    def setUp(self):
        m.app.config["TESTING"] = True
        self.client = m.app.test_client()

    def test_marked_js_is_served(self):
        resp = self.client.get("/marked.min.js")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"marked", resp.data[:500])


if __name__ == "__main__":
    unittest.main()
