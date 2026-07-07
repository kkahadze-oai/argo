#!/usr/bin/env python3
"""
Indexed dictionary access for the translation pipeline.

This module keeps the old grep-style behavior available, but moves file IO and
row scanning behind a cacheable store. Common standalone/exact lookups use
indexes; broad substring lookups remain as a compatibility fallback.
"""
from __future__ import annotations

import csv
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional


LOOKUP_SEPARATOR = "========\n"
MAX_LOOKUP_OUTPUT_CHARS = 10000

FIGURATIVE_MARKERS = {
    "ru": ("переносное значение", "перен."),
    "ka": ("გადატანილი მნიშვნელობით", "გადატ."),
}
TYPED_LEXICAL_RETRIEVAL_ENV = "ARGO_TYPED_LEXICAL_RETRIEVAL"
EXPLICIT_ALIAS_TAGS = frozenset({"alternative", "rare"})
KK_REFERENCE_PATTERN = re.compile(r"\s+(см\.|ср\.)\s*", re.IGNORECASE)
KK_OPTIONAL_FORM_PATTERN = re.compile(r"(?<=\S)\(([ა-ჰჷჸჶ]{1,3})\)")
KK_GEORGIAN_TRAILING_LOCATOR_PATTERN = re.compile(
    r"\s+\d{1,4}(?:\s+[ა-ჰჷჸჶ])?\s*$"
)


def typed_lexical_retrieval_enabled() -> bool:
    """Enable typed lexical sanitation; the environment variable is a kill switch."""
    return os.getenv(TYPED_LEXICAL_RETRIEVAL_ENV, "1").strip().casefold() in {
        "1",
        "true",
        "yes",
        "on",
    }


@dataclass(frozen=True)
class SentencePair:
    mingrelian: str
    english: str


@dataclass(frozen=True)
class GalEntry:
    russian: str
    mingrelian: str


@dataclass(frozen=True)
class KkEntry:
    mingrelian: str
    ipa: str
    russian: str
    georgian: str


@dataclass(frozen=True)
class ExplicitLexicalAlias:
    lemma: str
    form: str
    tags: tuple[str, ...]
    source_id: str


@dataclass(frozen=True)
class LexicalAliasEdge:
    source_form: str
    target_form: str
    relation_type: str
    source_id: str


@dataclass(frozen=True)
class LexicalAliasResolution:
    form: str
    relation_type: str
    source_id: str
    distance: int


@dataclass(frozen=True)
class KkHeadwordAnalysis:
    raw: str
    source_forms: tuple[str, ...]
    reference_forms: tuple[str, ...]
    preferred_forms: tuple[str, ...]
    relation_type: str
    requires_arbitration: bool


@dataclass(frozen=True)
class TranslationOverride:
    source_language: str
    target_language: str
    source_text: str
    target_text: str


@dataclass(frozen=True)
class SearchResult:
    output: str
    has_standalone_matches: bool


def get_data_path(filename: str) -> str:
    """Get a data path through the canonical translator data resolver."""
    from src.translator import data as translator_data

    return translator_data._get_data_path(filename)


def normalize_lookup_value(text: str) -> str:
    """Normalize user input and dictionary text for exact-match comparisons."""
    return re.sub(r"\s+", " ", (text or "").strip()).casefold()


def _dedupe_text(values: list[str]) -> tuple[str, ...]:
    retained = []
    seen = set()
    for value in values:
        cleaned = re.sub(r"\s+", " ", (value or "").strip(" ,;"))
        key = normalize_lookup_value(cleaned)
        if not key or key in seen:
            continue
        seen.add(key)
        retained.append(cleaned)
    return tuple(retained)


def _expand_optional_form(value: str) -> tuple[str, ...]:
    match = KK_OPTIONAL_FORM_PATTERN.search(value)
    if not match:
        return (value,)
    included = value[: match.start()] + match.group(1) + value[match.end() :]
    omitted = value[: match.start()] + value[match.end() :]
    return _dedupe_text(
        [
            expanded
            for candidate in (included, omitted)
            for expanded in _expand_optional_form(candidate)
        ]
    )


def _expand_compact_slash_form(value: str) -> tuple[str, ...]:
    if value.count("/") != 1 or any(character.isspace() for character in value):
        return (value,)
    left, right = (part.strip() for part in value.split("/", 1))
    if not left or not right or len(right) > 4:
        return (value,)
    if len(right) == 1:
        return _dedupe_text([left, left[:-1] + right])
    return _dedupe_text([left + right[1:], left[:-1] + right])


def expand_low_resource_forms(expression: str) -> tuple[str, ...]:
    """Expand explicit dictionary notation without fuzzy orthographic guessing."""
    cleaned = re.sub(r"\s+", " ", (expression or "").strip())
    if not cleaned:
        return ()
    if ":" in cleaned:
        cleaned = cleaned.split(":", 1)[0].strip()

    expanded = []
    for alternative in re.split(r"\s*(?://|,)\s*", cleaned):
        if not alternative:
            continue
        for optional_form in _expand_optional_form(alternative):
            expanded.extend(_expand_compact_slash_form(optional_form))
    return _dedupe_text(expanded)


def analyze_kk_headword(headword: str) -> KkHeadwordAnalysis:
    """Parse explicit variants and Russian see/compare markers in a KK headword."""
    raw = re.sub(r"\s+", " ", (headword or "").strip())
    reference_match = KK_REFERENCE_PATTERN.search(raw)
    if reference_match:
        source_forms = expand_low_resource_forms(raw[: reference_match.start()])
        reference_forms = expand_low_resource_forms(raw[reference_match.end() :])
        relation_type = (
            "kk_see_reference"
            if reference_match.group(1).casefold() == "см."
            else "kk_compare_reference"
        )
        preferred_forms = (
            _dedupe_text([*reference_forms, *source_forms])
            if relation_type == "kk_see_reference"
            else _dedupe_text([*source_forms, *reference_forms])
        )
        return KkHeadwordAnalysis(
            raw=raw,
            source_forms=source_forms,
            reference_forms=reference_forms,
            preferred_forms=preferred_forms,
            relation_type=relation_type,
            requires_arbitration=True,
        )

    source_forms = expand_low_resource_forms(raw)
    return KkHeadwordAnalysis(
        raw=raw,
        source_forms=source_forms,
        reference_forms=(),
        preferred_forms=source_forms,
        relation_type="kk_explicit_variant" if len(source_forms) > 1 else "",
        requires_arbitration=len(source_forms) > 1 or source_forms != (raw,),
    )


def truncate_lookup_output(output: str) -> str:
    """Keep lookup payloads bounded before they enter the LLM prompt."""
    if len(output) > MAX_LOOKUP_OUTPUT_CHARS:
        return output[:MAX_LOOKUP_OUTPUT_CHARS]
    return output


def normalize_gloss_segment(text: str) -> str:
    """Strip numbering and separators that are not meaningful translation content."""
    normalized = re.sub(r"\s+", " ", text).strip(" ;,\n\t")
    normalized = re.sub(r"^\d+\.\s*", "", normalized)
    normalized = re.sub(r"\s+\d+\.$", "", normalized)
    return normalized.strip(" ;,\n\t")


def strip_kk_gloss_locator(gloss: str, lang_code: str) -> str:
    """Remove Kajaia page/column locators that leaked into Georgian gloss cells."""
    if lang_code != "ka":
        return gloss
    return KK_GEORGIAN_TRAILING_LOCATOR_PATTERN.sub("", gloss or "").rstrip()


def split_figurative_gloss(gloss: str, lang_code: str) -> tuple[str, Optional[str]]:
    """Split a dictionary gloss into primary and figurative senses."""
    if typed_lexical_retrieval_enabled():
        gloss = strip_kk_gloss_locator(gloss, lang_code)
    markers = FIGURATIVE_MARKERS.get(lang_code, ())
    if not gloss or not markers:
        normalized = normalize_gloss_segment(gloss)
        return normalized, None

    lowered = gloss.lower()
    marker_position = min(
        (idx for marker in markers if (idx := lowered.find(marker)) != -1),
        default=-1,
    )
    if marker_position == -1:
        normalized = normalize_gloss_segment(gloss)
        return normalized, None

    matched_marker = next(marker for marker in markers if lowered.find(marker) == marker_position)
    primary = normalize_gloss_segment(gloss[:marker_position])
    secondary = normalize_gloss_segment(gloss[marker_position + len(matched_marker):])
    return primary, secondary or None


def split_kk_gloss_senses(gloss: str, lang_code: str) -> tuple[tuple[str, bool], ...]:
    """Return clean ordered KK senses and mark figurative senses explicitly."""
    normalized = re.sub(
        r"\s+",
        " ",
        strip_kk_gloss_locator(gloss, lang_code).strip(),
    )
    if not normalized:
        return ()

    markers = FIGURATIVE_MARKERS.get(lang_code, ())
    lowered = normalized.casefold()
    marker_position = min(
        (position for marker in markers if (position := lowered.find(marker)) != -1),
        default=-1,
    )
    if marker_position == -1:
        sections = ((normalized, False),)
    else:
        matched_marker = next(
            marker for marker in markers if lowered.find(marker) == marker_position
        )
        sections = (
            (normalized[:marker_position], False),
            (normalized[marker_position + len(matched_marker) :], True),
        )

    senses = []
    for section, figurative in sections:
        numbered = re.split(r"(?:^|\s+)\d+\.\s*", section)
        for sense in numbered:
            cleaned = normalize_gloss_segment(sense)
            if cleaned:
                senses.append((cleaned, figurative))
    return tuple(dict.fromkeys(senses))


def format_kk_entry(mingrelian: str, russian: str, georgian: str) -> str:
    """Format a kk.tsv entry with figurative senses clearly marked as secondary."""
    ru_primary, ru_figurative = split_figurative_gloss(russian, "ru")
    ka_primary, ka_figurative = split_figurative_gloss(georgian, "ka")

    lines = [f"Mingrelian: {mingrelian}"]
    if ru_primary:
        lines.append(f"Russian primary meaning: {ru_primary}")
    if ru_figurative:
        lines.append(f"Russian secondary figurative meaning: {ru_figurative}")
    if ka_primary:
        lines.append(f"Georgian primary meaning: {ka_primary}")
    if ka_figurative:
        lines.append(f"Georgian secondary figurative meaning: {ka_figurative}")
    return "\n".join(lines)


def choose_kk_bridge_gloss(
    russian: str,
    georgian: str,
    target_lang: Optional[str],
) -> tuple[str, str]:
    """
    Pick the safest gloss for direct bridging from kk.tsv.

    Russian glosses bridge to English more reliably than Georgian glosses in the
    current pipeline, so prefer Russian when producing English.
    """
    if typed_lexical_retrieval_enabled():
        russian_senses = split_kk_gloss_senses(russian, "ru")
        georgian_senses = split_kk_gloss_senses(georgian, "ka")
        russian_primary = next(
            (sense for sense, figurative in russian_senses if not figurative),
            "",
        )
        georgian_primary = next(
            (sense for sense, figurative in georgian_senses if not figurative),
            "",
        )
    else:
        russian_primary, _ = split_figurative_gloss(russian, "ru")
        georgian_primary, _ = split_figurative_gloss(georgian, "ka")

    if target_lang == "english":
        if russian_primary:
            return russian_primary, "ru"
        if georgian_primary:
            return georgian_primary, "ka"
    elif target_lang == "georgian":
        if georgian_primary:
            return georgian_primary, "ka"
        if russian_primary:
            return russian_primary, "ru"

    if georgian_primary:
        return georgian_primary, "ka"
    if russian_primary:
        return russian_primary, "ru"
    return "", ""


def is_standalone_match(text: str, word: str) -> bool:
    """
    Check if word appears as a standalone word in text.

    Supports Mingrelian headword notations like `ნუმ(უ)` by allowing
    punctuation between letters while still enforcing standalone boundaries.
    """
    word = (word or "").strip()
    if not word:
        return False
    return _compiled_word_pattern(word, standalone=True).search(text) is not None


def is_substring_match(text: str, word: str) -> bool:
    """Like `word in text`, but also handles punctuation inside headword forms."""
    word = (word or "").strip()
    if not word:
        return False
    if word in text:
        return True
    return _compiled_word_pattern(word, standalone=False).search(text) is not None


@lru_cache(maxsize=4096)
def _compiled_word_pattern(word: str, standalone: bool) -> re.Pattern:
    escaped = re.escape(word)
    if len(word) <= 2:
        core = escaped
    else:
        sep = r"[^\w\s]*"
        core = sep.join(re.escape(ch) for ch in word)

    if standalone:
        pattern = r"(?<!\w)" + core + r"(?!\w)"
    else:
        pattern = core

    return re.compile(pattern, re.IGNORECASE)


def _data_file_cache_key(filename: str) -> tuple[str, Optional[int]]:
    """Build a cache key that invalidates when a data file changes on disk."""
    file_path = get_data_path(filename)
    try:
        mtime_ns = Path(file_path).stat().st_mtime_ns
    except FileNotFoundError:
        return file_path, None
    return file_path, mtime_ns


def _read_tsv_rows(file_path: str, expected_columns: int) -> list[list[str]]:
    try:
        lines = Path(file_path).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []

    rows: list[list[str]] = []
    for line in lines:
        parts = [part.strip() for part in line.split("\t")]
        if len(parts) >= expected_columns:
            rows.append(parts)
    return rows


def _load_sentence_pairs(file_path: str, mtime_ns: Optional[int]) -> tuple[SentencePair, ...]:
    if mtime_ns is None:
        return ()

    rows = []
    for parts in _read_tsv_rows(file_path, 2):
        mingrelian, english = parts[0], parts[1]
        if (
            normalize_lookup_value(mingrelian).lstrip("\ufeff") == "mingrelian"
            and normalize_lookup_value(english) == "english"
        ):
            continue
        if mingrelian and english:
            rows.append(SentencePair(mingrelian=mingrelian, english=english))
    return tuple(rows)


def _load_gal_entries(file_path: str, mtime_ns: Optional[int]) -> tuple[GalEntry, ...]:
    if mtime_ns is None:
        return ()

    rows = []
    for index, parts in enumerate(_read_tsv_rows(file_path, 2)):
        russian, mingrelian = parts[0], parts[1]
        if index == 0 and russian.casefold() == "russian" and mingrelian.casefold() == "mingrelian":
            continue
        if russian and mingrelian:
            rows.append(GalEntry(russian=russian, mingrelian=mingrelian))
    return tuple(rows)


def _load_kk_entries(
    file_path: str,
    mtime_ns: Optional[int],
    typed_lexical_retrieval: bool = False,
) -> tuple[KkEntry, ...]:
    if mtime_ns is None:
        return ()

    rows = []
    for index, parts in enumerate(_read_tsv_rows(file_path, 4)):
        mingrelian, ipa, russian, georgian = parts[0], parts[1], parts[2], parts[3]
        if (
            index == 0
            and mingrelian.casefold() == "word"
            and ipa.casefold() == "ipa"
            and russian.casefold() == "russian_def"
            and georgian.casefold() == "georgian_def"
        ):
            continue
        keep_reference = (
            typed_lexical_retrieval
            and mingrelian
            and KK_REFERENCE_PATTERN.search(mingrelian) is not None
        )
        if mingrelian and (russian or georgian or keep_reference):
            rows.append(
                KkEntry(
                    mingrelian=mingrelian,
                    ipa=ipa,
                    russian=russian,
                    georgian=georgian,
                )
            )
    return tuple(rows)


def _load_explicit_lexical_aliases(
    file_path: str,
    mtime_ns: Optional[int],
) -> tuple[ExplicitLexicalAlias, ...]:
    if mtime_ns is None:
        return ()

    try:
        with Path(file_path).open("r", encoding="utf-8-sig", newline="") as file:
            aliases = []
            for row in csv.DictReader(file, delimiter="\t"):
                lemma = (row.get("lemma") or "").strip()
                form = (row.get("form") or "").strip()
                tags = tuple(
                    tag.strip().casefold()
                    for tag in (row.get("tags") or "").split(";")
                    if tag.strip()
                )
                if (
                    lemma
                    and form
                    and "alternative" in tags
                    and set(tags).issubset(EXPLICIT_ALIAS_TAGS)
                ):
                    aliases.append(
                        ExplicitLexicalAlias(
                            lemma=lemma,
                            form=form,
                            tags=tags,
                            source_id=(row.get("source_id") or "").strip(),
                        )
                    )
    except FileNotFoundError:
        return ()
    return tuple(aliases)


def _load_translation_overrides(
    file_path: str,
    mtime_ns: Optional[int],
) -> tuple[TranslationOverride, ...]:
    if mtime_ns is None:
        return ()

    rows = []
    for parts in _read_tsv_rows(file_path, 4):
        source_language, target_language, source_text, target_text = parts[:4]
        if (
            normalize_lookup_value(source_language).lstrip("\ufeff") == "source_language"
            and normalize_lookup_value(target_language) == "target_language"
        ):
            continue
        if source_language and target_language and source_text and target_text:
            rows.append(
                TranslationOverride(
                    source_language=source_language,
                    target_language=target_language,
                    source_text=source_text,
                    target_text=target_text,
                )
            )
    return tuple(rows)


def _load_context_entries(file_path: str, mtime_ns: Optional[int]) -> tuple[str, ...]:
    if mtime_ns is None:
        return ()

    try:
        context_text = Path(file_path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return ()

    entries = re.split(r"\n\s*\n", context_text.strip())
    return tuple(entry.strip() for entry in entries if entry.strip())


def _lookup_terms(*texts: str) -> set[str]:
    terms: set[str] = set()
    for text in texts:
        normalized = normalize_lookup_value(text)
        if normalized:
            terms.add(normalized)
        for token in re.findall(r"\w+", text or "", flags=re.UNICODE):
            token_normalized = normalize_lookup_value(token)
            if token_normalized:
                terms.add(token_normalized)
    return terms


def _add_index_value(index: dict[str, list[int]], key: str, row_index: int) -> None:
    if not key:
        return
    bucket = index[key]
    if not bucket or bucket[-1] != row_index:
        bucket.append(row_index)


def _build_index(rows: tuple, fields: Callable[[object], tuple[str, ...]]) -> dict[str, tuple[int, ...]]:
    index: dict[str, list[int]] = defaultdict(list)
    for row_index, row in enumerate(rows):
        for term in _lookup_terms(*fields(row)):
            _add_index_value(index, term, row_index)
    return {key: tuple(value) for key, value in index.items()}


def _build_exact_index(rows: tuple, fields: Callable[[object], tuple[str, ...]]) -> dict[str, tuple[int, ...]]:
    index: dict[str, list[int]] = defaultdict(list)
    for row_index, row in enumerate(rows):
        for field in fields(row):
            _add_index_value(index, normalize_lookup_value(field), row_index)
    return {key: tuple(value) for key, value in index.items()}


def _translation_override_key(source_language: str, target_language: str, source_text: str) -> str:
    return "\t".join(
        (
            normalize_lookup_value(source_language),
            normalize_lookup_value(target_language),
            normalize_lookup_value(source_text),
        )
    )


def _build_translation_override_index(rows: tuple[TranslationOverride, ...]) -> dict[str, tuple[int, ...]]:
    index: dict[str, list[int]] = defaultdict(list)
    for row_index, row in enumerate(rows):
        _add_index_value(
            index,
            _translation_override_key(row.source_language, row.target_language, row.source_text),
            row_index,
        )
    return {key: tuple(value) for key, value in index.items()}


def _add_alias_edge(
    edges: dict[str, list[LexicalAliasEdge]],
    *,
    source_form: str,
    target_form: str,
    relation_type: str,
    source_id: str,
) -> None:
    source_key = normalize_lookup_value(source_form)
    target_key = normalize_lookup_value(target_form)
    if not source_key or not target_key or source_key == target_key:
        return
    edge = LexicalAliasEdge(
        source_form=source_form,
        target_form=target_form,
        relation_type=relation_type,
        source_id=source_id,
    )
    if edge not in edges[source_key]:
        edges[source_key].append(edge)


def _connect_equivalent_forms(
    edges: dict[str, list[LexicalAliasEdge]],
    forms: tuple[str, ...],
    *,
    relation_type: str,
    source_id: str,
) -> None:
    if len(forms) < 2:
        return
    anchor = forms[0]
    for form in forms[1:]:
        _add_alias_edge(
            edges,
            source_form=anchor,
            target_form=form,
            relation_type=relation_type,
            source_id=source_id,
        )
        _add_alias_edge(
            edges,
            source_form=form,
            target_form=anchor,
            relation_type=relation_type,
            source_id=source_id,
        )


class DictionaryStore:
    """Cached dictionary rows plus indexes for common exact/standalone lookups."""

    def __init__(
        self,
        *,
        typed_lexical_retrieval: bool,
        explicit_lexical_aliases: tuple[ExplicitLexicalAlias, ...],
        translation_overrides: tuple[TranslationOverride, ...],
        sentence_pairs: tuple[SentencePair, ...],
        gal_entries: tuple[GalEntry, ...],
        kk_entries: tuple[KkEntry, ...],
        context_key: tuple[str, Optional[int]],
    ) -> None:
        self.typed_lexical_retrieval = typed_lexical_retrieval
        self.explicit_lexical_aliases = explicit_lexical_aliases
        self.translation_overrides = translation_overrides
        self.sentence_pairs = sentence_pairs
        self.gal_entries = gal_entries
        self.kk_entries = kk_entries
        self._context_key = context_key
        self._context_entries: Optional[tuple[str, ...]] = None
        self._context_index: Optional[dict[str, tuple[int, ...]]] = None
        self._kk_headword_analyses = tuple(
            analyze_kk_headword(row.mingrelian) for row in kk_entries
        )
        self._kk_analysis_by_row = {
            row: analysis
            for row, analysis in zip(kk_entries, self._kk_headword_analyses)
        }
        clean_exact: dict[str, list[int]] = defaultdict(list)
        alias_edges: dict[str, list[LexicalAliasEdge]] = defaultdict(list)
        if typed_lexical_retrieval:
            for row_index, analysis in enumerate(self._kk_headword_analyses):
                source_id = f"kk.tsv:entry-{row_index + 1}"
                all_forms = _dedupe_text(
                    [*analysis.source_forms, *analysis.reference_forms]
                )
                for form in all_forms:
                    _add_index_value(
                        clean_exact,
                        normalize_lookup_value(form),
                        row_index,
                    )
                _connect_equivalent_forms(
                    alias_edges,
                    analysis.source_forms,
                    relation_type="kk_explicit_variant",
                    source_id=source_id,
                )
                _connect_equivalent_forms(
                    alias_edges,
                    analysis.reference_forms,
                    relation_type="kk_explicit_variant",
                    source_id=source_id,
                )
                for source_form in analysis.source_forms:
                    for reference_form in analysis.reference_forms:
                        _add_alias_edge(
                            alias_edges,
                            source_form=source_form,
                            target_form=reference_form,
                            relation_type=analysis.relation_type,
                            source_id=source_id,
                        )
                        if analysis.relation_type == "kk_compare_reference":
                            _add_alias_edge(
                                alias_edges,
                                source_form=reference_form,
                                target_form=source_form,
                                relation_type=analysis.relation_type,
                                source_id=source_id,
                            )

            for alias in explicit_lexical_aliases:
                relation_type = (
                    "explicit_alternative_rare"
                    if "rare" in alias.tags
                    else "explicit_alternative"
                )
                _add_alias_edge(
                    alias_edges,
                    source_form=alias.form,
                    target_form=alias.lemma,
                    relation_type=relation_type,
                    source_id=alias.source_id,
                )
                _add_alias_edge(
                    alias_edges,
                    source_form=alias.lemma,
                    target_form=alias.form,
                    relation_type=relation_type,
                    source_id=alias.source_id,
                )

        self._kk_clean_mingrelian_exact = {
            key: tuple(value) for key, value in clean_exact.items()
        }
        self._lexical_alias_edges = {
            key: tuple(value) for key, value in alias_edges.items()
        }

        self._sentence_index = _build_index(
            sentence_pairs,
            lambda row: (row.mingrelian, row.english),
        )
        self._gal_index = _build_index(
            gal_entries,
            lambda row: (row.russian, row.mingrelian),
        )
        self._kk_index = _build_index(
            kk_entries,
            lambda row: (row.mingrelian, row.ipa, row.russian, row.georgian),
        )

        self._sentence_mingrelian_exact = _build_exact_index(sentence_pairs, lambda row: (row.mingrelian,))
        self._sentence_english_exact = _build_exact_index(sentence_pairs, lambda row: (row.english,))
        self._gal_russian_exact = _build_exact_index(gal_entries, lambda row: (row.russian,))
        self._gal_mingrelian_exact = _build_exact_index(gal_entries, lambda row: (row.mingrelian,))
        self._kk_mingrelian_exact = _build_exact_index(kk_entries, lambda row: (row.mingrelian,))
        self._kk_russian_exact = _build_exact_index(kk_entries, lambda row: (row.russian,))
        self._kk_georgian_exact = _build_exact_index(kk_entries, lambda row: (row.georgian,))
        self._translation_override_exact = _build_translation_override_index(translation_overrides)

    @property
    def context_entries(self) -> tuple[str, ...]:
        self._ensure_context_loaded()
        return self._context_entries or ()

    def exact_sentence_mingrelian(self, text: str) -> tuple[SentencePair, ...]:
        return self._rows_for_exact(self.sentence_pairs, self._sentence_mingrelian_exact, text)

    def exact_sentence_english(self, text: str) -> tuple[SentencePair, ...]:
        return self._rows_for_exact(self.sentence_pairs, self._sentence_english_exact, text)

    def exact_gal_russian(self, text: str) -> tuple[GalEntry, ...]:
        return self._rows_for_exact(self.gal_entries, self._gal_russian_exact, text)

    def exact_gal_mingrelian(self, text: str) -> tuple[GalEntry, ...]:
        return self._rows_for_exact(self.gal_entries, self._gal_mingrelian_exact, text)

    def resolve_low_resource_forms(
        self,
        text: str,
        *,
        max_depth: int = 3,
    ) -> tuple[LexicalAliasResolution, ...]:
        cleaned = re.sub(r"\s+", " ", (text or "").strip())
        if not cleaned:
            return ()
        results = [
            LexicalAliasResolution(
                form=cleaned,
                relation_type="exact_surface",
                source_id="",
                distance=0,
            )
        ]
        if not self.typed_lexical_retrieval:
            return tuple(results)

        queue = [(cleaned, 0)]
        seen = {normalize_lookup_value(cleaned)}
        while queue:
            current_form, distance = queue.pop(0)
            if distance >= max_depth:
                continue
            for edge in self._lexical_alias_edges.get(
                normalize_lookup_value(current_form),
                (),
            ):
                target_key = normalize_lookup_value(edge.target_form)
                if not target_key or target_key in seen:
                    continue
                seen.add(target_key)
                results.append(
                    LexicalAliasResolution(
                        form=edge.target_form,
                        relation_type=edge.relation_type,
                        source_id=edge.source_id,
                        distance=distance + 1,
                    )
                )
                queue.append((edge.target_form, distance + 1))
        return tuple(results)

    def kk_mingrelian_candidate_forms(self, row: KkEntry) -> tuple[str, ...]:
        if not self.typed_lexical_retrieval:
            return (row.mingrelian,)
        analysis = self._kk_analysis_by_row.get(row)
        if not analysis:
            return (row.mingrelian,)
        return analysis.preferred_forms or (row.mingrelian,)

    def kk_entry_requires_arbitration(self, row: KkEntry) -> bool:
        if not self.typed_lexical_retrieval:
            return False
        analysis = self._kk_analysis_by_row.get(row)
        return bool(analysis and analysis.requires_arbitration)

    def exact_kk_mingrelian(self, text: str) -> tuple[KkEntry, ...]:
        if not self.typed_lexical_retrieval:
            return self._rows_for_exact(self.kk_entries, self._kk_mingrelian_exact, text)

        row_indexes = []
        seen_indexes = set()
        for resolution in self.resolve_low_resource_forms(text):
            for row_index in self._kk_clean_mingrelian_exact.get(
                normalize_lookup_value(resolution.form),
                (),
            ):
                if row_index not in seen_indexes:
                    seen_indexes.add(row_index)
                    row_indexes.append(row_index)

        rows = tuple(self.kk_entries[row_index] for row_index in row_indexes)
        gloss_rows = tuple(row for row in rows if row.russian or row.georgian)
        return gloss_rows or rows

    def exact_kk_russian(self, text: str) -> tuple[KkEntry, ...]:
        return self._rows_for_exact(self.kk_entries, self._kk_russian_exact, text)

    def exact_kk_georgian(self, text: str) -> tuple[KkEntry, ...]:
        return self._rows_for_exact(self.kk_entries, self._kk_georgian_exact, text)

    def exact_translation_overrides(
        self,
        source_language: str,
        target_language: str,
        source_text: str,
    ) -> tuple[TranslationOverride, ...]:
        key = _translation_override_key(source_language, target_language, source_text)
        row_indexes = self._translation_override_exact.get(key, ())
        return tuple(self.translation_overrides[row_index] for row_index in row_indexes)

    @lru_cache(maxsize=4096)
    def search_sentence_pairs(self, word: str, *, standalone_only: bool = False) -> SearchResult:
        return self._search_rows(
            word=word,
            rows=self.sentence_pairs,
            index=self._sentence_index,
            standalone_text=lambda row: (row.mingrelian, row.english),
            substring_text=lambda row: f"{row.mingrelian}\t{row.english}",
            format_entry=lambda row: f"Mingrelian: {row.mingrelian}\nEnglish: {row.english}\n",
            standalone_only=standalone_only,
        )

    @lru_cache(maxsize=4096)
    def search_gal(self, word: str, *, standalone_only: bool = False) -> SearchResult:
        return self._search_rows(
            word=word,
            rows=self.gal_entries,
            index=self._gal_index,
            standalone_text=lambda row: (row.mingrelian, row.russian),
            substring_text=lambda row: f"{row.russian}\t{row.mingrelian}",
            format_entry=lambda row: f"Mingrelian: {row.mingrelian}\nRussian: {row.russian}\n",
            standalone_only=standalone_only,
        )

    @lru_cache(maxsize=4096)
    def search_kk(self, word: str, *, standalone_only: bool = False) -> SearchResult:
        return self._search_rows(
            word=word,
            rows=self.kk_entries,
            index=self._kk_index,
            standalone_text=lambda row: (row.mingrelian, row.russian, row.georgian),
            substring_text=lambda row: "\t".join((row.mingrelian, row.ipa, row.russian, row.georgian)),
            format_entry=lambda row: format_kk_entry(row.mingrelian, row.russian, row.georgian) + "\n",
            standalone_only=standalone_only,
        )

    @lru_cache(maxsize=4096)
    def search_context(self, word: str, *, standalone_only: bool = False) -> str:
        self._ensure_context_loaded()
        result = self._search_rows(
            word=word,
            rows=self._context_entries or (),
            index=self._context_index or {},
            standalone_text=lambda entry: (entry,),
            substring_text=lambda entry: entry,
            format_entry=lambda entry: entry.strip() + "\n",
            standalone_only=standalone_only,
        )
        return result.output

    def _ensure_context_loaded(self) -> None:
        if self._context_entries is not None and self._context_index is not None:
            return

        context_entries = _load_context_entries(*self._context_key)
        self._context_entries = context_entries
        self._context_index = _build_index(
            context_entries,
            lambda entry: (entry,),
        )

    def _rows_for_exact(self, rows: tuple, index: dict[str, tuple[int, ...]], text: str) -> tuple:
        row_indexes = index.get(normalize_lookup_value(text), ())
        return tuple(rows[row_index] for row_index in row_indexes)

    def _candidate_indexes(self, index: dict[str, tuple[int, ...]], word: str) -> tuple[int, ...]:
        return index.get(normalize_lookup_value(word), ())

    def _search_rows(
        self,
        *,
        word: str,
        rows: tuple,
        index: dict[str, tuple[int, ...]],
        standalone_text: Callable[[object], tuple[str, ...]],
        substring_text: Callable[[object], str],
        format_entry: Callable[[object], str],
        standalone_only: bool,
    ) -> SearchResult:
        if not rows:
            return SearchResult("", False)

        candidate_indexes = self._candidate_indexes(index, word)
        standalone_indexes = candidate_indexes or range(len(rows))

        standalone_parts = [LOOKUP_SEPARATOR]
        for row_index in standalone_indexes:
            row = rows[row_index]
            if any(is_standalone_match(text, word) for text in standalone_text(row)):
                standalone_parts.append(format_entry(row))
                standalone_parts.append(LOOKUP_SEPARATOR)

        if len(standalone_parts) > 1:
            return SearchResult("".join(standalone_parts), True)

        if standalone_only:
            return SearchResult("", False)

        substring_parts = [LOOKUP_SEPARATOR]
        for row in rows:
            if is_substring_match(substring_text(row), word):
                substring_parts.append(format_entry(row))
                substring_parts.append(LOOKUP_SEPARATOR)

        if len(substring_parts) > 1:
            return SearchResult("".join(substring_parts), False)
        return SearchResult("", False)


def get_dictionary_store() -> DictionaryStore:
    """Return a cached store, invalidated by source file modification times."""
    return _get_dictionary_store_cached(
        typed_lexical_retrieval_enabled(),
        _data_file_cache_key("enwiktionary_kaikki_mingrelian_forms_not_loaded.tsv"),
        _data_file_cache_key("translation_overrides.tsv"),
        _data_file_cache_key("sentence_pairs.tsv"),
        _data_file_cache_key("gal.tsv"),
        _data_file_cache_key("kk.tsv"),
        _data_file_cache_key("context_source.txt"),
    )


@lru_cache(maxsize=4)
def _get_dictionary_store_cached(
    typed_lexical_retrieval: bool,
    explicit_lexical_aliases_key: tuple[str, Optional[int]],
    translation_overrides_key: tuple[str, Optional[int]],
    sentence_pairs_key: tuple[str, Optional[int]],
    gal_key: tuple[str, Optional[int]],
    kk_key: tuple[str, Optional[int]],
    context_key: tuple[str, Optional[int]],
) -> DictionaryStore:
    return DictionaryStore(
        typed_lexical_retrieval=typed_lexical_retrieval,
        explicit_lexical_aliases=_load_explicit_lexical_aliases(
            *explicit_lexical_aliases_key
        ),
        translation_overrides=_load_translation_overrides(*translation_overrides_key),
        sentence_pairs=_load_sentence_pairs(*sentence_pairs_key),
        gal_entries=_load_gal_entries(*gal_key),
        kk_entries=_load_kk_entries(
            *kk_key,
            typed_lexical_retrieval=typed_lexical_retrieval,
        ),
        context_key=context_key,
    )
