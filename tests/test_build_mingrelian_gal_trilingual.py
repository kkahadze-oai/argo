import csv
import hashlib
import json
from pathlib import Path

import pytest

from scripts.build_mingrelian_gal_trilingual import build_trilingual


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_build_trilingual_preserves_source_rows_and_adds_english(tmp_path: Path) -> None:
    source = tmp_path / "gal.tsv"
    source.write_text(
        "Russian\tMingrelian\n"
        "Я здесь\tთაქჷ ვორექჷ\n"
        "Я Вано\tმა ვორექჷ ვანო\n",
        encoding="utf-8",
    )
    translations = tmp_path / "translations.json"
    translations.write_text(
        json.dumps(
            [
                {
                    "source_row": 2,
                    "russian_sha256": _sha("Я здесь"),
                    "english": "I am here",
                    "status": "approved",
                    "qa_note": "",
                },
                {
                    "source_row": 3,
                    "russian_sha256": _sha("Я Вано"),
                    "english": "I am Vano",
                    "status": "review",
                    "qa_note": "Russian present-tense copula is implicit.",
                },
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    output = tmp_path / "gal_trilingual.tsv"
    review = tmp_path / "gal_trilingual_review.tsv"
    counts = build_trilingual(source, translations, output, review)

    with output.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    assert rows == [
        {"russian": "Я здесь", "english": "I am here", "mingrelian": "თაქჷ ვორექჷ"},
        {"russian": "Я Вано", "english": "I am Vano", "mingrelian": "მა ვორექჷ ვანო"},
    ]
    assert counts == {"rows": 2, "approved": 1, "review": 1}
    assert "Russian present-tense copula is implicit." in review.read_text(encoding="utf-8")


def test_build_trilingual_rejects_missing_translation(tmp_path: Path) -> None:
    source = tmp_path / "gal.tsv"
    source.write_text("Russian\tMingrelian\nЯ здесь\tთაქჷ ვორექჷ\n", encoding="utf-8")
    translations = tmp_path / "translations.json"
    translations.write_text("[]", encoding="utf-8")

    with pytest.raises(ValueError, match="Missing translation for source row 2"):
        build_trilingual(
            source,
            translations,
            tmp_path / "output.tsv",
            tmp_path / "review.tsv",
        )
