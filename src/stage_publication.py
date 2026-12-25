"""Review a local, isolated directory bundle without publishing it."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from src.validate_publication import COMPANY_FIELDS, validate


def public_export_allowed(grant: object, as_of: datetime) -> bool:
    if not isinstance(grant, dict):
        return False
    if grant.get("sourceId") != "us-oflc-lca" or grant.get("decision") != "approved":
        return False
    if not all(isinstance(grant.get(key), str) and grant[key].strip()
               for key in ("custodian", "reviewer", "termsUrl", "attribution")):
        return False
    if grant["custodian"].strip().casefold() == grant["reviewer"].strip().casefold():
        return False
    fields = grant.get("allowedFields")
    if not isinstance(fields, list) or not all(isinstance(field, str) for field in fields):
        return False
    try:
        terms_url = grant["termsUrl"]
        if any(character.isspace() or ord(character) < 32 for character in terms_url):
            return False
        terms = urlsplit(terms_url)
        if terms.scheme != "https" or not terms.hostname or terms.username or terms.password:
            return False
        reviewed_at = datetime.fromisoformat(grant["reviewedAt"])
        expires_at = datetime.fromisoformat(grant["expiresAt"])
        return COMPANY_FIELDS.issubset(fields) and reviewed_at <= as_of < expires_at
    except (KeyError, TypeError, ValueError):
        return False


def count_status(previous_count: int, current_count: int) -> str:
    if previous_count <= 0 or current_count < 0:
        return "NOT_COMPARABLE"
    if current_count * 100 <= previous_count * 60:
        return "HOLD"
    if current_count * 100 <= previous_count * 80:
        return "WARN"
    return "PASS"


def review(bundle: Path, previous: Path, grant: object, attempted_at: datetime) -> dict:
    if bundle.resolve() == previous.resolve():
        raise ValueError("Use separate candidate and last-good directories")
    _, current_count = validate(bundle)
    _, previous_count = validate(previous)
    current = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    last_good = json.loads((previous / "manifest.json").read_text(encoding="utf-8"))
    comparable = all(current[key] == last_good[key]
                     for key in ("countryCode", "source", "fiscalYear", "quarter"))
    comparison = count_status(previous_count, current_count) if comparable else "NOT_COMPARABLE"
    allowed = public_export_allowed(grant, attempted_at)
    return {
        "country": current["countryCode"],
        "attemptedAt": attempted_at.isoformat(),
        "completedAt": datetime.now(timezone.utc).isoformat(),
        "candidateVersion": current["version"],
        "candidateCount": current_count,
        "lastGoodVersion": last_good["version"],
        "lastGoodCount": previous_count,
        "countStatus": comparison,
        "rightsStatus": "APPROVED" if allowed else "HOLD",
        "decision": "REVIEW" if allowed and comparison != "HOLD" else "HOLD",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("--rights", type=Path)
    args = parser.parse_args()
    attempted_at = datetime.now(timezone.utc)
    rights = json.loads(args.rights.read_text(encoding="utf-8")) if args.rights else {}
    result = review(args.bundle, args.previous, rights, attempted_at)
    print(json.dumps(result))
    raise SystemExit(2 if result["decision"] == "HOLD" else 0)
