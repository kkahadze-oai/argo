import csv
import tempfile
import unittest
from pathlib import Path

from scripts.parse_mingrelian_kajaia_dictionary import (
    CANDIDATE_FIELDS,
    READY_PROJECTION_FIELDS,
    REVIEW_FIELDS,
    SENSE_FIELDS,
    SENSE_REJECT_FIELDS,
    SENSE_REVIEW_FIELDS,
    build_outputs,
    parse_senses,
    parse_text,
    split_blocks,
)


class KajaiaDictionaryParserTests(unittest.TestCase):
    def test_extracts_block_fields_examples_and_references(self) -> None:
        text = (
            "ignored preface\n"
            "Lemma: aban-i\n"
            "Number: 13\n"
            "აბან-ი (აბანს) ადგილი. ათე აბანს -- ამ ადგილას. იხ. აკანი, არდგილი.\n"
            "Lemma: abga\n"
            "Number: 18\n"
            "აბგა, აბუგა, აბჷგა (აბგას, აბუ/ჷგას) აბგა, პატარა ჩანთა. "
            "მარგალი ცხენს გეხედუ -- მეგრელი ცხენზე იჯდა. შდრ. ჩანთა.\n"
        )

        candidates, review = parse_text(text)

        self.assertEqual(len(candidates), 2)
        self.assertFalse(review)
        self.assertEqual(candidates[0]["source_line_start"], "2")
        self.assertEqual(candidates[0]["source_line_end"], "4")
        self.assertEqual(candidates[0]["lemma_id"], "aban-i")
        self.assertEqual(candidates[0]["number"], "13")
        self.assertEqual(candidates[0]["headword_forms"], "აბან-ი")
        self.assertEqual(candidates[0]["parenthesized_inflection"], "(აბანს)")
        self.assertEqual(candidates[0]["georgian_definition"], "ადგილი.")
        self.assertEqual(candidates[0]["examples"], "ათე აბანს -- ამ ადგილას.")
        self.assertEqual(candidates[0]["cross_references"], "იხ. აკანი, არდგილი.")
        self.assertEqual(candidates[1]["headword_forms"], "აბგა ||| აბუგა ||| აბჷგა")

    def test_keeps_duplicate_number_as_uncertainty_but_rejects_conflict(self) -> None:
        text = (
            "Lemma: same\nNumber: 9\nNumber: 9\nაატ! შორსდ. იხ. ჰაატ!\n"
            "Lemma: bad\nNumber: 10\nNumber: 11\nაბა (აბას) განმარტება.\n"
        )

        candidates, review = parse_text(text)

        self.assertEqual(len(candidates), 1)
        self.assertIn("duplicate_number_metadata", candidates[0]["uncertainty_flags"])
        self.assertIn("missing_parenthesized_inflection", candidates[0]["uncertainty_flags"])
        self.assertEqual(len(review), 1)
        self.assertEqual(review[0]["review_reason"], "conflicting_numbers")
        self.assertIn("Lemma: bad", review[0]["raw_block"])

    def test_does_not_treat_later_usage_note_as_inflection(self) -> None:
        text = (
            "Lemma: a3\nNumber: 3\n"
            "ა3 მარტივი ზმნისწინი (იშვიათად იხმარება): ა-ხვადუუ შეხვდება.\n"
        )

        candidates, review = parse_text(text)

        self.assertFalse(review)
        self.assertEqual(candidates[0]["headword_forms"], "ა3")
        self.assertEqual(candidates[0]["parenthesized_inflection"], "")
        self.assertIn("missing_parenthesized_inflection", candidates[0]["uncertainty_flags"])
        self.assertTrue(candidates[0]["georgian_definition"].startswith("მარტივი ზმნისწინი"))

    def test_rejects_missing_metadata_and_preserves_raw_block(self) -> None:
        candidates, review = parse_text("Lemma: orphan\nსიტყვა (სიტყვის) განმარტება.\n")

        self.assertFalse(candidates)
        self.assertEqual(review[0]["source_line_start"], "1")
        self.assertEqual(review[0]["source_line_end"], "2")
        self.assertEqual(review[0]["review_reason"], "missing_number")
        self.assertEqual(review[0]["raw_first_definition_line"], "სიტყვა (სიტყვის) განმარტება.")

    def test_splits_only_complete_numbered_senses_and_types_relations(self) -> None:
        text = (
            "Lemma: aba\n"
            "Number: 10\n"
            "აბა (აბას) 1. მოწოდება. 2. კითხვა. იხ. დაბა. შდრ. კითხვა.\n"
        )

        candidates, review, reject, ready = parse_senses(text)

        self.assertEqual(len(candidates), 2)
        self.assertFalse(review)
        self.assertFalse(reject)
        self.assertEqual(candidates[0]["printed_sense_number"], "1")
        self.assertEqual(candidates[0]["georgian_gloss"], "მოწოდება.")
        self.assertEqual(candidates[0]["source_line_start"], "3")
        self.assertIn("1. მოწოდება.", candidates[0]["raw_sense_text"])
        self.assertEqual(candidates[1]["relation_types"], "see_also ||| compare")
        self.assertEqual(candidates[1]["relation_targets"], "დაბა ||| კითხვა")
        self.assertEqual(candidates[1]["relation_raw"], "იხ. დაბა. ||| შდრ. კითხვა.")
        self.assertEqual(
            [(row["mingrelian"], row["georgian"]) for row in ready],
            [("აბა", "მოწოდება"), ("აბა", "კითხვა")],
        )
        self.assertEqual(ready[0]["source_family"], "kajaia_dictionary_context_source")
        self.assertEqual(ready[0]["runtime_decision"], "ready_runtime_private")

    def test_routes_ambiguous_numbering_and_relation_only_senses(self) -> None:
        text = (
            "Lemma: gap\nNumber: 1\nგაპი (გაპის) 1. ერთი. 3. სამი.\n"
            "Lemma: alias\nNumber: 2\nალიასი (ალიასის) იხ. სხვა.\n"
        )

        candidates, review, reject, ready = parse_senses(text)

        self.assertFalse(candidates)
        self.assertEqual(len(review), 1)
        self.assertEqual(review[0]["review_reason"], "ambiguous_numbered_sense_markers")
        self.assertEqual(review[0]["status"], "review")
        self.assertEqual(len(reject), 1)
        self.assertEqual(reject[0]["reject_reason"], "relation_only")
        self.assertEqual(reject[0]["relation_types"], "see_also")
        self.assertFalse(ready)

    def test_ready_projection_requires_simple_direct_lexical_gloss(self) -> None:
        text = (
            "Lemma: simple\nNumber: 1\nსიტყვა (სიტყვის) ადგილი.\n"
            "Lemma: variants\nNumber: 2\nფორმა, ფორმაჲ (ფორმის) პატარა ჩანთა.\n"
            "Lemma: punctuation\nNumber: 3\nჩანთა (ჩანთის) აბგა, პატარა ჩანთა.\n"
            "Lemma: relation\nNumber: 4\nსხვა (სხვის) ადგილი. იხ. აქ.\n"
            "Lemma: label\nNumber: 5\nვაზი (ვაზის) ბოტან. ვაზის ჯიში, -- თეთრი.\n"
        )

        candidates, review, reject, ready = parse_senses(text)

        self.assertEqual(len(candidates), 5)
        self.assertFalse(review)
        self.assertFalse(reject)
        self.assertEqual(
            [(row["mingrelian"], row["georgian"]) for row in ready],
            [
                ("სიტყვა", "ადგილი"),
                ("ფორმა", "პატარა ჩანთა"),
                ("ფორმაჲ", "პატარა ჩანთა"),
                ("ჩანთა", "აბგა, პატარა ჩანთა"),
                ("სხვა", "ადგილი"),
            ],
        )
        self.assertEqual(candidates[2]["status_reason"], "plain_first_definition")
        self.assertEqual(candidates[3]["relation_types"], "see_also")
        self.assertEqual(candidates[4]["georgian_gloss"], "ბოტან.")
        self.assertEqual(candidates[4]["status_reason"], "parsed_lexical_gloss_not_ready")

    def test_strict_projection_preserves_homonym_senses_without_printed_digits(self) -> None:
        text = (
            "Lemma: dei1\nNumber: 5730\nდეი1 (დეის) დევი.\n"
            "Lemma: dei2\nNumber: 5731\nდეი2 (დეის) დეიდა.\n"
            "Lemma: dei3\nNumber: 5732\nდეი3 (დეის) დიდი.\n"
        )

        _candidates, review, reject, ready = parse_senses(text)

        self.assertFalse(review)
        self.assertFalse(reject)
        self.assertEqual(
            [(row["mingrelian"], row["georgian"]) for row in ready],
            [("დეი", "დევი"), ("დეი", "დეიდა"), ("დეი", "დიდი")],
        )

    def test_direct_gloss_before_later_relation_stays_ready(self) -> None:
        text = (
            "Lemma: para\nNumber: 21115\n"
            "ფარა (ფარას) ფული. შდრ. ლაზ. ფარა ფული.\n"
        )

        candidates, review, reject, ready = parse_senses(text)

        self.assertFalse(review)
        self.assertFalse(reject)
        self.assertEqual(candidates[0]["relation_types"], "compare")
        self.assertEqual(
            [(row["mingrelian"], row["georgian"]) for row in ready],
            [("ფარა", "ფული")],
        )

    def test_writes_all_headers_and_counts_deterministically(self) -> None:
        source = "Lemma: x\nNumber: 1\nსიტყვა (სიტყვის) განმარტება.\n"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_path = root / "source.txt"
            candidates_path = root / "candidates.tsv"
            review_path = root / "review.tsv"
            sense_candidates_path = root / "sense_candidates.tsv"
            sense_review_path = root / "sense_review.tsv"
            sense_reject_path = root / "sense_reject.tsv"
            ready_projection_path = root / "ready_projection.tsv"
            source_path.write_text(source, encoding="utf-8")

            counts = build_outputs(
                source_path,
                candidates_path,
                review_path,
                sense_candidates_path,
                sense_review_path,
                sense_reject_path,
                ready_projection_path,
            )

            self.assertEqual(
                counts,
                {
                    "blocks": 1,
                    "candidates": 1,
                    "review": 0,
                    "senses": 1,
                    "sense_candidates": 1,
                    "sense_review": 0,
                    "sense_reject": 0,
                    "ready_projection": 1,
                },
            )
            with candidates_path.open(encoding="utf-8", newline="") as handle:
                self.assertEqual(tuple(next(csv.DictReader(handle, delimiter="\t"))), CANDIDATE_FIELDS)
            with review_path.open(encoding="utf-8", newline="") as handle:
                self.assertEqual(tuple(csv.DictReader(handle, delimiter="\t").fieldnames), REVIEW_FIELDS)
            with sense_candidates_path.open(encoding="utf-8", newline="") as handle:
                self.assertEqual(tuple(next(csv.DictReader(handle, delimiter="\t"))), SENSE_FIELDS)
            with sense_review_path.open(encoding="utf-8", newline="") as handle:
                self.assertEqual(
                    tuple(csv.DictReader(handle, delimiter="\t").fieldnames),
                    SENSE_REVIEW_FIELDS,
                )
            with sense_reject_path.open(encoding="utf-8", newline="") as handle:
                self.assertEqual(
                    tuple(csv.DictReader(handle, delimiter="\t").fieldnames),
                    SENSE_REJECT_FIELDS,
                )
            with ready_projection_path.open(encoding="utf-8", newline="") as handle:
                self.assertEqual(
                    tuple(next(csv.DictReader(handle, delimiter="\t"))),
                    READY_PROJECTION_FIELDS,
                )

    def test_split_blocks_ignores_non_column_zero_markers(self) -> None:
        blocks = split_blocks(" Lemma: fake\nLemma: real\nNumber: 1\nbody\n")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].start, 2)


if __name__ == "__main__":
    unittest.main()
