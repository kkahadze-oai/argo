#!/usr/bin/env python3
"""Build an audited Russian-English-Mingrelian Gal phrase asset."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path


OUTPUT_FIELDS = ("russian", "english", "mingrelian")
REVIEW_FIELDS = (
    "source_row",
    "russian_sha256",
    "russian",
    "english",
    "mingrelian",
    "status",
    "qa_note",
)
VALID_STATUSES = {"approved", "review"}


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read_source(path: Path) -> list[tuple[int, str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t")
        rows = list(reader)
    if not rows or [cell.strip().casefold() for cell in rows[0][:2]] != [
        "russian",
        "mingrelian",
    ]:
        raise ValueError("Expected Russian/Mingrelian header")
    parsed = []
    for source_row, parts in enumerate(rows[1:], start=2):
        if len(parts) < 2:
            raise ValueError(f"Malformed source row {source_row}")
        russian, mingrelian = parts[0].strip(), parts[1].strip()
        if not russian or not mingrelian:
            raise ValueError(f"Blank source value at row {source_row}")
        parsed.append((source_row, russian, mingrelian))
    return parsed


def _read_translations(path: Path) -> dict[int, dict[str, object]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("Translation payload must be a JSON list")
    records: dict[int, dict[str, object]] = {}
    for record in payload:
        source_row = int(record["source_row"])
        if source_row in records:
            raise ValueError(f"Duplicate translation for source row {source_row}")
        records[source_row] = record
    return records


def build_trilingual(
    source_path: Path,
    translations_path: Path,
    output_path: Path,
    review_path: Path,
) -> dict[str, int]:
    source_rows = _read_source(source_path)
    translations = _read_translations(translations_path)
    expected_rows = {source_row for source_row, _, _ in source_rows}
    unexpected = sorted(set(translations) - expected_rows)
    if unexpected:
        raise ValueError(f"Unexpected translation source rows: {unexpected}")

    output_rows = []
    review_rows = []
    statuses: Counter[str] = Counter()
    for source_row, russian, mingrelian in source_rows:
        record = translations.get(source_row)
        if record is None:
            raise ValueError(f"Missing translation for source row {source_row}")
        if record.get("russian_sha256") != _sha256(russian):
            raise ValueError(f"Russian hash mismatch for source row {source_row}")
        english = str(record.get("english") or "").strip()
        if not english or any(character in english for character in ("\t", "\r", "\n")):
            raise ValueError(f"Invalid English translation for source row {source_row}")
        status = str(record.get("status") or "").strip()
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid status for source row {source_row}: {status!r}")
        qa_note = str(record.get("qa_note") or "").strip()

        output_rows.append(
            {"russian": russian, "english": english, "mingrelian": mingrelian}
        )
        review_rows.append(
            {
                "source_row": source_row,
                "russian_sha256": _sha256(russian),
                "russian": russian,
                "english": english,
                "mingrelian": mingrelian,
                "status": status,
                "qa_note": qa_note,
            }
        )
        statuses[status] += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_FIELDS, delimiter="\t")
        writer.writeheader()
        writer.writerows(output_rows)
    with review_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REVIEW_FIELDS, delimiter="\t")
        writer.writeheader()
        writer.writerows(review_rows)

    return {
        "rows": len(output_rows),
        "approved": statuses["approved"],
        "review": statuses["review"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--translations", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--review-output", type=Path, required=True)
    args = parser.parse_args()
    counts = build_trilingual(
        args.source,
        args.translations,
        args.output,
        args.review_output,
    )
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()

