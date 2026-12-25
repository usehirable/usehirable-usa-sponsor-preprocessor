import json
import unittest
from pathlib import Path

from src.validate_publication import validate_company


class CompanyPublicationTests(unittest.TestCase):
    def setUp(self):
        self.company = json.loads(Path("dist/usa-001.json").read_text())["companies"][0]

    def test_accepts_current_company_aggregate(self):
        validate_company(self.company, "fixture.json")

    def test_rejects_an_extra_field_without_echoing_its_value(self):
        self.company["worker_email"] = "private@example.invalid"
        with self.assertRaisesRegex(ValueError, "^Unexpected company record fields in fixture.json$"):
            validate_company(self.company, "fixture.json")

    def test_rejects_structured_content_in_an_allowed_string_list(self):
        self.company["top_job_titles"] = [{"worker_email": "private@example.invalid"}]
        with self.assertRaisesRegex(ValueError, "^Unexpected company record values in fixture.json$"):
            validate_company(self.company, "fixture.json")


if __name__ == "__main__":
    unittest.main()
