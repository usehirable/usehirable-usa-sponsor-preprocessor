import unittest
from datetime import datetime, timezone

from src.stage_publication import count_status, public_export_allowed
from src.validate_publication import COMPANY_FIELDS


class StagePublicationTests(unittest.TestCase):
    def setUp(self):
        self.at = datetime(2026, 12, 25, tzinfo=timezone.utc)
        self.approval = {
            "sourceId": "us-oflc-lca",
            "decision": "approved",
            "custodian": "fixture-custodian",
            "reviewer": "fixture-reviewer",
            "termsUrl": "https://terms.example.test/source",
            "attribution": "Fixture source",
            "reviewedAt": "2026-12-01T00:00:00+00:00",
            "expiresAt": "2027-01-01T00:00:00+00:00",
            "allowedFields": sorted(COMPANY_FIELDS),
        }

    def test_requires_a_live_independent_approval_covering_exported_fields(self):
        self.assertTrue(public_export_allowed(self.approval, self.at))
        self.assertFalse(public_export_allowed({}, self.at))
        for patch in [
            {"decision": "pending"},
            {"reviewer": "fixture-custodian"},
            {"expiresAt": self.at.isoformat()},
            {"reviewedAt": "2027-02-01T00:00:00+00:00"},
            {"allowedFields": ["company_name"]},
        ]:
            with self.subTest(patch=patch):
                self.assertFalse(public_export_allowed({**self.approval, **patch}, self.at))

    def test_warns_at_twenty_percent_and_holds_at_forty(self):
        for current, expected in [(81, "PASS"), (80, "WARN"), (61, "WARN"), (60, "HOLD"), (0, "HOLD")]:
            with self.subTest(current=current):
                self.assertEqual(count_status(100, current), expected)
        self.assertEqual(count_status(0, 0), "NOT_COMPARABLE")
