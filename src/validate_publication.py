"""Validate the serialized USA bundle consumed by the directory importer."""

import argparse
import json
from pathlib import Path

# The current employer aggregate contract. New fields require an explicit
# review before they can enter a public bundle.
COMPANY_TEXT_FIELDS = frozenset({
    "company_name", "company_slug", "country", "country_code", "country_slug",
    "industry", "location", "location_slug", "source", "source_url",
    "sponsor_type", "tags", "visa_program",
})
COMPANY_FIELDS = COMPANY_TEXT_FIELDS | {"filing_count", "top_job_titles"}


def validate_company(record: object, filename: str) -> None:
    if not isinstance(record, dict) or record.keys() != COMPANY_FIELDS:
        raise ValueError(f"Unexpected company record fields in {filename}")
    titles = record["top_job_titles"]
    if (
        any(not isinstance(record[key], str) for key in COMPANY_TEXT_FIELDS)
        or type(record["filing_count"]) is not int
        or record["filing_count"] < 1
        or not isinstance(titles, list)
        or any(not isinstance(title, str) for title in titles)
    ):
        raise ValueError(f"Unexpected company record values in {filename}")


def validate(directory: Path) -> tuple[int, int]:
    def load(name: str) -> dict:
        return json.loads((directory / name).read_text(encoding="utf-8"))

    manifest = load("manifest.json")
    dataset = load("usa-sponsors.json")
    chunks = manifest["chunks"]
    shared = ("version", "country", "countryCode", "fiscalYear", "quarter")
    if manifest["countryCode"] != "US" or any(
        manifest[field] != dataset[field]
        for field in ("version", "fiscalYear", "quarter", "generatedAt", "source", "sourceUrl", "totalFilings")
    ):
        raise ValueError("Manifest and full dataset metadata differ")
    if not chunks or len(chunks) != manifest["chunkCount"]:
        raise ValueError("Invalid manifest chunk count")

    records = []
    names = set()
    for index, entry in enumerate(chunks, start=1):
        name = f"usa-{index:03d}.json"
        if entry["index"] != index or entry["file"] != name:
            raise ValueError("Unexpected manifest chunk identity")
        chunk = load(name)
        companies = chunk["companies"]
        if (
            any(chunk[field] != manifest[field] for field in shared)
            or chunk["chunk"] != index
            or chunk["chunkCount"] != len(chunks)
            or chunk["chunkSize"] != manifest["chunkSize"]
            or not (0 < len(companies) <= manifest["chunkSize"])
            or chunk["recordCount"] != len(companies)
            or entry["recordCount"] != len(companies)
        ):
            raise ValueError(f"Inconsistent metadata or count in {name}")
        for record in companies:
            validate_company(record, name)
        records.extend(companies)
        names.add(name)

    if {file.name for file in directory.glob("usa-[0-9][0-9][0-9].json")} != names:
        raise ValueError("Bundle contains stale or missing numbered chunks")
    if (
        len(records) != manifest["totalCompanies"]
        or len(records) != dataset["totalCompanies"]
        or records != dataset["companies"]
    ):
        raise ValueError("Chunk contents do not match the full dataset")
    return len(chunks), len(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    count, records = validate(parser.parse_args().directory)
    print(f"Validated {records:,} records across {count} chunks")
