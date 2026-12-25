"""Activate a reviewed US directory bundle in an isolated publication store."""

import argparse
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from src.stage_publication import public_export_allowed
from src.validate_publication import validate


def promote(store: Path, build_id: str, approval: dict, rights: dict, now: datetime) -> dict:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", build_id):
        raise ValueError("Invalid build ID")
    author = approval.get("author")
    reviewer = approval.get("reviewer")
    if (not isinstance(author, str) or not author.strip() or
            not isinstance(reviewer, str) or not reviewer.strip() or
            author.strip().casefold() == reviewer.strip().casefold() or
            approval.get("buildId") != build_id or approval.get("decision") != "approved"):
        raise ValueError("An independent approval for this build is required")
    if not datetime.fromisoformat(approval["activateAt"]) <= now < datetime.fromisoformat(approval["expiresAt"]):
        raise ValueError("Approval is outside its activation window")
    if not public_export_allowed(rights, now):
        raise ValueError("Source rights do not authorize publication")

    directory = store / "releases" / build_id
    store_path = store.resolve()
    if directory.resolve() != store_path / "releases" / build_id:
        raise ValueError("Release must use its own versioned directory")
    lock = store / ".promotion-lock"
    lock.mkdir()
    pointer_temp = None
    try:
        files = sorted(directory.iterdir())
        if any(file.is_symlink() or not file.is_file() for file in files):
            raise ValueError("Release files must be regular files")
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        chunk_count, company_count = validate(directory)
        expected_names = {"manifest.json", "usa-sponsors.json"}
        expected_names.update(f"usa-{index:03d}.json" for index in range(1, chunk_count + 1))
        if {file.name for file in files} != expected_names:
            raise ValueError("Unexpected files in reviewed release")
        hashes = {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in files}
        if hashes != approval.get("files"):
            raise ValueError("Release files differ from the approved hashes")

        pointer = {
            "buildId": build_id,
            "country": "US",
            "countryTotal": company_count,
            "completedAt": now.isoformat(),
            "source": manifest["source"],
            "files": hashes,
        }
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=store, delete=False) as handle:
            pointer_temp = Path(handle.name)
            json.dump(pointer, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(pointer_temp, store / "current.json")
        return pointer
    finally:
        if pointer_temp is not None:
            pointer_temp.unlink(missing_ok=True)
        lock.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("isolated_store", type=Path)
    parser.add_argument("build_id")
    parser.add_argument("approval", type=Path)
    parser.add_argument("rights", type=Path)
    args = parser.parse_args()
    result = promote(
        args.isolated_store, args.build_id,
        json.loads(args.approval.read_text(encoding="utf-8")),
        json.loads(args.rights.read_text(encoding="utf-8")),
        datetime.now(timezone.utc),
    )
    print(json.dumps(result))
