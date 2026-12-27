import unittest
from datetime import datetime, timedelta, timezone

from bind import bind_nonce
from bot import acceptable, is_geo, score_candidate

NOW = datetime(2026, 12, 28, tzinfo=timezone.utc)


class TestStrategy(unittest.TestCase):
    def test_nonce_shape(self):
        n = bind_nonce("predicted-predictions-week-01", "acct", "agt_x")
        self.assertTrue(n.startswith("mf1:"))
        self.assertEqual(len(n), 44)

    def test_accepts_near_certain(self):
        self.assertTrue(acceptable(0.99, 0.991, 0.002,
                                   NOW + timedelta(days=3), NOW))

    def test_rejects_satellite(self):
        self.assertFalse(acceptable(0.90, 0.904, 0.004,
                                    NOW + timedelta(days=3), NOW))

    def test_rejects_wide_spread(self):
        self.assertFalse(acceptable(0.99, 0.996, 0.02,
                                    NOW + timedelta(days=3), NOW))

    def test_rejects_after_deadline(self):
        self.assertFalse(acceptable(0.99, 0.991, 0.002,
                                    NOW + timedelta(days=10), NOW))

    def test_geo_detection(self):
        self.assertTrue(is_geo("US strike Cuba by Jan 1?"))
        self.assertFalse(is_geo("BTC above 35k on Jan 1?"))

    def test_score_prefers_cheap_safe(self):
        self.assertGreater(score_candidate(0.98, 0.981, 0.002, 3),
                           score_candidate(0.99, 0.996, 0.008, 3))


if __name__ == "__main__":
    unittest.main()
