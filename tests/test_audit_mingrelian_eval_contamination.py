import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.audit_mingrelian_eval_contamination import audit_dataset, load_runtime_indexes


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit_mingrelian_eval_contamination.py"


class MingrelianEvalContaminationAuditTests(unittest.TestCase):
    def _write_runtime(self, root: Path) -> None:
        root.joinpath("sentence_pairs.tsv").write_text(
            "გომორძგუა\tHello there\n",
            encoding="utf-8",
        )
        root.joinpath("parallel_pairs.tsv").write_text(
            "low_resource\tgeorgian\tsource_id\n"
            "სი მუ რჯოხო?\tრა გქვია?\tlesson:one\n",
            encoding="utf-8",
        )
        root.joinpath("master-lexicon-mkhedruli.csv").write_text(
            "headword,headword_raw,translation\nღვანწქი,ɣvanc'ki,cheek\n",
            encoding="utf-8",
        )
        root.joinpath("gal.tsv").write_text("Russian\tMingrelian\nЯ\tმა\n", encoding="utf-8")
        root.joinpath("gal_trilingual.tsv").write_text(
            "russian\tenglish\tmingrelian\nдом\thouse\tსახლი\n",
            encoding="utf-8",
        )
        root.joinpath("kk.tsv").write_text(
            "word\tipa\trussian_def\tgeorgian_def\nაბა!\taba\tну-ка!\tაბა!\n",
            encoding="utf-8",
        )
        root.joinpath("translation_overrides.tsv").write_text(
            "source_language\ttarget_language\tsource_text\ttarget_text\n"
            "english\tmingrelian\twhat is this?\tმუ რე თე?\n",
            encoding="utf-8",
        )

    def test_scans_all_runtime_pair_surfaces_with_normalized_tsv_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._write_runtime(root)
            held_out = root / "held-out.tsv"
            held_out.write_text(
                "source_id\tmingrelian\tenglish\tgeorgian\trussian\n"
                "one\tგომორძგუა\t hello   THERE \t\t\n"
                "two\tსი მუ რჯოხო?\t\tრა გქვია?\t\n"
                "three\tღვანწქი\tCHEEK\t\t\n"
                "four\tმა\t\t\tя\n"
                "five\tაბა!\t\tაბა!\t\n"
                "six\tმუ რე თე?\tWhat is this?\t\t\n"
                "seven\tსახლი\tHOUSE\t\t\n",
                encoding="utf-8",
            )

            pairs, sides = load_runtime_indexes(root)
            result = audit_dataset(held_out, pairs, sides)

            self.assertEqual(result["exact_normalized_row_overlap_count"], 7)
            self.assertTrue(result["contaminated"])
            self.assertEqual(
                {source for match in result["exact_normalized_row_matches"] for source in match["runtime_sources"]},
                {
                    "sentence_pairs",
                    "parallel_pairs:lesson:one",
                    "master-lexicon-mkhedruli:headword",
                    "gal",
                    "gal_trilingual:english",
                    "kk:georgian_def",
                    "translation_overrides:" + str(root / "translation_overrides.tsv"),
                },
            )

    def test_accepts_original_field_aliases_and_explicit_fallback_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            root.joinpath("sentence_pairs.tsv").write_text("", encoding="utf-8")
            fallback = root / "public-overrides.tsv"
            fallback.write_text(
                "source_language\ttarget_language\tsource_text\ttarget_text\n"
                "english\tmingrelian\thello\tგომორძგუა\n",
                encoding="utf-8",
            )
            held_out = root / "held-out.tsv"
            held_out.write_text(
                "source_id\toriginal_mingrelian\toriginal_english\n"
                "one\tგომორძგუა\thello\n",
                encoding="utf-8",
            )

            pairs, sides = load_runtime_indexes(root, [fallback])
            result = audit_dataset(held_out, pairs, sides)

            self.assertEqual(result["audited_language_pairs"], ["mingrelian-english"])
            self.assertEqual(result["exact_normalized_row_overlap_count"], 1)
            self.assertIn(str(fallback), result["exact_normalized_row_matches"][0]["runtime_sources"][0])

    def test_reports_single_side_overlap_without_marking_pair_contamination(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._write_runtime(root)
            held_out = root / "held-out.csv"
            held_out.write_text(
                "source_id,mingrelian,english\n"
                "unseen,გომორძგუა,different translation\n",
                encoding="utf-8",
            )

            pairs, sides = load_runtime_indexes(root)
            result = audit_dataset(held_out, pairs, sides)

            self.assertEqual(result["exact_normalized_row_overlap_count"], 0)
            self.assertEqual(result["exact_normalized_side_overlap_count"], 1)
            self.assertFalse(result["contaminated"])

    def test_cli_emits_json_and_requires_allow_overlap_for_success(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._write_runtime(root)
            held_out = root / "held-out.csv"
            output = root / "report.json"
            held_out.write_text(
                "mingrelian,english\nგომორძგუა,hello there\n",
                encoding="utf-8",
            )
            command = [
                sys.executable,
                str(SCRIPT),
                "--runtime-root",
                str(root),
                "--held-out",
                str(held_out),
                "--output",
                str(output),
            ]

            failed = subprocess.run(command, text=True, capture_output=True, check=False)
            allowed = subprocess.run(command + ["--allow-overlap"], text=True, capture_output=True, check=False)

            self.assertEqual(failed.returncode, 1)
            self.assertEqual(allowed.returncode, 0)
            self.assertTrue(json.loads(failed.stdout)["contaminated"])
            self.assertTrue(json.loads(output.read_text(encoding="utf-8"))["contaminated"])


if __name__ == "__main__":
    unittest.main()
