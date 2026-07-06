#!/usr/bin/env python3
"""Audit held-out Mingrelian rows for exact overlap with runtime evidence."""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable


PAIR_LANGUAGES = ("english", "georgian", "russian")
RUNTIME_FILENAMES = (
    "sentence_pairs.tsv",
    "parallel_pairs.tsv",
    "master-lexicon-mkhedruli.csv",
    "gal.tsv",
    "gal_trilingual.tsv",
    "kk.tsv",
    "translation_overrides.tsv",
)
SOURCE_FAMILY_POLICY = (
    "Zero exact normalized overlap is necessary but does not itself prove "
    "source-family independence; reserve entire source families outside runtime "
    "for independent held-out evaluation."
)


def _normal(value: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", value or "").strip()).casefold()


def _row_value(row: dict[str, str], language: str) -> str:
    """Prefer normalized held-out columns while accepting provenance-preserving originals."""
    return row.get(language, "") or row.get("original_" + language, "")


def _insert_pair(
    pairs: dict[tuple[str, str, str], set[str]],
    sides: dict[str, dict[str, set[str]]],
    mingrelian: str,
    other_language: str,
    other_text: str,
    source: str,
) -> None:
    mingrelian_value = _normal(mingrelian)
    other_value = _normal(other_text)
    language = _normal(other_language).replace("-", "_").replace(" ", "_")
    if not mingrelian_value or not other_value or language not in PAIR_LANGUAGES:
        return
    pairs[(mingrelian_value, language, other_value)].add(source)
    sides["mingrelian"][mingrelian_value].add(source)
    sides[language][other_value].add(source)


def _read_dict_rows(path: Path, delimiter: str) -> Iterable[dict[str, str]]:
    if not path.exists():
        return ()
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return tuple(
            {
                _normal(key).replace("-", "_").replace(" ", "_"): value
                for key, value in row.items()
                if key is not None
            }
            for row in csv.DictReader(file, delimiter=delimiter)
        )


def _read_two_column_tsv(path: Path, left_header: str, right_header: str) -> Iterable[tuple[str, str]]:
    if not path.exists():
        return ()
    rows: list[tuple[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        for parts in csv.reader(file, delimiter="\t"):
            if len(parts) < 2:
                continue
            if (_normal(parts[0]), _normal(parts[1])) == (left_header, right_header):
                continue
            rows.append((parts[0], parts[1]))
    return rows


def load_runtime_indexes(
    runtime_root: Path,
    extra_runtime_override_paths: Iterable[Path] = (),
) -> tuple[dict[tuple[str, str, str], set[str]], dict[str, dict[str, set[str]]]]:
    pairs: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    sides: dict[str, dict[str, set[str]]] = {
        language: defaultdict(set) for language in ("mingrelian", *PAIR_LANGUAGES)
    }

    for mingrelian, english in _read_two_column_tsv(
        runtime_root / "sentence_pairs.tsv", "mingrelian", "english"
    ):
        _insert_pair(pairs, sides, mingrelian, "english", english, "sentence_pairs")

    for row in _read_dict_rows(runtime_root / "parallel_pairs.tsv", "\t"):
        _insert_pair(
            pairs,
            sides,
            row.get("low_resource", "") or row.get("mingrelian", ""),
            "georgian",
            row.get("georgian", ""),
            "parallel_pairs:" + (row.get("source_id", "") or "unknown"),
        )

    for row in _read_dict_rows(runtime_root / "master-lexicon-mkhedruli.csv", ","):
        for field in ("headword", "headword_raw"):
            _insert_pair(
                pairs,
                sides,
                row.get(field, ""),
                "english",
                row.get("translation", ""),
                "master-lexicon-mkhedruli:" + field,
            )

    for russian, mingrelian in _read_two_column_tsv(runtime_root / "gal.tsv", "russian", "mingrelian"):
        _insert_pair(pairs, sides, mingrelian, "russian", russian, "gal")

    for row in _read_dict_rows(runtime_root / "gal_trilingual.tsv", "\t"):
        for language in ("english", "russian"):
            _insert_pair(
                pairs,
                sides,
                row.get("mingrelian", ""),
                language,
                row.get(language, ""),
                "gal_trilingual:" + language,
            )

    for row in _read_dict_rows(runtime_root / "kk.tsv", "\t"):
        _insert_pair(pairs, sides, row.get("word", ""), "russian", row.get("russian_def", ""), "kk:russian_def")
        _insert_pair(pairs, sides, row.get("word", ""), "georgian", row.get("georgian_def", ""), "kk:georgian_def")

    override_paths = [runtime_root / "translation_overrides.tsv", *extra_runtime_override_paths]
    for override_path in override_paths:
        for row in _read_dict_rows(override_path, "\t"):
            source_language = _normal(row.get("source_language", "")).replace("-", "_").replace(" ", "_")
            target_language = _normal(row.get("target_language", "")).replace("-", "_").replace(" ", "_")
            source_label = "translation_overrides:" + str(override_path)
            if source_language == "mingrelian":
                _insert_pair(
                    pairs,
                    sides,
                    row.get("source_text", ""),
                    target_language,
                    row.get("target_text", ""),
                    source_label,
                )
            elif target_language == "mingrelian":
                _insert_pair(
                    pairs,
                    sides,
                    row.get("target_text", ""),
                    source_language,
                    row.get("source_text", ""),
                    source_label,
                )
    return pairs, sides


def _dataset_rows(dataset_path: Path) -> list[dict[str, str]]:
    delimiter = "\t" if dataset_path.suffix.casefold() == ".tsv" else ","
    with dataset_path.open("r", encoding="utf-8-sig", newline="") as file:
        return [
            {
                _normal(key).replace("-", "_").replace(" ", "_"): value
                for key, value in row.items()
                if key is not None
            }
            for row in csv.DictReader(file, delimiter=delimiter)
        ]


def audit_dataset(
    dataset_path: Path,
    runtime_pairs: dict[tuple[str, str, str], set[str]],
    runtime_sides: dict[str, dict[str, set[str]]],
) -> dict[str, Any]:
    rows = _dataset_rows(dataset_path)
    pair_matches: list[dict[str, Any]] = []
    side_matches: list[dict[str, Any]] = []
    evaluated_pairs: set[str] = set()

    for row_number, row in enumerate(rows, start=2):
        mingrelian = _row_value(row, "mingrelian")
        normalized_mingrelian = _normal(mingrelian)
        if normalized_mingrelian in runtime_sides["mingrelian"]:
            side_matches.append(
                {
                    "row_number": row_number,
                    "language": "mingrelian",
                    "text": mingrelian,
                    "runtime_sources": sorted(runtime_sides["mingrelian"][normalized_mingrelian]),
                }
            )
        for language in PAIR_LANGUAGES:
            text = _row_value(row, language)
            if not text:
                continue
            evaluated_pairs.add("mingrelian-" + language)
            normalized_text = _normal(text)
            if normalized_text in runtime_sides[language]:
                side_matches.append(
                    {
                        "row_number": row_number,
                        "language": language,
                        "text": text,
                        "runtime_sources": sorted(runtime_sides[language][normalized_text]),
                    }
                )
            runtime_sources = runtime_pairs.get((normalized_mingrelian, language, normalized_text))
            if runtime_sources:
                pair_matches.append(
                    {
                        "row_number": row_number,
                        "source_id": row.get("source_id", ""),
                        "language_pair": "mingrelian-" + language,
                        "mingrelian": mingrelian,
                        language: text,
                        "runtime_sources": sorted(runtime_sources),
                    }
                )

    return {
        "dataset_path": str(dataset_path),
        "row_count": len(rows),
        "audited_language_pairs": sorted(evaluated_pairs),
        "exact_normalized_row_overlap_count": len(pair_matches),
        "exact_normalized_side_overlap_count": len(side_matches),
        "contaminated": bool(pair_matches),
        "exact_normalized_row_matches": pair_matches,
        "exact_normalized_side_matches": side_matches,
    }


def run_audit(
    runtime_root: Path,
    held_out_paths: Iterable[Path],
    extra_runtime_override_paths: Iterable[Path] = (),
) -> dict[str, Any]:
    extra_runtime_override_paths = tuple(extra_runtime_override_paths)
    runtime_pairs, runtime_sides = load_runtime_indexes(runtime_root, extra_runtime_override_paths)
    datasets = [audit_dataset(path, runtime_pairs, runtime_sides) for path in held_out_paths]
    return {
        "policy": "exact NFC, casefolded, whitespace-normalized bilingual runtime-row overlap",
        "source_family_policy": SOURCE_FAMILY_POLICY,
        "runtime_root": str(runtime_root),
        "runtime_files_scanned": [
            filename for filename in RUNTIME_FILENAMES if (runtime_root / filename).exists()
        ],
        "extra_runtime_override_paths_scanned": [str(path) for path in extra_runtime_override_paths],
        "runtime_exact_pair_count": len(runtime_pairs),
        "datasets": datasets,
        "contaminated": any(dataset["contaminated"] for dataset in datasets),
    }


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check held-out Mingrelian TSV/CSV rows against an explicit runtime root.",
        epilog=SOURCE_FAMILY_POLICY,
    )
    parser.add_argument("--runtime-root", required=True, type=Path, help="Directory containing Mingrelian runtime files.")
    parser.add_argument("--held-out", required=True, type=Path, action="append", help="Held-out TSV or CSV path; repeat for multiple inputs.")
    parser.add_argument("--runtime-overrides", type=Path, action="append", default=[], help="Additional runtime-visible translation-overrides TSV path; repeat when fallback files live outside the runtime root.")
    parser.add_argument("--output", type=Path, help="Optional JSON report file; JSON is always printed to stdout.")
    parser.add_argument("--allow-overlap", action="store_true", help="Return success even when exact normalized bilingual row overlap is found.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    result = run_audit(args.runtime_root, args.held_out, args.runtime_overrides)
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    sys.stdout.write(rendered)
    return 0 if args.allow_overlap or not result["contaminated"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
