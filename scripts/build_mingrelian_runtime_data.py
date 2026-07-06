#!/usr/bin/env python3
"""Stage a reproducible historical-root Mingrelian runtime pack.

Supported audited ready assets and required columns:

* ``supplemental_mingrelian_english_lexicon_ready.tsv``:
  ``mingrelian``, ``english``, ``source_id``; optional ``mingrelian_raw``.
* ``supplemental_russian_mingrelian_lexicon_ready.tsv``:
  ``russian``, ``mingrelian``, ``source_id``.
* ``supplemental_mingrelian_georgian_pairs_ready.tsv``:
  ``mingrelian``, ``georgian``, ``source_id``; optional ``source_family``,
  ``evidence_type``, and ``domain_type``.
* ``kajaia_mingrelian_georgian_lexical_ready.tsv``:
  private, source-ready lexical pairs promoted from the pinned ARMAZI Kajaia
  context dump with source-line provenance.
* ``kawiktionary_mingrelian_georgian_lexical_runtime_ready.tsv`` and
  ``ruwiktionary_mingrelian_russian_lexical_runtime_ready.tsv``: pinned,
  row-audited dictionary definitions with revision and content provenance.
* ``enwiktionary_kaikki_mingrelian_english_lexical_ready.tsv``:
  ``mingrelian``, ``english``, ``source_id``.
* ``enwiktionary_kaikki_mingrelian_english_sentence_pairs_runtime_ready.tsv``:
  ``mingrelian``, ``english``, ``source_id``.
* ``mlc_mingrelian_english_cardinal_numerals_runtime_ready.tsv``:
  strict cardinal-number dictionary rows reparsed from the preserved MLC HTML.
* ``diacl_mingrelian_english_lexical_runtime_ready.tsv``:
  strict native-speaker wordlist rows matched to the preserved DIACL raw XML.
* ``datsemshift_mingrelian_english_lexical_runtime_ready.tsv``:
  strict source-local Mkhedruli lexical sides from pinned semantic relations.
* ``mlc_eaf_mingrelian_georgian_english_sentence_pairs_runtime_ready.tsv``:
  ``mingrelian``, ``english``, ``georgian``, ``source_id``, directional load
  flags, ready status, and rendered-page agreement.
* ``common_voice_mingrelian_english_sentence_pairs_runtime_ready.tsv``:
  plain, independently reviewed Mingrelian-English localization sentences with
  source provenance and MPL-2.0 license metadata.
* ``common_voice_spontaneous_mingrelian_english_sentence_pairs_runtime_ready.tsv``:
  plain, independently reviewed spontaneous-speech UI sentences from the same
  pinned repository, preserved as a separate source-level asset.
* ``maerchenforschung_mingrelian_georgian_paragraph_pairs_runtime_ready.tsv``:
  CC BY 4.0 paragraph alignments from pinned source XML, limited to independently
  reviewed story spans with exact source-file and commit provenance.
* ``kadmos_2023_mingrelian_georgian_fieldwork_runtime_ready.tsv``:
  CC BY-NC 4.0 expedition examples approved only for the private noncommercial
  pack, with exact article-page image provenance.

The builder extends only runtime surfaces that map cleanly to these classes.
It copies baseline ``kk.tsv`` and grammar/context files unchanged. Structured
form and relation assets are packaged as explicit-only, not-loaded sidecars.
Output is always an explicit staging directory; writing to the live
private-data root is refused. Protected held-out families such as Tatoeba and
Tolmach are rejected at ready-asset provenance validation before promotion.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
from pathlib import Path


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LIVE_PRIVATE_DATA_ROOT = WORKSPACE_ROOT / "argo" / "private_data"
PRESERVED_BASELINE_FILES = (
    "kk.tsv",
    "sentence_pairs.tsv",
    "gal_trilingual.tsv",
    "context_source.txt",
    "harris.txt",
    "harris_compact.txt",
    "harris_mkhedruli.txt",
)
MASTER_FIELDS = ("headword", "headword_raw", "translation")
GAL_FIELDS = ("russian", "mingrelian")
SENTENCE_PAIR_FIELDS = ("mingrelian", "english")
PARALLEL_FIELDS = (
    "low_resource",
    "georgian",
    "source_id",
    "source_family",
    "evidence_type",
    "domain_type",
)
READY_ASSETS = {
    "mingrelian_english_lexicon": (
        "supplemental_mingrelian_english_lexicon_ready.tsv",
        ("mingrelian", "english", "source_id"),
    ),
    "kaikki_mingrelian_english_lexicon": (
        "enwiktionary_kaikki_mingrelian_english_lexical_ready.tsv",
        ("mingrelian", "english", "source_id"),
    ),
    "kaikki_mingrelian_english_sentence_pairs": (
        "enwiktionary_kaikki_mingrelian_english_sentence_pairs_runtime_ready.tsv",
        ("mingrelian", "english", "source_id"),
    ),
    "mlc_mingrelian_english_cardinal_numerals": (
        "mlc_mingrelian_english_cardinal_numerals_runtime_ready.tsv",
        (
            "mingrelian",
            "english",
            "source_id",
            "source_family",
            "evidence_type",
            "license",
            "pos",
            "source_review_status",
            "runtime_decision",
            "review_reason",
            "source_html_path",
            "source_html_sha256",
            "number_value",
            "original_text",
            "ipa",
        ),
    ),
    "diacl_mingrelian_english_lexicon": (
        "diacl_mingrelian_english_lexical_runtime_ready.tsv",
        (
            "source_id",
            "source_family",
            "evidence_type",
            "mingrelian",
            "english",
            "license",
            "source_review_status",
            "runtime_decision",
            "runtime_review_reason",
            "repository_commit",
            "cldf_forms_sha256",
            "raw_xml_exact_match",
            "source_bibkeys",
        ),
    ),
    "datsemshift_mingrelian_english_lexicon": (
        "datsemshift_mingrelian_english_lexical_runtime_ready.tsv",
        (
            "source_id",
            "source_family",
            "evidence_type",
            "domain_type",
            "mingrelian",
            "english",
            "license",
            "source_review_status",
            "runtime_decision",
            "runtime_review_reason",
            "repository_commit",
            "raw_lexemes_sha256",
            "cldf_exact_match",
            "source_url",
        ),
    ),
    "russian_mingrelian_lexicon": (
        "supplemental_russian_mingrelian_lexicon_ready.tsv",
        ("russian", "mingrelian", "source_id"),
    ),
    "ruwiktionary_mingrelian_russian_lexicon": (
        "ruwiktionary_mingrelian_russian_lexical_runtime_ready.tsv",
        (
            "russian",
            "mingrelian",
            "source_id",
            "source_family",
            "evidence_type",
            "license",
            "target_language",
            "review_status",
            "review_reason",
            "raw_api_path",
            "content_sha256",
            "language_section_sha256",
            "revid",
            "source_url",
            "definition_rendered",
            "definition_wikitext",
        ),
    ),
    "mingrelian_georgian_pairs": (
        "supplemental_mingrelian_georgian_pairs_ready.tsv",
        ("mingrelian", "georgian", "source_id"),
    ),
    "kajaia_mingrelian_georgian_lexicon": (
        "kajaia_mingrelian_georgian_lexical_ready.tsv",
        (
            "source_id",
            "source_family",
            "evidence_type",
            "mingrelian",
            "georgian",
            "source_review_status",
            "runtime_decision",
            "source_path",
            "source_sha256",
            "source_line_start",
            "source_line_end",
        ),
    ),
    "kawiktionary_mingrelian_georgian_lexicon": (
        "kawiktionary_mingrelian_georgian_lexical_runtime_ready.tsv",
        (
            "mingrelian",
            "georgian",
            "source_id",
            "source_family",
            "evidence_type",
            "license",
            "target_language",
            "review_status",
            "review_reason",
            "raw_api_path",
            "content_sha256",
            "language_section_sha256",
            "revid",
            "source_url",
            "definition_rendered",
            "definition_wikitext",
        ),
    ),
    "maerchenforschung_mingrelian_georgian_pairs": (
        "maerchenforschung_mingrelian_georgian_paragraph_pairs_runtime_ready.tsv",
        (
            "mingrelian",
            "georgian",
            "source_id",
            "source_family",
            "evidence_type",
            "domain_type",
            "license",
            "license_url",
            "source_review_status",
            "runtime_decision",
            "runtime_review_reason",
            "repository_commit",
            "mingrelian_source_path",
            "georgian_source_path",
            "mingrelian_source_sha256",
            "georgian_source_sha256",
            "mingrelian_paragraph_span",
            "georgian_paragraph_span",
        ),
    ),
    "kadmos_mingrelian_georgian_pairs": (
        "kadmos_2023_mingrelian_georgian_fieldwork_runtime_ready.tsv",
        (
            "source_id",
            "source_family",
            "evidence_type",
            "domain_type",
            "mingrelian",
            "georgian",
            "license",
            "license_url",
            "source_review_status",
            "runtime_decision",
            "runtime_review_reason",
            "doi",
            "source_pdf_sha256",
            "source_page",
            "pdf_page",
            "source_page_image",
            "source_page_image_sha256",
            "source_reference",
            "verbatim_source_preserved",
        ),
    ),
    "mlc_eaf_three_way_sentence_pairs": (
        "mlc_eaf_mingrelian_georgian_english_sentence_pairs_runtime_ready.tsv",
        (
            "mingrelian",
            "english",
            "georgian",
            "source_id",
            "source_family",
            "evidence_type",
            "load_english",
            "load_georgian",
            "review_status",
            "render_agreement",
        ),
    ),
    "common_voice_mingrelian_english_sentence_pairs": (
        "common_voice_mingrelian_english_sentence_pairs_runtime_ready.tsv",
        (
            "mingrelian",
            "english",
            "source_id",
            "source_family",
            "evidence_type",
            "license",
            "mingrelian_pattern_simple",
            "english_pattern_simple",
            "review_status",
            "review_reason",
        ),
    ),
    "common_voice_spontaneous_mingrelian_english_sentence_pairs": (
        "common_voice_spontaneous_mingrelian_english_sentence_pairs_runtime_ready.tsv",
        (
            "mingrelian",
            "english",
            "source_id",
            "source_family",
            "evidence_type",
            "license",
            "mingrelian_pattern_simple",
            "english_pattern_simple",
            "review_status",
            "review_reason",
        ),
    ),
}
EXPLICIT_ONLY_ASSETS = {
    "enwiktionary_kaikki_mingrelian_forms_not_loaded.tsv": (
        "enwiktionary_kaikki_mingrelian_forms_ready.tsv",
        ("source_id", "lemma", "form", "tags"),
    ),
    "enwiktionary_kaikki_mingrelian_lexical_relations_not_loaded.tsv": (
        "enwiktionary_kaikki_mingrelian_lexical_relations_ready.tsv",
        ("source_id", "relation_type", "source_form", "target_form"),
    ),
    "datsemshift_mingrelian_semantic_relations_not_loaded.tsv": (
        "datsemshift_mingrelian_semantic_relations_ready.tsv",
        (
            "source_id",
            "source_family",
            "evidence_type",
            "raw_record_id",
            "source_review_status",
            "runtime_policy",
            "repository_commit",
            "license",
        ),
    ),
}
PROVENANCE_ASSETS = {
    "kawiktionary_mingrelian_georgian_lexical_source_provenance.tsv": (
        "kawiktionary_mingrelian_georgian_lexical_ready.tsv"
    ),
    "ruwiktionary_mingrelian_russian_lexical_source_provenance.tsv": (
        "ruwiktionary_mingrelian_russian_lexical_ready.tsv"
    ),
    "mlc_eaf_sentence_pairs_source_provenance.tsv": (
        "mlc_eaf_mingrelian_georgian_english_sentence_pairs_runtime_ready.tsv"
    ),
    "mlc_cardinal_numerals_source_provenance.tsv": (
        "mlc_mingrelian_english_cardinal_numerals_ready.tsv"
    ),
    "diacl_mingrelian_english_lexical_source_provenance.tsv": (
        "diacl_mingrelian_english_lexical_ready.tsv"
    ),
    "datsemshift_mingrelian_english_lexical_source_provenance.tsv": (
        "datsemshift_mingrelian_english_lexical_ready.tsv"
    ),
    "common_voice_sentence_pairs_source_provenance.tsv": (
        "common_voice_mingrelian_english_sentence_pairs_runtime_ready.tsv"
    ),
    "common_voice_spontaneous_sentence_pairs_source_provenance.tsv": (
        "common_voice_spontaneous_mingrelian_english_sentence_pairs_runtime_ready.tsv"
    ),
    "maerchenforschung_mingrelian_georgian_source_provenance.tsv": (
        "maerchenforschung_mingrelian_georgian_paragraph_pairs_ready.tsv"
    ),
    "kadmos_mingrelian_georgian_source_provenance.tsv": (
        "kadmos_2023_mingrelian_georgian_fieldwork_ready.tsv"
    ),
    "kajaia_mingrelian_georgian_lexical_source_provenance.tsv": (
        "kajaia_mingrelian_georgian_lexical_ready.tsv"
    ),
}
PROTECTED_EVAL_FAMILY_MARKERS = ("tatoeba", "tolmach")


def _compact(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def _key(*values: str) -> tuple[str, ...]:
    return tuple(_compact(value).casefold() for value in values)


def _read_ready_tsv(path: Path, required_fields: tuple[str, ...]) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")
        missing = [field for field in required_fields if field not in (reader.fieldnames or ())]
        if missing:
            raise ValueError(f"{path.name} missing required columns: {', '.join(missing)}")
        rows = list(reader)
    for row_number, row in enumerate(rows, start=2):
        blank = [field for field in required_fields if not _compact(row.get(field))]
        if blank:
            raise ValueError(f"{path.name}:{row_number} has blank required columns: {', '.join(blank)}")
        provenance = " ".join(
            value
            for key, value in row.items()
            if "source" in key.casefold() and value
        ).casefold()
        protected_marker = next(
            (
                marker
                for marker in PROTECTED_EVAL_FAMILY_MARKERS
                if marker in provenance
            ),
            None,
        )
        if protected_marker:
            raise ValueError(
                f"{path.name}:{row_number} references protected eval source family "
                f"{protected_marker}"
            )
    return rows


def _validate_mlc_ready_rows(path: Path, rows: list[dict[str, str]]) -> None:
    for row_number, row in enumerate(rows, start=2):
        if _compact(row.get("review_status")) != "ready":
            raise ValueError(
                f"{path.name}:{row_number} has review_status={_compact(row.get('review_status')) or '<blank>'}"
            )
        if _compact(row.get("render_agreement")) not in {"exact", "whitespace_only_difference"}:
            raise ValueError(
                f"{path.name}:{row_number} has unapproved render_agreement="
                f"{_compact(row.get('render_agreement')) or '<blank>'}"
            )
        load_english = _compact(row.get("load_english"))
        load_georgian = _compact(row.get("load_georgian"))
        if load_english not in {"yes", "no"} or load_georgian not in {"yes", "no"}:
            raise ValueError(f"{path.name}:{row_number} has invalid directional load flags")
        if load_english == "no" and load_georgian == "no":
            raise ValueError(f"{path.name}:{row_number} is not additive in either runtime direction")


def _validate_mlc_cardinal_ready_rows(path: Path, rows: list[dict[str, str]]) -> None:
    for row_number, row in enumerate(rows, start=2):
        if _compact(row.get("source_family")) != "megrelian_language_corpus_xmf_iliauni":
            raise ValueError(f"{path.name}:{row_number} has the wrong source family")
        if _compact(row.get("evidence_type")) != "cardinal_numeral_dictionary_row":
            raise ValueError(f"{path.name}:{row_number} has the wrong evidence type")
        if _compact(row.get("license")) != "CC BY-NC-SA 4.0":
            raise ValueError(f"{path.name}:{row_number} has unexpected license metadata")
        if _compact(row.get("pos")) != "card":
            raise ValueError(f"{path.name}:{row_number} is not an explicit cardinal row")
        if _compact(row.get("source_review_status")) != "ready":
            raise ValueError(f"{path.name}:{row_number} is not source-ready")
        if _compact(row.get("runtime_decision")) != "ready_runtime":
            raise ValueError(f"{path.name}:{row_number} is not runtime-ready")
        if _compact(row.get("review_reason")) != "strict_explicit_cardinal_number_row":
            raise ValueError(f"{path.name}:{row_number} has an unapproved review reason")
        if not re.fullmatch(r"[\u10A0-\u10FF]+", _compact(row.get("mingrelian"))):
            raise ValueError(f"{path.name}:{row_number} has an unsafe headword")
        if not re.fullmatch(r"[a-z]+(?: [a-z]+)*", _compact(row.get("english"))):
            raise ValueError(f"{path.name}:{row_number} has an unsafe English number gloss")
        if not re.fullmatch(r"[0-9a-f]{64}", _compact(row.get("source_html_sha256"))):
            raise ValueError(f"{path.name}:{row_number} has an invalid source HTML hash")


def _validate_diacl_ready_rows(path: Path, rows: list[dict[str, str]]) -> None:
    expected_commit = "393db4ab0a4b84891b96bbf619c7a94663e44d5e"
    for row_number, row in enumerate(rows, start=2):
        if _compact(row.get("source_family")) != "lexibank_diacl_mingrelian_native_speaker_wordlist_2017":
            raise ValueError(f"{path.name}:{row_number} has the wrong source family")
        if _compact(row.get("evidence_type")) != "native_speaker_lexical_entry":
            raise ValueError(f"{path.name}:{row_number} has the wrong evidence type")
        if _compact(row.get("license")) != "CC BY 4.0":
            raise ValueError(f"{path.name}:{row_number} has unexpected license metadata")
        if _compact(row.get("source_review_status")) != "ready":
            raise ValueError(f"{path.name}:{row_number} is not source-ready")
        if _compact(row.get("runtime_decision")) != "ready_runtime":
            raise ValueError(f"{path.name}:{row_number} is not runtime-ready")
        if _compact(row.get("runtime_review_reason")) != "strict_additive_native_speaker_lexical_pair":
            raise ValueError(f"{path.name}:{row_number} has an unapproved runtime review reason")
        if not re.fullmatch(r"[\u10A0-\u10FF]+(?: [\u10A0-\u10FF]+)*", _compact(row.get("mingrelian"))):
            raise ValueError(f"{path.name}:{row_number} has an unsafe headword")
        if _compact(row.get("repository_commit")) != expected_commit:
            raise ValueError(f"{path.name}:{row_number} has an unexpected repository commit")
        if not re.fullmatch(r"[0-9a-f]{64}", _compact(row.get("cldf_forms_sha256"))):
            raise ValueError(f"{path.name}:{row_number} has an invalid CLDF forms hash")
        if _compact(row.get("raw_xml_exact_match")) != "yes":
            raise ValueError(f"{path.name}:{row_number} does not exactly match raw XML")
        if _compact(row.get("source_bibkeys")) != "1261;3012":
            raise ValueError(f"{path.name}:{row_number} lacks the approved native-speaker sources")


def _validate_datsemshift_ready_rows(path: Path, rows: list[dict[str, str]]) -> None:
    expected_commit = "783be8651466abebeff53b8a7308d807f0e0e9d9"
    for row_number, row in enumerate(rows, start=2):
        if _compact(row.get("source_family")) != "lexibank_datsemshift_mingrelian_semantic_relations_2024":
            raise ValueError(f"{path.name}:{row_number} has the wrong source family")
        if _compact(row.get("evidence_type")) != "source_local_semantic_lexical_entry":
            raise ValueError(f"{path.name}:{row_number} has the wrong evidence type")
        if _compact(row.get("domain_type")) != "semantic_lexicon":
            raise ValueError(f"{path.name}:{row_number} has the wrong domain type")
        if _compact(row.get("license")) != "CC BY 4.0":
            raise ValueError(f"{path.name}:{row_number} has unexpected license metadata")
        if _compact(row.get("source_review_status")) != "ready":
            raise ValueError(f"{path.name}:{row_number} is not source-ready")
        if _compact(row.get("runtime_decision")) != "ready_runtime":
            raise ValueError(f"{path.name}:{row_number} is not runtime-ready")
        if _compact(row.get("runtime_review_reason")) != "strict_additive_source_local_semantic_lexical_pair":
            raise ValueError(f"{path.name}:{row_number} has an unapproved runtime review reason")
        if not re.fullmatch(r"[\u10A0-\u10FF]+(?:[ -][\u10A0-\u10FF]+)*", _compact(row.get("mingrelian"))):
            raise ValueError(f"{path.name}:{row_number} has an unsafe headword")
        if _compact(row.get("repository_commit")) != expected_commit:
            raise ValueError(f"{path.name}:{row_number} has an unexpected repository commit")
        if not re.fullmatch(r"[0-9a-f]{64}", _compact(row.get("raw_lexemes_sha256"))):
            raise ValueError(f"{path.name}:{row_number} has an invalid raw lexemes hash")
        if _compact(row.get("cldf_exact_match")) not in {"yes", "not_materialized_in_cldf"}:
            raise ValueError(f"{path.name}:{row_number} has an invalid CLDF match state")
        source_url = _compact(row.get("source_url"))
        if not source_url.startswith("https://github.com/lexibank/datsemshift/") or "/raw/lexemes.tsv#L" not in source_url:
            raise ValueError(f"{path.name}:{row_number} has an invalid source URL")


def _validate_datsemshift_relation_rows(path: Path, rows: list[dict[str, str]]) -> None:
    expected_commit = "783be8651466abebeff53b8a7308d807f0e0e9d9"
    approved_types = {
        "mingrelian_semantic_derivation_or_polysemy_relation",
        "mingrelian_cross_language_cognate_relation",
        "borrowing_relation_into_mingrelian",
    }
    for row_number, row in enumerate(rows, start=2):
        if _compact(row.get("source_family")) != "lexibank_datsemshift_mingrelian_semantic_relations_2024":
            raise ValueError(f"{path.name}:{row_number} has the wrong source family")
        if _compact(row.get("evidence_type")) not in approved_types:
            raise ValueError(f"{path.name}:{row_number} has the wrong relation type")
        if _compact(row.get("source_review_status")) != "ready_source_local_relation":
            raise ValueError(f"{path.name}:{row_number} is not source-ready")
        if _compact(row.get("runtime_policy")) != "typed_relation_sidecar_not_loaded":
            raise ValueError(f"{path.name}:{row_number} has an unsafe runtime policy")
        if _compact(row.get("repository_commit")) != expected_commit:
            raise ValueError(f"{path.name}:{row_number} has an unexpected repository commit")
        if _compact(row.get("license")) != "CC BY 4.0":
            raise ValueError(f"{path.name}:{row_number} has unexpected license metadata")


def _validate_common_voice_ready_rows(path: Path, rows: list[dict[str, str]]) -> None:
    for row_number, row in enumerate(rows, start=2):
        if _compact(row.get("review_status")) != "ready":
            raise ValueError(
                f"{path.name}:{row_number} has review_status="
                f"{_compact(row.get('review_status')) or '<blank>'}"
            )
        if _compact(row.get("review_reason")) != "strict_plain_sentence_additive":
            raise ValueError(f"{path.name}:{row_number} has unapproved review reason")
        if _compact(row.get("mingrelian_pattern_simple")) != "yes" or _compact(
            row.get("english_pattern_simple")
        ) != "yes":
            raise ValueError(f"{path.name}:{row_number} is not a plain Fluent sentence pair")
        if _compact(row.get("license")) != "MPL-2.0":
            raise ValueError(f"{path.name}:{row_number} has unexpected license metadata")


def _validate_maerchenforschung_ready_rows(path: Path, rows: list[dict[str, str]]) -> None:
    expected_commit = "91efdf30ddacd0ad38c9070d0cd54044fdf64605"
    expected_root = "output/mingrelian/sources/discovery/github-wave34/maerchenforschung/textsammlung/xmf/"
    for row_number, row in enumerate(rows, start=2):
        if _compact(row.get("source_family")) != "maerchenforschung_xmf_kat_cc_by_2026":
            raise ValueError(f"{path.name}:{row_number} has the wrong source family")
        if _compact(row.get("evidence_type")) != "source_parallel_narrative_paragraph":
            raise ValueError(f"{path.name}:{row_number} has the wrong evidence type")
        if _compact(row.get("domain_type")) != "folklore_parallel_prose":
            raise ValueError(f"{path.name}:{row_number} has the wrong domain type")
        if _compact(row.get("license")) != "CC BY 4.0":
            raise ValueError(f"{path.name}:{row_number} has unexpected license metadata")
        if _compact(row.get("license_url")) != "https://creativecommons.org/licenses/by/4.0/":
            raise ValueError(f"{path.name}:{row_number} has an unexpected license URL")
        if _compact(row.get("repository_commit")) != expected_commit:
            raise ValueError(f"{path.name}:{row_number} has an unexpected repository commit")
        if _compact(row.get("source_review_status")) != "ready":
            raise ValueError(f"{path.name}:{row_number} is not source-ready")
        if _compact(row.get("runtime_decision")) != "ready_runtime":
            raise ValueError(f"{path.name}:{row_number} is not runtime-ready")
        if _compact(row.get("runtime_review_reason")) != "strict_additive_source_parallel_narrative_or_dialogue_pair":
            raise ValueError(f"{path.name}:{row_number} has an unapproved runtime review reason")
        mingrelian = _compact(row.get("mingrelian"))
        georgian = _compact(row.get("georgian"))
        if min(len(mingrelian), len(georgian)) < 30 or max(len(mingrelian), len(georgian)) > 350:
            raise ValueError(f"{path.name}:{row_number} is outside the approved runtime length range")
        if "\u00ad" in mingrelian + georgian or re.search(r"[A-Za-z]", mingrelian + georgian):
            raise ValueError(f"{path.name}:{row_number} has unsafe source typography")
        for field in ("mingrelian_source_path", "georgian_source_path"):
            source_path = _compact(row.get(field))
            if not source_path.startswith(expected_root) or not source_path.endswith(".xml"):
                raise ValueError(f"{path.name}:{row_number} has an invalid source XML path")
        for field in ("mingrelian_source_sha256", "georgian_source_sha256"):
            if not re.fullmatch(r"[0-9a-f]{64}", _compact(row.get(field))):
                raise ValueError(f"{path.name}:{row_number} has an invalid source XML hash")


def _validate_kadmos_ready_rows(path: Path, rows: list[dict[str, str]]) -> None:
    expected_pdf_sha256 = "0e2ab609698b07c7c6a2df7cdacf0844f634a186d5befd5c7ea9944c38490ee4"
    page_evidence = {
        "232": (
            "9",
            "output/mingrelian/audit/transcriptions/kadmos-megrelian-documentation-2023/rendered/page-09.png",
        ),
        "233": (
            "10",
            "output/mingrelian/audit/transcriptions/kadmos-megrelian-documentation-2023/rendered/page-10.png",
        ),
    }
    for row_number, row in enumerate(rows, start=2):
        if _compact(row.get("source_family")) != "kadmos_megrelian_documentation_2023":
            raise ValueError(f"{path.name}:{row_number} has the wrong source family")
        if _compact(row.get("evidence_type")) != "fieldwork_parallel_sentence":
            raise ValueError(f"{path.name}:{row_number} has the wrong evidence type")
        if _compact(row.get("domain_type")) != "linguistic_fieldwork_sentence":
            raise ValueError(f"{path.name}:{row_number} has the wrong domain type")
        if _compact(row.get("license")) != "CC BY-NC 4.0":
            raise ValueError(f"{path.name}:{row_number} has unexpected license metadata")
        if _compact(row.get("license_url")) != "https://creativecommons.org/licenses/by-nc/4.0/":
            raise ValueError(f"{path.name}:{row_number} has an unexpected license URL")
        if _compact(row.get("source_review_status")) != "ready":
            raise ValueError(f"{path.name}:{row_number} is not source-ready")
        if _compact(row.get("runtime_decision")) != "ready_runtime_private_noncommercial":
            raise ValueError(f"{path.name}:{row_number} is not runtime-ready")
        if _compact(row.get("runtime_review_reason")) != "explicit_source_local_fieldwork_pair_private_noncommercial":
            raise ValueError(f"{path.name}:{row_number} has an unapproved runtime review reason")
        if _compact(row.get("doi")) != "10.32859/kadmos/15/224-235":
            raise ValueError(f"{path.name}:{row_number} has an unexpected DOI")
        if _compact(row.get("source_pdf_sha256")) != expected_pdf_sha256:
            raise ValueError(f"{path.name}:{row_number} has an unexpected source PDF hash")
        source_page = _compact(row.get("source_page"))
        if source_page not in page_evidence:
            raise ValueError(f"{path.name}:{row_number} has an unexpected source page")
        expected_pdf_page, expected_image = page_evidence[source_page]
        if _compact(row.get("pdf_page")) != expected_pdf_page:
            raise ValueError(f"{path.name}:{row_number} has mismatched PDF-page provenance")
        if _compact(row.get("source_page_image")) != expected_image:
            raise ValueError(f"{path.name}:{row_number} has mismatched page-image provenance")
        if not re.fullmatch(r"[0-9a-f]{64}", _compact(row.get("source_page_image_sha256"))):
            raise ValueError(f"{path.name}:{row_number} has an invalid page-image hash")
        if _compact(row.get("verbatim_source_preserved")) != "yes":
            raise ValueError(f"{path.name}:{row_number} does not preserve the source text")
        if not _compact(row.get("source_reference")):
            raise ValueError(f"{path.name}:{row_number} lacks a source example reference")
        mingrelian = _compact(row.get("mingrelian"))
        georgian = _compact(row.get("georgian"))
        if min(len(mingrelian), len(georgian)) < 10 or max(len(mingrelian), len(georgian)) > 300:
            raise ValueError(f"{path.name}:{row_number} is outside the approved runtime length range")
        if re.search(r"[A-Za-z]", mingrelian + georgian):
            raise ValueError(f"{path.name}:{row_number} contains Latin-script contamination")


def _validate_kajaia_ready_rows(path: Path, rows: list[dict[str, str]]) -> None:
    expected_source_sha256 = "c875d8c8d50481a69f0dfc54bbce7bc50746b6b4e928fd7878e113fc9aed1dc2"
    expected_source_path = "argo/private_data/context_source.txt"
    expected_line_count = 156435
    for row_number, row in enumerate(rows, start=2):
        source_id = _compact(row.get("source_id"))
        if not source_id.startswith("kajaia_dictionary_context_source"):
            raise ValueError(f"{path.name}:{row_number} has the wrong source id")
        if _compact(row.get("source_family")) != "kajaia_dictionary_context_source":
            raise ValueError(f"{path.name}:{row_number} has the wrong source family")
        if _compact(row.get("evidence_type")) != "lexical_dictionary_definition":
            raise ValueError(f"{path.name}:{row_number} has the wrong evidence type")
        if _compact(row.get("source_review_status")) != "ready":
            raise ValueError(f"{path.name}:{row_number} is not source-ready")
        if _compact(row.get("runtime_decision")) != "ready_runtime_private":
            raise ValueError(f"{path.name}:{row_number} is not runtime-ready")
        if _compact(row.get("source_path")) != expected_source_path:
            raise ValueError(f"{path.name}:{row_number} has an unexpected source path")
        if _compact(row.get("source_sha256")) != expected_source_sha256:
            raise ValueError(f"{path.name}:{row_number} has an unexpected source hash")
        try:
            line_start = int(_compact(row.get("source_line_start")))
            line_end = int(_compact(row.get("source_line_end")))
        except ValueError as error:
            raise ValueError(f"{path.name}:{row_number} has invalid source-line provenance") from error
        if not 1 <= line_start <= line_end <= expected_line_count:
            raise ValueError(f"{path.name}:{row_number} has invalid source-line provenance")
        mingrelian = _compact(row.get("mingrelian"))
        georgian = _compact(row.get("georgian"))
        if re.search(r"[A-Za-z]", mingrelian + georgian):
            raise ValueError(f"{path.name}:{row_number} contains Latin-script contamination")


def _validate_wiktionary_ready_rows(
    path: Path,
    rows: list[dict[str, str]],
    *,
    target_language: str,
    source_families: set[str],
    review_reasons: set[str],
) -> None:
    for row_number, row in enumerate(rows, start=2):
        if _compact(row.get("review_status")) != "ready":
            raise ValueError(f"{path.name}:{row_number} is not ready")
        if _compact(row.get("review_reason")) not in review_reasons:
            raise ValueError(f"{path.name}:{row_number} has an unapproved review reason")
        if _compact(row.get("license")) != "CC BY-SA 4.0":
            raise ValueError(f"{path.name}:{row_number} has unexpected license metadata")
        if _compact(row.get("target_language")) != target_language:
            raise ValueError(f"{path.name}:{row_number} has the wrong target language")
        if _compact(row.get("source_family")) not in source_families:
            raise ValueError(f"{path.name}:{row_number} has the wrong source family")
        if _compact(row.get("evidence_type")) != "lexical_dictionary_definition":
            raise ValueError(f"{path.name}:{row_number} has the wrong evidence type")
        if not _compact(row.get("source_url")).startswith("https://"):
            raise ValueError(f"{path.name}:{row_number} has an invalid source URL")
        for hash_field in ("content_sha256", "language_section_sha256"):
            value = _compact(row.get(hash_field))
            if not re.fullmatch(r"[0-9a-f]{64}", value):
                raise ValueError(f"{path.name}:{row_number} has an invalid {hash_field}")


def _read_master_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != MASTER_FIELDS:
            raise ValueError(f"{path.name} must have columns: {', '.join(MASTER_FIELDS)}")
        return [{field: _compact(row.get(field)) for field in MASTER_FIELDS} for row in reader]


def _read_gal_rows(path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.reader(file, delimiter="\t")
        for parts in reader:
            if len(parts) < 2:
                continue
            russian, mingrelian = _compact(parts[0]), _compact(parts[1])
            if russian.casefold() == "russian" and mingrelian.casefold() == "mingrelian":
                continue
            if russian and mingrelian:
                rows.append({"russian": russian, "mingrelian": mingrelian})
    return rows


def _read_parallel_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")
        required = ("low_resource", "georgian")
        missing = [field for field in required if field not in (reader.fieldnames or ())]
        if missing:
            raise ValueError(f"{path.name} missing required columns: {', '.join(missing)}")
        return [
            {field: _compact(row.get(field)) for field in PARALLEL_FIELDS}
            for row in reader
            if _compact(row.get("low_resource")) and _compact(row.get("georgian"))
        ]


def _read_sentence_rows(path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8", newline="") as file:
        for parts in csv.reader(file, delimiter="\t"):
            if len(parts) < 2:
                continue
            mingrelian, english = _compact(parts[0]), _compact(parts[1])
            if mingrelian and english:
                rows.append({"mingrelian": mingrelian, "english": english})
    return rows


def _append_unique(
    baseline_rows: list[dict[str, str]],
    appended_rows: list[dict[str, str]],
    fields: tuple[str, ...],
) -> list[dict[str, str]]:
    """Preserve historical baseline rows and reject only duplicate additions."""
    emitted = list(baseline_rows)
    seen = {_key(*(row[field] for field in fields)) for row in baseline_rows}
    for row in appended_rows:
        row_key = _key(*(row[field] for field in fields))
        if row_key in seen:
            continue
        seen.add(row_key)
        emitted.append(row)
    return emitted


def _write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _write_tsv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


def _write_plain_tsv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, delimiter="\t", lineterminator="\n")
        writer.writerows([[row[field] for field in fields] for row in rows])


def build_runtime_data(*, baseline_private_data_root: Path, ready_dir: Path, output_dir: Path) -> dict[str, object]:
    baseline_private_data_root = baseline_private_data_root.resolve()
    ready_dir = ready_dir.resolve()
    output_dir = output_dir.resolve()
    if output_dir == baseline_private_data_root:
        raise ValueError("output_dir must not overwrite the baseline private-data root")
    if output_dir == DEFAULT_LIVE_PRIVATE_DATA_ROOT.resolve():
        raise ValueError("output_dir must not be the live private-data root")

    supplemental_english_ready = _read_ready_tsv(ready_dir / READY_ASSETS["mingrelian_english_lexicon"][0], READY_ASSETS["mingrelian_english_lexicon"][1])
    kaikki_english_ready = _read_ready_tsv(ready_dir / READY_ASSETS["kaikki_mingrelian_english_lexicon"][0], READY_ASSETS["kaikki_mingrelian_english_lexicon"][1])
    mlc_cardinal_path = ready_dir / READY_ASSETS["mlc_mingrelian_english_cardinal_numerals"][0]
    mlc_cardinal_ready = _read_ready_tsv(
        mlc_cardinal_path,
        READY_ASSETS["mlc_mingrelian_english_cardinal_numerals"][1],
    )
    _validate_mlc_cardinal_ready_rows(mlc_cardinal_path, mlc_cardinal_ready)
    diacl_path = ready_dir / READY_ASSETS["diacl_mingrelian_english_lexicon"][0]
    diacl_ready = _read_ready_tsv(
        diacl_path,
        READY_ASSETS["diacl_mingrelian_english_lexicon"][1],
    )
    _validate_diacl_ready_rows(diacl_path, diacl_ready)
    datsemshift_path = ready_dir / READY_ASSETS["datsemshift_mingrelian_english_lexicon"][0]
    datsemshift_ready = _read_ready_tsv(
        datsemshift_path,
        READY_ASSETS["datsemshift_mingrelian_english_lexicon"][1],
    )
    _validate_datsemshift_ready_rows(datsemshift_path, datsemshift_ready)
    english_ready = [
        *supplemental_english_ready,
        *kaikki_english_ready,
        *mlc_cardinal_ready,
        *diacl_ready,
        *datsemshift_ready,
    ]
    english_sentence_ready = _read_ready_tsv(ready_dir / READY_ASSETS["kaikki_mingrelian_english_sentence_pairs"][0], READY_ASSETS["kaikki_mingrelian_english_sentence_pairs"][1])
    supplemental_russian_ready = _read_ready_tsv(
        ready_dir / READY_ASSETS["russian_mingrelian_lexicon"][0],
        READY_ASSETS["russian_mingrelian_lexicon"][1],
    )
    ruwiktionary_path = ready_dir / READY_ASSETS["ruwiktionary_mingrelian_russian_lexicon"][0]
    ruwiktionary_ready = _read_ready_tsv(
        ruwiktionary_path,
        READY_ASSETS["ruwiktionary_mingrelian_russian_lexicon"][1],
    )
    _validate_wiktionary_ready_rows(
        ruwiktionary_path,
        ruwiktionary_ready,
        target_language="russian",
        source_families={"ru_wiktionary_xmf"},
        review_reasons={
            "russian_gloss_semantically_corroborated_by_runtime_lexical_evidence",
            "cross_edition_explicit_three_way_agreement",
        },
    )
    russian_ready = [*supplemental_russian_ready, *ruwiktionary_ready]
    supplemental_parallel_ready = _read_ready_tsv(
        ready_dir / READY_ASSETS["mingrelian_georgian_pairs"][0],
        READY_ASSETS["mingrelian_georgian_pairs"][1],
    )
    kajaia_path = ready_dir / READY_ASSETS["kajaia_mingrelian_georgian_lexicon"][0]
    kajaia_ready = _read_ready_tsv(
        kajaia_path,
        READY_ASSETS["kajaia_mingrelian_georgian_lexicon"][1],
    )
    _validate_kajaia_ready_rows(kajaia_path, kajaia_ready)
    kawiktionary_path = ready_dir / READY_ASSETS["kawiktionary_mingrelian_georgian_lexicon"][0]
    kawiktionary_ready = _read_ready_tsv(
        kawiktionary_path,
        READY_ASSETS["kawiktionary_mingrelian_georgian_lexicon"][1],
    )
    _validate_wiktionary_ready_rows(
        kawiktionary_path,
        kawiktionary_ready,
        target_language="georgian",
        source_families={
            "ka_wiktionary_xmf",
            "ka_wiktionary_xmf_material_culture_2022",
        },
        review_reasons={
            "cited_material_culture_definition_row_audited",
            "strict_novel_georgian_dictionary_gloss_row_audited",
        },
    )
    maerchenforschung_path = (
        ready_dir / READY_ASSETS["maerchenforschung_mingrelian_georgian_pairs"][0]
    )
    maerchenforschung_ready = _read_ready_tsv(
        maerchenforschung_path,
        READY_ASSETS["maerchenforschung_mingrelian_georgian_pairs"][1],
    )
    _validate_maerchenforschung_ready_rows(maerchenforschung_path, maerchenforschung_ready)
    kadmos_path = ready_dir / READY_ASSETS["kadmos_mingrelian_georgian_pairs"][0]
    kadmos_ready = _read_ready_tsv(
        kadmos_path,
        READY_ASSETS["kadmos_mingrelian_georgian_pairs"][1],
    )
    _validate_kadmos_ready_rows(kadmos_path, kadmos_ready)
    parallel_ready = [
        *supplemental_parallel_ready,
        *kajaia_ready,
        *kawiktionary_ready,
        *maerchenforschung_ready,
        *kadmos_ready,
    ]
    mlc_path = ready_dir / READY_ASSETS["mlc_eaf_three_way_sentence_pairs"][0]
    mlc_ready = _read_ready_tsv(
        mlc_path,
        READY_ASSETS["mlc_eaf_three_way_sentence_pairs"][1],
    )
    _validate_mlc_ready_rows(mlc_path, mlc_ready)
    common_voice_path = ready_dir / READY_ASSETS["common_voice_mingrelian_english_sentence_pairs"][0]
    common_voice_ready = _read_ready_tsv(
        common_voice_path,
        READY_ASSETS["common_voice_mingrelian_english_sentence_pairs"][1],
    )
    _validate_common_voice_ready_rows(common_voice_path, common_voice_ready)
    common_voice_spontaneous_path = (
        ready_dir
        / READY_ASSETS["common_voice_spontaneous_mingrelian_english_sentence_pairs"][0]
    )
    common_voice_spontaneous_ready = _read_ready_tsv(
        common_voice_spontaneous_path,
        READY_ASSETS["common_voice_spontaneous_mingrelian_english_sentence_pairs"][1],
    )
    _validate_common_voice_ready_rows(
        common_voice_spontaneous_path,
        common_voice_spontaneous_ready,
    )
    explicit_only_rows = {
        output_name: _read_ready_tsv(ready_dir / source_name, required_fields)
        for output_name, (source_name, required_fields) in EXPLICIT_ONLY_ASSETS.items()
    }
    datsemshift_relation_output = "datsemshift_mingrelian_semantic_relations_not_loaded.tsv"
    _validate_datsemshift_relation_rows(
        ready_dir / EXPLICIT_ONLY_ASSETS[datsemshift_relation_output][0],
        explicit_only_rows[datsemshift_relation_output],
    )

    baseline_master = _read_master_rows(baseline_private_data_root / "master-lexicon-mkhedruli.csv")
    baseline_gal = _read_gal_rows(baseline_private_data_root / "gal.tsv")
    baseline_parallel = _read_parallel_rows(baseline_private_data_root / "parallel_pairs.tsv")
    baseline_sentence_pairs = _read_sentence_rows(baseline_private_data_root / "sentence_pairs.tsv")

    master_ready = [
        {
            "headword": _compact(row["mingrelian"]),
            "headword_raw": _compact(row.get("mingrelian_raw") or row["mingrelian"]),
            "translation": _compact(row["english"]),
        }
        for row in english_ready
    ]
    gal_ready = [
        {"russian": _compact(row["russian"]), "mingrelian": _compact(row["mingrelian"])}
        for row in russian_ready
    ]
    supplemental_parallel_ready_rows = [
        {
            "low_resource": _compact(row["mingrelian"]),
            "georgian": _compact(row["georgian"]),
            "source_id": _compact(row["source_id"]),
            "source_family": _compact(row.get("source_family")),
            "evidence_type": _compact(row.get("evidence_type")),
            "domain_type": _compact(row.get("domain_type")),
        }
        for row in parallel_ready
    ]
    mlc_parallel_ready_rows = [
        {
            "low_resource": _compact(row["mingrelian"]),
            "georgian": _compact(row["georgian"]),
            "source_id": _compact(row["source_id"]),
            "source_family": _compact(row["source_family"]),
            "evidence_type": _compact(row["evidence_type"]),
            "domain_type": _compact(row.get("domain_type")) or "corpus_sentence",
        }
        for row in mlc_ready
        if _compact(row["load_georgian"]) == "yes"
    ]
    parallel_ready_rows = [*supplemental_parallel_ready_rows, *mlc_parallel_ready_rows]
    kaikki_sentence_ready_rows = [
        {"mingrelian": _compact(row["mingrelian"]), "english": _compact(row["english"])}
        for row in english_sentence_ready
    ]
    mlc_sentence_ready_rows = [
        {"mingrelian": _compact(row["mingrelian"]), "english": _compact(row["english"])}
        for row in mlc_ready
        if _compact(row["load_english"]) == "yes"
    ]
    common_voice_sentence_ready_rows = [
        {"mingrelian": _compact(row["mingrelian"]), "english": _compact(row["english"])}
        for row in common_voice_ready
    ]
    common_voice_spontaneous_sentence_ready_rows = [
        {"mingrelian": _compact(row["mingrelian"]), "english": _compact(row["english"])}
        for row in common_voice_spontaneous_ready
    ]
    sentence_ready_rows = [
        *kaikki_sentence_ready_rows,
        *mlc_sentence_ready_rows,
        *common_voice_sentence_ready_rows,
        *common_voice_spontaneous_sentence_ready_rows,
    ]
    master_rows = _append_unique(baseline_master, master_ready, ("headword", "headword_raw", "translation"))
    gal_rows = _append_unique(baseline_gal, gal_ready, GAL_FIELDS)
    parallel_rows = _append_unique(baseline_parallel, parallel_ready_rows, ("low_resource", "georgian"))
    sentence_rows = _append_unique(baseline_sentence_pairs, sentence_ready_rows, SENTENCE_PAIR_FIELDS)

    output_dir.mkdir(parents=True, exist_ok=True)
    for filename in PRESERVED_BASELINE_FILES:
        source = baseline_private_data_root / filename
        if source.exists():
            shutil.copyfile(source, output_dir / filename)
    if english_ready:
        _write_csv(output_dir / "master-lexicon-mkhedruli.csv", MASTER_FIELDS, master_rows)
    else:
        shutil.copyfile(baseline_private_data_root / "master-lexicon-mkhedruli.csv", output_dir / "master-lexicon-mkhedruli.csv")
    if russian_ready:
        _write_tsv(output_dir / "gal.tsv", GAL_FIELDS, gal_rows)
    else:
        shutil.copyfile(baseline_private_data_root / "gal.tsv", output_dir / "gal.tsv")
    _write_tsv(output_dir / "parallel_pairs.tsv", PARALLEL_FIELDS, parallel_rows)
    if sentence_ready_rows:
        _write_plain_tsv(output_dir / "sentence_pairs.tsv", SENTENCE_PAIR_FIELDS, sentence_rows)
    for output_name, (source_name, _required_fields) in EXPLICIT_ONLY_ASSETS.items():
        source = ready_dir / source_name
        if source.exists():
            shutil.copyfile(source, output_dir / output_name)
    for output_name, source_name in PROVENANCE_ASSETS.items():
        source = ready_dir / source_name
        if source.exists():
            shutil.copyfile(source, output_dir / output_name)

    report: dict[str, object] = {
        "runtime_layout": "historical_mingrelian_root",
        "source_ready_counts": {
            "mingrelian_english_lexicon": len(english_ready),
            "supplemental_mingrelian_english_lexicon": len(supplemental_english_ready),
            "kaikki_mingrelian_english_lexicon": len(kaikki_english_ready),
            "mlc_mingrelian_english_cardinal_numerals": len(mlc_cardinal_ready),
            "diacl_mingrelian_english_lexicon": len(diacl_ready),
            "datsemshift_mingrelian_english_lexicon": len(datsemshift_ready),
            "kaikki_mingrelian_english_sentence_pairs": len(english_sentence_ready),
            "mlc_eaf_three_way_sentence_pairs": len(mlc_ready),
            "mlc_eaf_english_sentence_pairs": len(mlc_sentence_ready_rows),
            "mlc_eaf_georgian_sentence_pairs": len(mlc_parallel_ready_rows),
            "common_voice_mingrelian_english_sentence_pairs": len(
                common_voice_sentence_ready_rows
            ),
            "common_voice_spontaneous_mingrelian_english_sentence_pairs": len(
                common_voice_spontaneous_sentence_ready_rows
            ),
            "russian_mingrelian_lexicon": len(russian_ready),
            "supplemental_russian_mingrelian_lexicon": len(supplemental_russian_ready),
            "ruwiktionary_mingrelian_russian_lexicon": len(ruwiktionary_ready),
            "mingrelian_georgian_pairs": len(parallel_ready),
            "supplemental_mingrelian_georgian_pairs": len(supplemental_parallel_ready),
            "kajaia_mingrelian_georgian_lexicon": len(kajaia_ready),
            "kawiktionary_mingrelian_georgian_lexicon": len(kawiktionary_ready),
            "maerchenforschung_mingrelian_georgian_pairs": len(maerchenforschung_ready),
            "kadmos_mingrelian_georgian_pairs": len(kadmos_ready),
        },
        "explicit_only_source_ready_counts": {
            output_name: len(rows) for output_name, rows in explicit_only_rows.items()
        },
        "baseline_counts": {
            "master_lexicon": len(baseline_master),
            "gal": len(baseline_gal),
            "parallel_pairs": len(baseline_parallel),
            "sentence_pairs": len(baseline_sentence_pairs),
        },
        "runtime_deduped_counts": {
            "master_lexicon": len(master_rows),
            "gal": len(gal_rows),
            "parallel_pairs": len(parallel_rows),
            "sentence_pairs": len(sentence_rows),
        },
        "duplicates_removed": {
            "master_lexicon": len(baseline_master) + len(master_ready) - len(master_rows),
            "gal": len(baseline_gal) + len(gal_ready) - len(gal_rows),
            "parallel_pairs": len(baseline_parallel) + len(parallel_ready_rows) - len(parallel_rows),
            "sentence_pairs": len(baseline_sentence_pairs) + len(sentence_ready_rows) - len(sentence_rows),
        },
        "preserved_baseline_files": list(PRESERVED_BASELINE_FILES),
        "packaged_provenance_assets": [
            output_name
            for output_name, source_name in PROVENANCE_ASSETS.items()
            if (ready_dir / source_name).exists()
        ],
    }
    (output_dir / "mingrelian_runtime_build_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-private-data-root", type=Path, required=True)
    parser.add_argument("--ready-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    report = build_runtime_data(
        baseline_private_data_root=args.baseline_private_data_root,
        ready_dir=args.ready_dir,
        output_dir=args.output_dir,
    )
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
