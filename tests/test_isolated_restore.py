import json
import shutil
import tempfile
import unittest
from pathlib import Path

from src.validate_publication import validate


class IsolatedRestoreTests(unittest.TestCase):
    def test_restores_manifest_and_every_chunk_after_a_failed_refresh(self):
        source = Path(__file__).resolve().parents[1] / "dist"
        manifest = json.loads((source / "manifest.json").read_text())
        files = ["manifest.json", "usa-sponsors.json", *(row["file"] for row in manifest["chunks"])]
        expected = (manifest["chunkCount"], manifest["totalCompanies"])

        with tempfile.TemporaryDirectory(prefix="uh-directory-restore-") as folder:
            backup = Path(folder) / "backup"
            active = Path(folder) / "active"
            backup.mkdir()
            for name in files:
                shutil.copyfile(source / name, backup / name)
            self.assertEqual(validate(backup), expected)

            shutil.copytree(backup, active)
            (active / files[-1]).unlink()
            with self.assertRaises(FileNotFoundError):
                validate(active)
            self.assertEqual(validate(backup), expected)

            (active / "manifest.json").replace(active / "failed-manifest.json")
            for name in files[:-1]:
                self.assertFalse((source / name).samefile(backup / name))
            for name in files:
                shutil.copyfile(backup / name, active / name)
                self.assertEqual((active / name).read_bytes(), (backup / name).read_bytes())
            self.assertEqual(validate(active), expected)


if __name__ == "__main__":
    unittest.main()
