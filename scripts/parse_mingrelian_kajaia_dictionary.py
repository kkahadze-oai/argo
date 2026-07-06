#!/usr/bin/env python3
"""Parse the Kajaia Mingrelian dictionary dump into audit TSVs.

This is intentionally an extraction boundary, not a runtime-data builder.
The source has wrapped lines and occasional duplicated metadata, so every row
keeps its source span and unresolved structure is marked instead of repaired.

The legacy block-level outputs remain the broad diplomatic inventory.  The
sense outputs are deliberately narrower: numbered senses are split only when
their markers form a complete 1..N sequence, references are typed instead of
being promoted as translations, and the ready-compatible projection contains
only directly supported simple lexical glosses.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SOURCE = WORKSPACE_ROOT / "argo" / "private_data" / "context_source.txt"
DEFAULT_OUTPUT_DIR = WORKSPACE_ROOT / "output" / "mingrelian" / "audit" / "structured"
DEFAULT_CANDIDATES = DEFAULT_OUTPUT_DIR / "kajaia_dictionary_candidates.tsv"
DEFAULT_REVIEW = DEFAULT_OUTPUT_DIR / "kajaia_dictionary_review.tsv"
DEFAULT_SENSE_CANDIDATES = DEFAULT_OUTPUT_DIR / "kajaia_dictionary_sense_candidates.tsv"
DEFAULT_SENSE_REVIEW = DEFAULT_OUTPUT_DIR / "kajaia_dictionary_sense_review.tsv"
DEFAULT_SENSE_REJECT = DEFAULT_OUTPUT_DIR / "kajaia_dictionary_sense_reject.tsv"
DEFAULT_READY_PROJECTION = (
    WORKSPACE_ROOT / "output" / "mingrelian" / "ready"
    / "kajaia_mingrelian_georgian_lexical_ready.tsv"
)
SOURCE_ID = "kajaia_dictionary_context_source"
SOURCE_FAMILY = "kajaia_dictionary_context_source"
SOURCE_PATH = "argo/private_data/context_source.txt"

CANDIDATE_FIELDS = (
    "source_id",
    "lemma_id",
    "number",
    "source_line_start",
    "source_line_end",
    "raw_first_definition_line",
    "headword_forms",
    "parenthesized_inflection",
    "georgian_definition",
    "examples",
    "cross_references",
    "uncertainty_flags",
)
REVIEW_FIELDS = CANDIDATE_FIELDS + ("review_reason", "raw_block")
SENSE_FIELDS = (
    "source_id",
    "candidate_id",
    "lemma_id",
    "number",
    "sense_index",
    "printed_sense_number",
    "source_line_start",
    "source_line_end",
    "block_source_line_start",
    "block_source_line_end",
    "headword_forms",
    "parenthesized_inflection",
    "georgian_gloss",
    "examples",
    "relation_types",
    "relation_targets",
    "relation_raw",
    "confidence",
    "status",
    "status_reason",
    "pattern_type",
    "strict_ready_gloss",
    "strict_review_reason",
    "uncertainty_flags",
    "sense_intro",
    "sense_text",
    "raw_sense_text",
)
SENSE_REVIEW_FIELDS = SENSE_FIELDS + ("review_reason",)
SENSE_REJECT_FIELDS = SENSE_FIELDS + ("reject_reason", "raw_block")
READY_PROJECTION_FIELDS = (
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
    "lemma_id",
    "number",
    "sense_index",
    "pattern_type",
    "review_reason",
    "original_text",
)

LEMMA_RE = re.compile(r"^Lemma:\s*(.*?)\s*$")
NUMBER_RE = re.compile(r"^Number:\s*(.*?)\s*$")
REFERENCE_RE = re.compile(r"(?:იხ\.|შდრ\.)\s*([^.;]+(?:[.;]|$))")
SENTENCE_BREAK_RE = re.compile(r"[.!?]\s+")
NUMBERED_SENSE_RE = re.compile(r"(?<!\S)(?P<number>[1-9]\d*)\.\s+")
TYPED_REFERENCE_RE = re.compile(
    r"(?P<label>იხ\.|შდრ\.)\s*(?P<targets>[^.;]+)(?P<terminal>[.;]|$)"
)
SAME_AS_RE = re.compile(
    r"იგივეა,\s*რაც\s+(?P<targets>.+?)(?=\s+--|[.;:]|$)"
)
GEORGIAN_TOKEN_RE = re.compile(r"^[\u10A0-\u10FF]+(?:[-'’][\u10A0-\u10FF]+)*$")
GEORGIAN_GLOSS_RE = re.compile(
    r"^[\u10A0-\u10FF]+(?:[-'’][\u10A0-\u10FF]+)*"
    r"(?:[ ,;]+[\u10A0-\u10FF]+(?:[-'’][\u10A0-\u10FF]+)*)*$"
)
HOMONYM_SUFFIX_RE = re.compile(
    r"^(?P<form>[\u10A0-\u10FF]+(?:[-'’][\u10A0-\u10FF]+)*)(?P<index>\d+)$"
)
PROTECTED_ABBREVIATIONS = (
    "ანატ.",
    "ანთროპ.",
    "აფხაზ.",
    "ბოტან.",
    "გადატ.",
    "გრდმ.",
    "გრდუვ.",
    "გურ.",
    "დიალ.",
    "ენტომ.",
    "ზმნზ.",
    "ზოოლ.",
    "კაუზ.",
    "კნინ.",
    "ლაზ.",
    "მიმღ.",
    "მრავლ.",
    "რელიგ.",
    "რუს.",
    "სვან.",
    "ტოპონ.",
    "ქართ.",
    "შდრ.",
    "შორსდ.",
    "ხმაბაძვ.",
    "ძვ.",
)
DOMAIN_LABELS = (
    "ანატ.",
    "ანთროპ.",
    "ბოტან.",
    "ზოოლ.",
    "რელიგ.",
    "ტოპონ.",
    "ხმაბაძვ.",
    "ენტომ.",
)
GRAMMAR_OR_META_MARKERS = (
    "სახელი ",
    " ზმნისა",
    " ზმნათა",
    "მიმღ.",
    "ნაწილაკ",
    "სუფიქს",
    "პრეფიქს",
    "ზმნისწინ",
    "კავშირ",
    "გრდმ.",
    "გრდუვ.",
    "კაუზ.",
)
UNSAFE_READY_MARKERS = (
    "ანთროპ.",
    "ანატომ.",
    "ბ.-მარტ.",
    "ბ.-მარტვ.",
    "ბერძ.",
    "ბერძნ.",
    "გადატ.",
    "განუსაზღვ.",
    "განსაზღვრ.",
    "დადასტ.",
    "დამცირ.",
    "დაცინ.",
    "ეთნოგრ.",
    "კავშ.",
    "კნინობ.",
    "კუთვნ.",
    "მაგ.",
    "მოფერ.",
    "მაპირისპ.",
    "ნაცვალ.",
    "ნაცვალსახ.",
    "საკუთ.",
    "სოფ.",
    "სიტყვ.-სიტყვ.",
    "ტოპონ.",
    "ჩვენებ.",
    "ხმაბაძ.",
    "ზმნიზ.",
    "ხელოვნ.",
    "მნიშვნელობა გაურკვევ",
)
# Full-file independent QA tranche demotions.  These are source numbers whose
# printed row boundaries remain unsafe even after the general structural
# filters above; keeping the list in code makes the ready projection
# deterministic and keeps every demoted row in the review TSV.
INDEPENDENT_QA_REJECT_NUMBERS = {
    "8", "72", "128", "130", "142", "207", "275", "287", "424", "464",
    "509", "588", "591", "620", "770", "872", "1007", "1027", "1117",
    "1149", "1285", "1325", "1372", "1696", "1783", "1784", "2263",
    "2286", "2287", "2294", "2295", "2306", "2345", "2346", "2651",
    "2652", "2653", "2676", "2678", "2717", "2723", "2746", "2952",
    "2966", "3001", "3014", "3263", "3277", "3283", "3519", "3627",
    "3931", "3960", "3999", "4006", "4057", "4086", "4089", "4090",
    "4129", "4166", "4167", "4257", "4348", "4617", "4645", "4647",
    "4753", "4783", "4827", "5016", "5098", "5345", "5395", "5563",
    "5635", "5637", "5893", "5979", "5989", "6218", "6302", "6322",
    "6428", "6467", "6483", "6495", "6776", "6917", "7093", "7129",
    "7133", "7291", "7432", "7441", "7461", "7504", "7542", "7576",
    "7580", "7605", "7660", "7700", "7981", "8047", "8110", "8620",
    "8656", "8703", "8774", "9114", "9406", "9426", "9474", "9475",
    "9476", "9607", "10135", "10392", "10467", "10848", "11027",
    "11346", "11476", "11533", "11627", "11893", "11911", "12002",
    "12006", "12072", "12119", "12135", "12208", "12305", "12336",
    "12616", "12697", "12714", "12719", "12730", "12840", "12978",
    "13027", "13213", "13214", "13215", "13427", "13478", "13589",
    "13631", "13673", "13728", "14041", "14042", "14105", "14272",
    "14384", "14599", "14601", "14620", "14621", "14644", "15072",
    "15101", "15199", "15315", "16030", "16165", "16259", "16326",
    "16333", "16366", "16749", "16782", "17147", "17364", "17388",
    "17674", "17732", "17734", "17775", "17850", "18000", "18219",
    "18221", "18368", "18870", "19406", "19413", "19427", "19501",
    "19748", "19791", "19900", "19912", "19915", "19999", "20014",
    "20778", "20930", "21065", "21067", "21110", "21112", "21184",
    "21516", "21800", "22071", "22336", "22344", "22539", "22652",
    "23128", "23406", "23447", "23821", "23822", "23852", "24236",
    "24248", "24284", "24449", "24933", "25097", "25169", "25242",
    "25448", "25454", "25532", "25670", "25887", "25907", "25989",
    "26098", "26196", "26314", "26373", "26390", "26422", "26528",
    "26916", "27009", "27010", "27311", "27573", "27666", "27704",
    "27722", "27866", "27972", "28206", "28280", "28281", "28284",
    "28285", "28318", "28331", "28448", "28506", "28648", "28757",
    "28862", "28912", "28923", "28984", "29057", "29185", "29192",
    "29195", "29204", "29346", "29382", "29418", "29440", "29489",
    "29551", "29564", "29569", "29592", "29593", "29594", "29635",
}

READY_BLOCKING_FLAGS = {
    "conflicting_numbers",
    "duplicate_number_metadata",
    "editorial_brace_notation",
}
# These source abbreviations can look like one-word glosses when later prose
# contains an example separator.  They are labels, never lexical projections.
NON_LEXICAL_READY_GLOSSES = {
    "ანატ",
    "ანთროპ",
    "აფხაზ",
    "ბოტან",
    "გადატ",
    "გურ",
    "დიალ",
    "ზმნზ",
    "ზოოლ",
    "თევზ",
    "კნინ",
    "კუთხ",
    "ლაზ",
    "მაცალკ",
    "მიმღ",
    "მონადირ",
    "მრავლ",
    "რელიგ",
    "რუს",
    "სვან",
    "ტოპონ",
    "ქართ",
    "შორსდ",
    "ძვ",
}


@dataclass(frozen=True)
class Block:
    start: int
    end: int
    lines: tuple[str, ...]


@dataclass(frozen=True)
class BodyProjection:
    """Compact body text plus enough mapping to recover source evidence."""

    text: str
    raw_text: str
    text_to_raw: tuple[int, ...]
    raw_to_line: tuple[int, ...]


@dataclass(frozen=True)
class SenseSegment:
    """A conservative sense span in compact remainder coordinates."""

    source_start: int
    content_start: int
    end: int
    index: int
    printed_number: str
    intro: str
    flags: tuple[str, ...]


def _compact(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _join(values: list[str]) -> str:
    return " ||| ".join(value for value in values if value)


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def split_blocks(text: str) -> list[Block]:
    """Return only blocks beginning at a column-zero Lemma marker."""
    lines = text.splitlines()
    starts = [index for index, line in enumerate(lines) if line.startswith("Lemma:")]
    blocks: list[Block] = []
    for position, start in enumerate(starts):
        end = starts[position + 1] - 1 if position + 1 < len(starts) else len(lines) - 1
        blocks.append(Block(start + 1, end + 1, tuple(lines[start : end + 1])))
    return blocks


def _body_line_records(block: Block) -> tuple[list[str], list[tuple[int, str]]]:
    numbers: list[str] = []
    body: list[tuple[int, str]] = []
    for line_number, line in enumerate(block.lines[1:], start=block.start + 1):
        match = NUMBER_RE.match(line)
        if match and not body:
            numbers.append(match.group(1).strip())
            continue
        if line.strip() or body:
            body.append((line_number, line))
    while body and not body[-1][1].strip():
        body.pop()
    return numbers, body


def _body_lines(block: Block) -> tuple[list[str], list[str]]:
    numbers, body = _body_line_records(block)
    return numbers, [line for _, line in body]


def _compact_with_provenance(records: list[tuple[int, str]]) -> BodyProjection:
    raw_parts: list[str] = []
    raw_to_line: list[int] = []
    for index, (line_number, line) in enumerate(records):
        if index:
            raw_parts.append("\n")
            raw_to_line.append(records[index - 1][0])
        raw_parts.append(line)
        raw_to_line.extend([line_number] * len(line))
    raw_text = "".join(raw_parts)

    compact_chars: list[str] = []
    text_to_raw: list[int] = []
    pending_space: int | None = None
    for raw_index, char in enumerate(raw_text):
        if char.isspace():
            if compact_chars and pending_space is None:
                pending_space = raw_index
            continue
        if pending_space is not None:
            compact_chars.append(" ")
            text_to_raw.append(pending_space)
            pending_space = None
        compact_chars.append(char)
        text_to_raw.append(raw_index)
    return BodyProjection(
        text="".join(compact_chars),
        raw_text=raw_text,
        text_to_raw=tuple(text_to_raw),
        raw_to_line=tuple(raw_to_line),
    )


def _headword_parts_with_offset(body_text: str) -> tuple[list[str], str, str, int]:
    """Extract leading display forms and the immediately following inflection."""
    inflection = ""
    prefix = ""
    # Inflection follows a single form or a comma-separated form list. Do not
    # let a later parenthetical usage note consume definition prose.
    match = re.match(r"^([^\s,()]+(?:,\s*[^\s,()]+)*)\s+(\([^)]*\))\s*", body_text)
    if match:
        prefix, inflection = match.group(1).strip(), match.group(2)
        remainder = body_text[match.end() :].strip()
    else:
        token = re.match(r"^(\S+)", body_text)
        prefix = token.group(1) if token else ""
        remainder = body_text[token.end() :] if token else body_text
        remainder_start = token.end() if token else 0
    if match:
        remainder_start = match.end()
    while remainder_start < len(body_text) and body_text[remainder_start].isspace():
        remainder_start += 1
    remainder = body_text[remainder_start:].strip()
    forms = [part.strip() for part in prefix.split(",") if part.strip()]
    return forms, inflection, remainder, remainder_start


def _headword_parts(body_text: str) -> tuple[list[str], str, str]:
    forms, inflection, remainder, _ = _headword_parts_with_offset(body_text)
    return forms, inflection, remainder


def _example_boundaries(text: str) -> list[tuple[int, int, str]]:
    """Find conservative source -- translation example spans."""
    boundaries: list[tuple[int, int, str]] = []
    for separator in re.finditer(r"\s+--\s+", text):
        prior_breaks = list(SENTENCE_BREAK_RE.finditer(text, 0, separator.start()))
        if not prior_breaks:
            continue
        start = prior_breaks[-1].end()
        next_break = SENTENCE_BREAK_RE.search(text, separator.end())
        end = next_break.start() + 1 if next_break else len(text)
        example = _compact(text[start:end])
        if example:
            boundaries.append((start, end, example))
    return boundaries


def _source_evidence(
    projection: BodyProjection,
    start: int,
    end: int,
    fallback_start: int,
    fallback_end: int,
) -> tuple[str, str, str]:
    """Return line span and exact raw substring for a compact-text span."""
    bounded_start = max(0, min(start, len(projection.text)))
    bounded_end = max(bounded_start, min(end, len(projection.text)))
    positions = [
        position
        for position in range(bounded_start, bounded_end)
        if not projection.text[position].isspace()
    ]
    if not positions or not projection.text_to_raw:
        return str(fallback_start), str(fallback_end), ""
    raw_start = projection.text_to_raw[positions[0]]
    raw_end = projection.text_to_raw[positions[-1]] + 1
    raw = projection.raw_text[raw_start:raw_end].strip()
    return (
        str(projection.raw_to_line[raw_start]),
        str(projection.raw_to_line[raw_end - 1]),
        raw,
    )


def _sense_segments(remainder: str) -> list[SenseSegment]:
    """Split only an explicit, complete 1..N sense sequence."""
    markers = list(NUMBERED_SENSE_RE.finditer(remainder))
    if not markers:
        return [SenseSegment(0, 0, len(remainder), 1, "", "", ())]

    numbers = [int(marker.group("number")) for marker in markers]
    if numbers != list(range(1, len(numbers) + 1)):
        return [
            SenseSegment(
                0,
                0,
                len(remainder),
                1,
                "",
                "",
                ("ambiguous_numbered_sense_markers",),
            )
        ]

    intro = remainder[: markers[0].start()].strip()
    intro_flags: tuple[str, ...] = ()
    if intro and not intro.endswith(":"):
        intro_flags = ("ambiguous_numbered_sense_intro",)
    segments: list[SenseSegment] = []
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(remainder)
        segments.append(
            SenseSegment(
                source_start=marker.start(),
                content_start=marker.end(),
                end=end,
                index=index + 1,
                printed_number=marker.group("number"),
                intro=intro if index == 0 else "",
                flags=intro_flags if index == 0 else (),
            )
        )
    return segments


def _relation_parts(text: str) -> tuple[list[str], list[str], list[str]]:
    relation_types: list[str] = []
    relation_targets: list[str] = []
    relation_raw: list[str] = []
    for match in TYPED_REFERENCE_RE.finditer(text):
        relation_types.append("see_also" if match.group("label") == "იხ." else "compare")
        relation_targets.extend(
            _compact(target).rstrip(".;")
            for target in re.split(r"\s*(?:,|//)\s*", match.group("targets"))
        )
        relation_raw.append(_compact(match.group(0)))
    for match in SAME_AS_RE.finditer(text):
        relation_types.append("same_as")
        relation_targets.extend(
            _compact(target).rstrip(".;")
            for target in re.split(r"\s*(?:,|//)\s*", match.group("targets"))
        )
        relation_raw.append(_compact(match.group(0)))
    return _unique(relation_types), _unique(relation_targets), _unique(relation_raw)


def _without_relations(text: str) -> str:
    return _compact(SAME_AS_RE.sub("", TYPED_REFERENCE_RE.sub("", text)))


def _first_definition_sentence(text: str) -> str:
    """Return the first top-level sentence without splitting known abbreviations."""
    protected = text
    placeholders: dict[str, str] = {}
    for index, abbreviation in enumerate(PROTECTED_ABBREVIATIONS):
        placeholder = f"__ABBR_{index}__"
        if abbreviation in protected:
            protected = protected.replace(abbreviation, placeholder)
            placeholders[placeholder] = abbreviation
    depth = 0
    end = len(protected)
    for index, char in enumerate(protected):
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        elif depth == 0 and char in ".!?":
            end = index + 1
            break
    sentence = protected[:end]
    for placeholder, abbreviation in placeholders.items():
        sentence = sentence.replace(placeholder, abbreviation)
    return _compact(sentence)


def _strip_domain_label(text: str) -> tuple[str, str]:
    for label in DOMAIN_LABELS:
        if text.startswith(label + " "):
            return text[len(label) :].strip(), label.rstrip(".")
    return text, ""


def _simple_ready_gloss(gloss: str) -> str:
    """Return a ready gloss only for a short source-local lexical phrase."""
    value = gloss[:-1].strip() if gloss.endswith(".") else gloss.strip()
    value, _domain_label = _strip_domain_label(value)
    if not value or value != _compact(value):
        return ""
    if value in NON_LEXICAL_READY_GLOSSES:
        return ""
    if any(marker in value for marker in GRAMMAR_OR_META_MARKERS):
        return ""
    if any(marker in value for marker in ("იხ.", "შდრ.", "იგივეა", "--", " - ", ":", "{", "}", "//")):
        return ""
    tokens = [token for token in re.split(r"[ ,;]+", value) if token]
    if not 1 <= len(tokens) <= 8:
        return ""
    if not GEORGIAN_GLOSS_RE.fullmatch(value):
        return ""
    return value


def _strict_ready_gloss(content: str) -> tuple[str, str, str]:
    """Classify one source sense under the strict, source-local promotion rules."""
    if any(marker in content for marker in UNSAFE_READY_MARKERS):
        return "", "", "unsafe_domain_register_or_metalinguistic_marker"
    if any(marker in content for marker in ("{", "}", "//")):
        return "", "", "editorial_or_variant_notation"
    if NUMBERED_SENSE_RE.search(content):
        return "", "", "numbered_sense_requires_review"

    typed = re.match(
        r"^(?P<intro>(?:სახელი\s+.+?\s+ზმნ(?:ისა|ათა)|"
        r"მიმღ\.\s+.+?\s+ზმნ(?:ისა|ათა)))\s+--\s+"
        r"(?P<gloss>[^.!?]+[.!?]?)",
        content,
    )
    if typed:
        if any(marker in typed.group("intro") for marker in ("იხ.", "შდრ.", "იგივეა")):
            return "", "", "typed_relation_present"
        gloss = _simple_ready_gloss(typed.group("gloss"))
        if gloss:
            return gloss, "typed_derivational_gloss", ""
        return "", "", "unsafe_typed_gloss"

    first_sentence = _first_definition_sentence(content)
    if any(marker in first_sentence for marker in ("იხ.", "შდრ.", "იგივეა")):
        return "", "", "typed_relation_present"
    if any(marker in first_sentence for marker in ("--", " - ", ":")):
        return "", "", "unsafe_definition_separator"
    if any(marker in first_sentence for marker in GRAMMAR_OR_META_MARKERS):
        return "", "", "grammar_or_meta_definition"
    gloss = _simple_ready_gloss(first_sentence)
    if gloss:
        return gloss, "plain_first_definition", ""
    return "", "", "not_strict_simple_lexical_gloss"


def _runtime_form(form: str) -> str:
    """Drop only printed homonym digits; preserve every other source notation."""
    match = HOMONYM_SUFFIX_RE.fullmatch(form)
    return match.group("form") if match else form


def _ready_forms(
    row: dict[str, str],
    forms: list[str],
    segment_flags: list[str],
) -> tuple[list[str], str]:
    if segment_flags:
        return [], ""
    block_flags = set(row["uncertainty_flags"].split(" ||| "))
    if block_flags & READY_BLOCKING_FLAGS:
        return [], ""
    gloss = _simple_ready_gloss(row["georgian_gloss"])
    if not gloss:
        return [], ""
    ready_forms = [
        runtime_form
        for form in forms
        if GEORGIAN_TOKEN_RE.fullmatch(runtime_form := _runtime_form(form))
    ]
    return _unique(ready_forms), gloss


def _empty_sense_row(
    block: Block,
    block_row: dict[str, str],
    candidate_id: str,
) -> dict[str, str]:
    return {
        "source_id": SOURCE_ID,
        "candidate_id": candidate_id,
        "lemma_id": block_row["lemma_id"],
        "number": block_row["number"],
        "sense_index": "1",
        "printed_sense_number": "",
        "source_line_start": str(block.start),
        "source_line_end": str(block.end),
        "block_source_line_start": str(block.start),
        "block_source_line_end": str(block.end),
        "headword_forms": block_row["headword_forms"],
        "parenthesized_inflection": block_row["parenthesized_inflection"],
        "georgian_gloss": "",
        "examples": "",
        "relation_types": "",
        "relation_targets": "",
        "relation_raw": "",
        "confidence": "none",
        "status": "rejected",
        "status_reason": "",
        "pattern_type": "",
        "strict_ready_gloss": "",
        "strict_review_reason": "",
        "uncertainty_flags": block_row["uncertainty_flags"],
        "sense_intro": "",
        "sense_text": "",
        "raw_sense_text": "",
    }


def parse_senses(
    text: str,
    source_sha256: str = "",
) -> tuple[
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
]:
    """Return sense candidates, review rows, rejects, and strict ready rows."""
    candidates: list[dict[str, str]] = []
    review: list[dict[str, str]] = []
    reject: list[dict[str, str]] = []
    ready: list[dict[str, str]] = []
    ready_pairs: set[tuple[str, str]] = set()

    for block in split_blocks(text):
        block_candidate, block_review = parse_block(block)
        block_row = block_candidate or block_review
        if block_row is None:
            continue
        candidate_prefix = (
            f"{SOURCE_ID}:number-{block_row['number'] or 'missing'}"
            f":line-{block.start}"
        )
        if block_review is not None:
            row = _empty_sense_row(block, block_row, f"{candidate_prefix}:sense-01")
            reason = f"block_review:{block_review['review_reason']}"
            row["status_reason"] = reason
            row["reject_reason"] = reason
            row["raw_block"] = block_review["raw_block"]
            reject.append(row)
            continue

        _, records = _body_line_records(block)
        projection = _compact_with_provenance(records)
        forms, _, remainder, remainder_offset = _headword_parts_with_offset(projection.text)
        for segment in _sense_segments(remainder):
            candidate_id = f"{candidate_prefix}:sense-{segment.index:02d}"
            content = remainder[segment.content_start : segment.end].strip()
            sense_text = remainder[segment.source_start : segment.end].strip()
            examples = _example_boundaries(content)
            definition_end = examples[0][0] if examples else len(content)
            definition = content[:definition_end].strip()
            relation_types, relation_targets, relation_raw = _relation_parts(content)
            gloss = _without_relations(definition).strip(" ,;:-")
            strict_gloss, pattern_type, strict_review_reason = _strict_ready_gloss(content)

            local_flags = list(segment.flags)
            if block_row["number"] in INDEPENDENT_QA_REJECT_NUMBERS:
                local_flags.append("independent_qa_demote")
            if "--" in definition and pattern_type != "typed_derivational_gloss":
                local_flags.append("dash_separator_without_example")
            if "{" in content or "}" in content:
                local_flags.append("editorial_brace_notation")
            if relation_types and not strict_gloss:
                local_flags.append("typed_relation_present")
            flags = _unique(
                block_row["uncertainty_flags"].split(" ||| ")
                + local_flags
            )
            flags = [flag for flag in flags if flag]
            line_start, line_end, raw_sense = _source_evidence(
                projection,
                remainder_offset + segment.source_start,
                remainder_offset + segment.end,
                block.start,
                block.end,
            )
            row = {
                "source_id": SOURCE_ID,
                "candidate_id": candidate_id,
                "lemma_id": block_row["lemma_id"],
                "number": block_row["number"],
                "sense_index": str(segment.index),
                "printed_sense_number": segment.printed_number,
                "source_line_start": line_start,
                "source_line_end": line_end,
                "block_source_line_start": str(block.start),
                "block_source_line_end": str(block.end),
                "headword_forms": block_row["headword_forms"],
                "parenthesized_inflection": block_row["parenthesized_inflection"],
                "georgian_gloss": gloss,
                "examples": _join([example for _, _, example in examples]),
                "relation_types": _join(relation_types),
                "relation_targets": _join(relation_targets),
                "relation_raw": _join(relation_raw),
                "confidence": "medium",
                "status": "candidate",
                "status_reason": "parsed_lexical_gloss_not_ready",
                "pattern_type": pattern_type,
                "strict_ready_gloss": strict_gloss,
                "strict_review_reason": strict_review_reason,
                "uncertainty_flags": _join(flags),
                "sense_intro": segment.intro,
                "sense_text": sense_text,
                "raw_sense_text": raw_sense,
            }

            review_reasons = [
                flag
                for flag in local_flags
                if flag
                in {
                    "ambiguous_numbered_sense_markers",
                    "ambiguous_numbered_sense_intro",
                    "dash_separator_without_example",
                    "editorial_brace_notation",
                    "independent_qa_demote",
                }
            ]
            if review_reasons:
                reason = _join(_unique(review_reasons))
                row["confidence"] = "review_required"
                row["status"] = "review"
                row["status_reason"] = reason
                row["review_reason"] = reason
                review.append(row)
                continue
            if not gloss:
                reason = "relation_only" if relation_types else "missing_georgian_gloss"
                row["confidence"] = "none"
                row["status"] = "rejected"
                row["status_reason"] = reason
                row["reject_reason"] = reason
                row["raw_block"] = "\n".join(block.lines)
                reject.append(row)
                continue

            ready_row = dict(row)
            ready_row["georgian_gloss"] = strict_gloss
            ready_forms, ready_gloss = _ready_forms(ready_row, forms, local_flags)
            if ready_forms:
                row["confidence"] = "high"
                row["status_reason"] = pattern_type
                for form_index, form in enumerate(ready_forms, start=1):
                    pair = (form, ready_gloss)
                    if pair in ready_pairs:
                        continue
                    ready_pairs.add(pair)
                    ready.append(
                        {
                            "source_id": f"{candidate_id}:form-{form_index:02d}",
                            "source_family": SOURCE_FAMILY,
                            "evidence_type": "lexical_dictionary_definition",
                            "mingrelian": form,
                            "georgian": ready_gloss,
                            "source_review_status": "ready",
                            "runtime_decision": "ready_runtime_private",
                            "source_path": SOURCE_PATH,
                            "source_sha256": source_sha256,
                            "source_line_start": line_start,
                            "source_line_end": line_end,
                            "lemma_id": block_row["lemma_id"],
                            "number": block_row["number"],
                            "sense_index": str(segment.index),
                            "pattern_type": pattern_type,
                            "review_reason": "strict_source_local_direct_gloss",
                            "original_text": raw_sense,
                        }
                    )
            candidates.append(row)
    return candidates, review, reject, ready


def parse_block(block: Block) -> tuple[dict[str, str] | None, dict[str, str] | None]:
    lemma_match = LEMMA_RE.match(block.lines[0])
    lemma_id = lemma_match.group(1).strip() if lemma_match else ""
    numbers, body_lines = _body_lines(block)
    body_text = _compact("\n".join(body_lines))
    first_line = next((line for line in body_lines if line.strip()), "")
    number = numbers[0] if numbers else ""
    flags: list[str] = []
    reasons: list[str] = []
    if not lemma_id:
        reasons.append("missing_lemma_id")
    if not numbers:
        reasons.append("missing_number")
    elif len(set(numbers)) > 1:
        reasons.append("conflicting_numbers")
    elif len(numbers) > 1:
        flags.append("duplicate_number_metadata")
    if not body_text:
        reasons.append("missing_definition_body")

    forms, inflection, remainder = _headword_parts(body_text) if body_text else ([], "", "")
    if not forms:
        reasons.append("missing_headword_forms")
    if not inflection:
        flags.append("missing_parenthesized_inflection")

    examples = _example_boundaries(remainder)
    definition_end = examples[0][0] if examples else len(remainder)
    definition = _compact(remainder[:definition_end])
    references = [_compact(match.group(0)) for match in REFERENCE_RE.finditer(remainder)]
    if references:
        definition = _compact(REFERENCE_RE.sub("", definition))
    if not definition:
        flags.append("empty_georgian_definition")
    if not examples:
        flags.append("no_examples_detected")
    elif "--" in definition:
        flags.append("definition_contains_dash_separator")
    if "{" in body_text or "}" in body_text:
        flags.append("editorial_brace_notation")
    if references and not definition:
        flags.append("cross_reference_only")

    row = {
        "source_id": SOURCE_ID,
        "lemma_id": lemma_id,
        "number": number,
        "source_line_start": str(block.start),
        "source_line_end": str(block.end),
        "raw_first_definition_line": first_line,
        "headword_forms": _join(forms),
        "parenthesized_inflection": inflection,
        "georgian_definition": definition,
        "examples": _join([example for _, _, example in examples]),
        "cross_references": _join(references),
        "uncertainty_flags": _join(flags),
    }
    if reasons:
        review = dict(row)
        review["review_reason"] = _join(reasons)
        review["raw_block"] = "\n".join(block.lines)
        return None, review
    return row, None


def parse_text(text: str) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    candidates: list[dict[str, str]] = []
    review: list[dict[str, str]] = []
    for block in split_blocks(text):
        candidate, rejected = parse_block(block)
        if candidate is not None:
            candidates.append(candidate)
        if rejected is not None:
            review.append(rejected)
    return candidates, review


def write_tsv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


def build_outputs(
    source: Path,
    candidates_path: Path,
    review_path: Path,
    sense_candidates_path: Path | None = None,
    sense_review_path: Path | None = None,
    sense_reject_path: Path | None = None,
    ready_projection_path: Path | None = None,
) -> dict[str, int]:
    source_bytes = source.read_bytes()
    text = source_bytes.decode("utf-8")
    source_sha256 = hashlib.sha256(source_bytes).hexdigest()
    candidates, review = parse_text(text)
    write_tsv(candidates_path, CANDIDATE_FIELDS, candidates)
    write_tsv(review_path, REVIEW_FIELDS, review)
    counts = {
        "blocks": len(candidates) + len(review),
        "candidates": len(candidates),
        "review": len(review),
    }
    sense_paths = (
        sense_candidates_path,
        sense_review_path,
        sense_reject_path,
        ready_projection_path,
    )
    if not any(sense_paths):
        return counts
    if not all(sense_paths):
        raise ValueError("All sense output paths are required when any is supplied.")

    sense_candidates, sense_review, sense_reject, ready_projection = parse_senses(
        text,
        source_sha256=source_sha256,
    )
    write_tsv(sense_candidates_path, SENSE_FIELDS, sense_candidates)
    write_tsv(sense_review_path, SENSE_REVIEW_FIELDS, sense_review)
    write_tsv(sense_reject_path, SENSE_REJECT_FIELDS, sense_reject)
    write_tsv(ready_projection_path, READY_PROJECTION_FIELDS, ready_projection)
    counts.update(
        {
            "senses": len(sense_candidates) + len(sense_review) + len(sense_reject),
            "sense_candidates": len(sense_candidates),
            "sense_review": len(sense_review),
            "sense_reject": len(sense_reject),
            "ready_projection": len(ready_projection),
        }
    )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--candidates-output", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--review-output", type=Path, default=DEFAULT_REVIEW)
    parser.add_argument(
        "--sense-candidates-output",
        type=Path,
        default=DEFAULT_SENSE_CANDIDATES,
    )
    parser.add_argument("--sense-review-output", type=Path, default=DEFAULT_SENSE_REVIEW)
    parser.add_argument("--sense-reject-output", type=Path, default=DEFAULT_SENSE_REJECT)
    parser.add_argument(
        "--ready-projection-output",
        type=Path,
        default=DEFAULT_READY_PROJECTION,
    )
    args = parser.parse_args()
    print(
        json.dumps(
            build_outputs(
                args.source,
                args.candidates_output,
                args.review_output,
                args.sense_candidates_output,
                args.sense_review_output,
                args.sense_reject_output,
                args.ready_projection_output,
            ),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
