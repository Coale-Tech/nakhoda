"""The shared severity words and bands every dashboard payload is built from."""

from __future__ import annotations

import unittest

from nakhoda.intelligence.shared_metrics import (
    SEVERITIES,
    cash_runway_severity,
    health_severity,
    normalize_severity,
    risk_severity,
)


class TestSharedMetrics(unittest.TestCase):
    def test_normalize_maps_every_spelling_to_the_wire_vocabulary(self):
        for raw, want in {
            "Critical": "critical", "RED": "critical", "warn": "medium", "Watch": "medium",
            "amber": "medium", "ok": "none", "green": "none", "info": "low", None: "none", "weird": "none",
        }.items():
            self.assertEqual(normalize_severity(raw), want)
            self.assertIn(normalize_severity(raw), SEVERITIES)

    def test_risk_bands_match_the_risk_page(self):
        self.assertEqual([risk_severity(s) for s in (0, 25, 26, 50, 51, 75, 76, 100)],
                         ["low", "low", "medium", "medium", "high", "high", "critical", "critical"])

    def test_health_score_zero_is_critical_not_fine(self):
        self.assertEqual(health_severity(0), "critical")
        self.assertEqual(health_severity(85), "none")

    def test_overdrawn_cash_is_critical_whatever_the_runway(self):
        self.assertEqual(cash_runway_severity(-246_351, 12), "critical")
        self.assertEqual(cash_runway_severity(1_000, 2), "critical")
        self.assertEqual(cash_runway_severity(1_000, 5), "high")
        self.assertEqual(cash_runway_severity(1_000, 24), "none")


if __name__ == "__main__":
    unittest.main()
