"""运行健康判定的单元测试（纯逻辑，不联网）。"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "qdii"))

import health  # noqa: E402


class TestClassify(unittest.TestCase):
    def test_all_ok(self):
        self.assertEqual(health.classify(58, 58, 0), "ok")

    def test_few_failures_is_partial(self):
        # 58 只：阈值 = max(3, 5.8) = 6，5 只以内只记录不告警
        for failed in (1, 2, 5):
            with self.subTest(failed=failed):
                self.assertEqual(health.classify(58, 58 - failed, failed), "partial")

    def test_threshold_reached_is_failed(self):
        self.assertEqual(health.classify(58, 52, 6), "failed")

    def test_total_failure(self):
        self.assertEqual(health.classify(58, 0, 58), "failed")
        self.assertEqual(health.classify(0, 0, 0), "failed")


class TestRatio(unittest.TestCase):
    def test_large_sample_ratio(self):
        # 200 只：阈值 20
        self.assertEqual(health.classify(200, 181, 19), "partial")
        self.assertEqual(health.classify(200, 180, 20), "failed")


class TestShouldAlert(unittest.TestCase):
    def test_alert_on_failed(self):
        self.assertTrue(health.should_alert("failed"))

    def test_no_alert_on_partial(self):
        self.assertFalse(health.should_alert("partial"))
        self.assertFalse(health.should_alert("ok"))

    def test_alert_on_stale(self):
        self.assertTrue(health.should_alert("ok", stale=True))


class TestMessage(unittest.TestCase):
    def test_contains_counts_and_errors(self):
        msg = health.build_message("2026-11-08", "failed", 58, 55, 3, 31.2,
                                   [("018967", "te", "HTTPError: 429")])
        self.assertIn("告警", msg)
        self.assertIn("55/58", msg)
        self.assertIn("018967", msg)

    def test_truncates_many_errors(self):
        errs = [(f"00000{i}", "te", "x") for i in range(15)]
        msg = health.build_message("2026-11-08", "failed", 58, 43, 15, 30, errs)
        self.assertIn("另有 5 条", msg)


if __name__ == "__main__":
    unittest.main(verbosity=2)
