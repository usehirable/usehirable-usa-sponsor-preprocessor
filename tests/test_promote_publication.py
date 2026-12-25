import hashlib
import json
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from src.promote_publication import promote
from src.validate_publication import COMPANY_FIELDS


class PromotionTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.release = self.root / "releases" / "fixture"
        source = Path(__file__).resolve().parents[1] / "dist"
        manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
        self.release.mkdir(parents=True)
        for filename in ["manifest.json", "usa-sponsors.json",
                         *(entry["file"] for entry in manifest["chunks"])]:
            shutil.copyfile(source / filename, self.release / filename)
        self.pointer = self.root / "current.json"
        self.pointer.write_text('{"buildId":"last-good"}', encoding="utf-8")
        self.approval = {
            "author": "Fixture author", "reviewer": "Fixture reviewer", "decision": "approved",
            "buildId": "fixture", "activateAt": "2026-01-01T00:00:00+00:00",
            "expiresAt": "2027-01-01T00:00:00+00:00",
            "files": {file.name: hashlib.sha256(file.read_bytes()).hexdigest()
                      for file in self.release.iterdir()},
        }
        self.rights = {
            "sourceId": "us-oflc-lca", "decision": "approved", "custodian": "Fixture custodian",
            "reviewer": "Fixture rights reviewer", "termsUrl": "https://example.org/terms",
            "attribution": "Synthetic approval", "allowedFields": sorted(COMPANY_FIELDS),
            "reviewedAt": self.approval["activateAt"], "expiresAt": self.approval["expiresAt"],
        }
        self.now = datetime(2026, 6, 1, tzinfo=timezone.utc)

    def promote(self):
        return promote(self.root, "fixture", self.approval, self.rights, self.now)

    def test_promotes_only_after_validating_complete_reviewed_release(self):
        result = self.promote()
        self.assertEqual(json.loads(self.pointer.read_text()), result)
        self.assertEqual(result["buildId"], "fixture")
        manifest = json.loads((self.release / "manifest.json").read_text())
        self.assertEqual(result["countryTotal"], manifest["totalCompanies"])

    def test_missing_chunk_leaves_prior_release_readable(self):
        (self.release / "usa-001.json").unlink()
        with self.assertRaises(FileNotFoundError):
            self.promote()
        self.assertEqual(json.loads(self.pointer.read_text()), {"buildId": "last-good"})

    def test_rejects_modified_bytes_and_same_person_approval(self):
        with (self.release / "manifest.json").open("a") as handle:
            handle.write("\n")
        with self.assertRaisesRegex(ValueError, "approved hashes"):
            self.promote()
        self.approval["reviewer"] = " fixture AUTHOR "
        with self.assertRaisesRegex(ValueError, "independent"):
            self.promote()
        self.assertEqual(json.loads(self.pointer.read_text()), {"buildId": "last-good"})
