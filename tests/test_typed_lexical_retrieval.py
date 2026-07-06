import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import dictionary_store
from src.translator import data, pipeline
from src.translator.lookup import collect_exact_match_candidates


class TypedLexicalRetrievalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_root = Path(self.temp_dir.name)
        self.data_root.joinpath("kk.tsv").write_text(
            "word\tipa\trussian_def\tgeorgian_def\n"
            "მუჸე см. მუჸი\tmu\t\t\n"
            "მუჸი(ა)\tmua\tежевика\tმაყვალი\n"
            "ჸვა(ლ)ი\tvali\tсыр\tყველი\n"
            "დაჩხი/ჷრი\tdach\tогонь\tცეცხლი\n"
            "დიხა\tdixa\t1. земля 2. место\tმიწა 2. ადგილი\n"
            "ხიდე/ი ср. ხინჯი\txide\tмост\tხიდი\n"
            "მუ(ნ)ჩქვი\tmunchkvi\tбарсук\tმაჩვი 234 მ\n"
            "ბერზენი см. ბერძენი//ბერძემი\tberzeni\tгрек\tბერძენი\n"
            "ბერძემი\tberdzemi\tгрек, гречанка\tბერძენი\n"
            "ვეფხი\tvepxi\tбарс, тигр\tვეფხვი\n",
            encoding="utf-8",
        )
        self.data_root.joinpath("master-lexicon-mkhedruli.csv").write_text(
            "headword,headword_raw,translation\n"
            "მუჸია,muia,blackberry\n"
            "ვეფხი,vepxi,panther\n",
            encoding="utf-8",
        )
        self.data_root.joinpath(
            "enwiktionary_kaikki_mingrelian_forms_not_loaded.tsv"
        ).write_text(
            "source_id\tsource_family\tevidence_type\tlemma\tform\tpos\ttags\t"
            "provenance_url\tlicense\traw_sha256\treview_status\n"
            "kaikki:1\tkaikki\texplicit_form_relation\tვეფხი\tვემხი\tnoun\t"
            "alternative\thttps://example.test\tCC BY-SA 4.0\tsha\t"
            "ready_explicit_only_not_runtime\n",
            encoding="utf-8",
        )
        for filename, contents in (
            ("sentence_pairs.tsv", "mingrelian\tenglish\n"),
            ("gal.tsv", "russian\tmingrelian\n"),
            (
                "translation_overrides.tsv",
                "source_language\ttarget_language\tsource_text\ttarget_text\n",
            ),
            (
                "parallel_pairs.tsv",
                "low_resource\tgeorgian\tsource_id\tsource_family\t"
                "evidence_type\tdomain_type\n",
            ),
        ):
            self.data_root.joinpath(filename).write_text(contents, encoding="utf-8")

        self.env_patch = patch.dict(
            os.environ,
            {
                "ARGO_DATA_DIR": str(self.data_root),
                "ARGO_TYPED_LEXICAL_RETRIEVAL": "1",
            },
            clear=False,
        )
        self.env_patch.start()
        self._clear_caches()
        self.addCleanup(self._clear_caches)
        self.addCleanup(self.env_patch.stop)
        self.addCleanup(self.temp_dir.cleanup)

    @staticmethod
    def _clear_caches() -> None:
        dictionary_store._get_dictionary_store_cached.cache_clear()
        data._load_master_lexicon_rows_cached.cache_clear()

    def test_parses_explicit_notation_without_fuzzy_matching(self) -> None:
        self.assertEqual(
            dictionary_store.analyze_kk_headword("მუჸე см. მუჸი").preferred_forms,
            ("მუჸი", "მუჸე"),
        )
        self.assertEqual(
            dictionary_store.analyze_kk_headword("ჸვა(ლ)ი").preferred_forms,
            ("ჸვალი", "ჸვაი"),
        )
        self.assertEqual(
            dictionary_store.analyze_kk_headword("დაჩხი/ჷრი").preferred_forms,
            ("დაჩხირი", "დაჩხჷრი"),
        )

    def test_see_reference_resolves_to_glossed_entry(self) -> None:
        georgian = collect_exact_match_candidates(
            "მუჸე",
            "mingrelian",
            "georgian",
        )
        self.assertEqual(
            {candidate["target_text"] for candidate in georgian},
            {"მაყვალი"},
        )
        self.assertNotIn("см.", str(georgian))

        english = collect_exact_match_candidates(
            "მუჸე",
            "mingrelian",
            "english",
        )
        self.assertEqual(
            {candidate["target_text"] for candidate in english},
            {"blackberry"},
        )
        self.assertTrue(english[0]["requires_arbitration"])

    def test_sidecar_alternative_is_source_lookup_alias(self) -> None:
        candidates = collect_exact_match_candidates(
            "ვემხი",
            "mingrelian",
            "english",
        )

        self.assertEqual(
            {candidate["target_text"] for candidate in candidates},
            {"panther"},
        )
        self.assertEqual(candidates[0]["alias_relation"], "explicit_alternative")
        self.assertTrue(candidates[0]["requires_arbitration"])

        reverse = collect_exact_match_candidates(
            "panther",
            "english",
            "mingrelian",
        )
        self.assertEqual(
            {candidate["target_text"] for candidate in reverse},
            {"ვეფხი"},
        )
        self.assertNotIn("ვემხი", {candidate["target_text"] for candidate in reverse})

    def test_dirty_target_notation_becomes_clean_arbitrated_candidates(self) -> None:
        cheese = collect_exact_match_candidates(
            "ყველი",
            "georgian",
            "mingrelian",
        )
        self.assertEqual(
            [candidate["target_text"] for candidate in cheese],
            ["ჸვალი", "ჸვაი"],
        )
        self.assertTrue(all(candidate["requires_arbitration"] for candidate in cheese))

        fire = collect_exact_match_candidates(
            "ცეცხლი",
            "georgian",
            "mingrelian",
        )
        self.assertEqual(
            [candidate["target_text"] for candidate in fire],
            ["დაჩხირი", "დაჩხჷრი"],
        )

        earth = collect_exact_match_candidates(
            "დიხა",
            "mingrelian",
            "georgian",
        )
        self.assertEqual(
            [candidate["target_text"] for candidate in earth],
            ["მიწა", "ადგილი"],
        )
        self.assertTrue(all(candidate["requires_arbitration"] for candidate in earth))

    def test_strips_georgian_page_locator_but_preserves_russian_numbers(self) -> None:
        self.assertEqual(
            dictionary_store.split_kk_gloss_senses("მაჩვი 234 მ", "ka"),
            (("მაჩვი", False),),
        )
        self.assertEqual(
            dictionary_store.split_kk_gloss_senses("10", "ru"),
            (("10", False),),
        )
        candidates = collect_exact_match_candidates(
            "მუნჩქვი",
            "mingrelian",
            "georgian",
        )
        self.assertEqual([candidate["target_text"] for candidate in candidates], ["მაჩვი"])

    def test_clean_direct_candidate_precedes_alias_and_source_copy(self) -> None:
        candidates = collect_exact_match_candidates(
            "ბერძენი",
            "georgian",
            "mingrelian",
        )

        self.assertEqual(
            [candidate["target_text"] for candidate in candidates],
            ["ბერძემი", "ბერზენი", "ბერძენი"],
        )
        self.assertFalse(candidates[0]["requires_arbitration"])

    def test_disabled_flag_preserves_legacy_candidate_surface(self) -> None:
        with patch.dict(os.environ, {"ARGO_TYPED_LEXICAL_RETRIEVAL": "0"}):
            self._clear_caches()
            candidates = collect_exact_match_candidates(
                "ყველი",
                "georgian",
                "mingrelian",
            )

        self.assertEqual(
            [candidate["target_text"] for candidate in candidates],
            ["ჸვა(ლ)ი"],
        )
        self.assertFalse(candidates[0]["requires_arbitration"])

    def test_dirty_single_candidate_uses_llm_instead_of_instant_return(self) -> None:
        class RecordingClient:
            provider = "test"
            model = "test"

            def __init__(self) -> None:
                self.prompt = ""

            def complete(self, prompt: str) -> str:
                self.prompt = prompt
                return "<<<TRANSLATION>>>\nclean output\n<<<END_TRANSLATION>>>"

        class Store:
            def exact_parallel_low_resource(self, _text, **_kwargs):
                return ()

        client = RecordingClient()
        with (
            patch.object(
                pipeline,
                "collect_exact_match_candidates",
                return_value=[
                    {
                        "source_name": "kk.tsv",
                        "target_text": "clean candidate",
                        "requires_arbitration": True,
                    }
                ],
            ),
            patch.object(pipeline, "get_dictionary_store", return_value=Store()),
            patch.object(
                pipeline,
                "check_exact_match_with_google_translate",
                return_value=None,
            ),
            patch.object(
                pipeline,
                "_format_exact_candidate_block",
                return_value="clean candidate",
            ),
            patch.object(
                pipeline,
                "PROMPT_BUILDERS",
                {
                    ("mingrelian", "english"): lambda sentence, **kwargs: (
                        f"{sentence}: {kwargs['exact_candidates_block']}"
                    )
                },
            ),
        ):
            result = pipeline.translate(
                "dirty",
                "mingrelian",
                "english",
                client,
            )

        self.assertEqual(result["translation"], "clean output")
        self.assertIn("clean candidate", client.prompt)
        self.assertTrue(result["prompt_metrics"]["dirty_candidate_arbitration"])


if __name__ == "__main__":
    unittest.main()
