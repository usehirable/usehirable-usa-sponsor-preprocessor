"""Validate the serialized USA bundle consumed by the directory importer."""

import argparse
import json
from pathlib import Path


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
