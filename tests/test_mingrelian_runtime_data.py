import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.build_mingrelian_runtime_data import build_runtime_data


class MingrelianRuntimeDataTests(unittest.TestCase):
    def _write_baseline(self, root: Path) -> Path:
        baseline = root / "baseline"
        baseline.mkdir()
        baseline.joinpath("master-lexicon-mkhedruli.csv").write_text(
            "headword,headword_raw,translation\n"
            "სქუა,skua,child\n",
            encoding="utf-8",
        )
        baseline.joinpath("gal.tsv").write_text(
            "Russian\tMingrelian\n"
            "дом\tსუდე\n",
            encoding="utf-8",
        )
        baseline.joinpath("gal_trilingual.tsv").write_text(
            "russian\tenglish\tmingrelian\n"
            "Я здесь\tI am here\tთაქჷ ვორექჷ\n",
            encoding="utf-8",
        )
        baseline.joinpath("parallel_pairs.tsv").write_text(
            "low_resource\tgeorgian\tsource_id\tsource_family\tevidence_type\tdomain_type\n"
            "მუჭო რე?\tროგორ არის?\tbaseline:1\tbaseline\tordinary_example\t\n",
            encoding="utf-8",
        )
        baseline.joinpath("kk.tsv").write_bytes(b"word\tipa\trussian_def\tgeorgian_def\nbase\t\t\tgloss\n")
        baseline.joinpath("sentence_pairs.tsv").write_bytes(b"baseline sentence\tEnglish sentence\n")
        baseline.joinpath("context_source.txt").write_bytes(b"BASELINE CONTEXT\n")
        baseline.joinpath("harris.txt").write_bytes(b"FULL GRAMMAR\n")
        baseline.joinpath("harris_compact.txt").write_bytes(b"COMPACT GRAMMAR\n")
        baseline.joinpath("harris_mkhedruli.txt").write_bytes(b"DUAL SCRIPT GRAMMAR\n")
        return baseline

    def _write_ready(self, root: Path) -> Path:
        ready = root / "ready"
        ready.mkdir()
        ready.joinpath("supplemental_mingrelian_english_lexicon_ready.tsv").write_text(
            "source_id\tmingrelian\tmingrelian_raw\tenglish\n"
            "new:1\tჯიმა\tjima\tbrother\n"
            "new:2\tჯიმა\tjima\tbrother\n",
            encoding="utf-8",
        )
        ready.joinpath("enwiktionary_kaikki_mingrelian_english_lexical_ready.tsv").write_text(
            "source_id\tmingrelian\tmingrelian_raw\tenglish\n"
            "kaikki:1\tბიძა\tბიძა\tuncle\n",
            encoding="utf-8",
        )
        ready.joinpath("enwiktionary_kaikki_mingrelian_english_sentence_pairs_runtime_ready.tsv").write_text(
            "source_id\tmingrelian\tenglish\n"
            "kaikki:2\tbaseline sentence\tEnglish sentence\n"
            "kaikki:3\tჯიმა ქომორთუ\tThe brother came.\n",
            encoding="utf-8",
        )
        ready.joinpath("mlc_mingrelian_english_cardinal_numerals_runtime_ready.tsv").write_text(
            "mingrelian\tenglish\tsource_id\tsource_family\tevidence_type\tlicense\tpos\t"
            "source_review_status\truntime_decision\treview_reason\tsource_html_path\t"
            "source_html_sha256\tnumber_value\toriginal_text\tipa\n"
            "ეჟდო\ttwenty\tmlc-card:1\tmegrelian_language_corpus_xmf_iliauni\t"
            "cardinal_numeral_dictionary_row\tCC BY-NC-SA 4.0\tcard\tready\tready_runtime\t"
            "strict_explicit_cardinal_number_row\tvocabulary.html\t"
            "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc\t20\t"
            "ეჟდო /ɛʒdɔ/ card twenty\t/ɛʒdɔ/\n",
            encoding="utf-8",
        )
        ready.joinpath("mlc_mingrelian_english_cardinal_numerals_ready.tsv").write_text(
            ready.joinpath("mlc_mingrelian_english_cardinal_numerals_runtime_ready.tsv").read_text(
                encoding="utf-8"
            ),
            encoding="utf-8",
        )
        ready.joinpath("diacl_mingrelian_english_lexical_runtime_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\tmingrelian\tenglish\tlicense\t"
            "source_review_status\truntime_decision\truntime_review_reason\trepository_commit\t"
            "cldf_forms_sha256\traw_xml_exact_match\tsource_bibkeys\n"
            "diacl:1\tlexibank_diacl_mingrelian_native_speaker_wordlist_2017\t"
            "native_speaker_lexical_entry\tგურაფა\twisdom\tCC BY 4.0\tready\tready_runtime\t"
            "strict_additive_native_speaker_lexical_pair\t"
            "393db4ab0a4b84891b96bbf619c7a94663e44d5e\t"
            "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd\tyes\t1261;3012\n"
            "diacl:2\tlexibank_diacl_mingrelian_native_speaker_wordlist_2017\t"
            "native_speaker_lexical_entry\tსქვამი\tbeauty\tCC BY 4.0\tready\tready_runtime\t"
            "strict_additive_native_speaker_lexical_pair\t"
            "393db4ab0a4b84891b96bbf619c7a94663e44d5e\t"
            "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd\tyes\t1261;3012\n",
            encoding="utf-8",
        )
        ready.joinpath("diacl_mingrelian_english_lexical_ready.tsv").write_text(
            ready.joinpath("diacl_mingrelian_english_lexical_runtime_ready.tsv").read_text(
                encoding="utf-8"
            ),
            encoding="utf-8",
        )
        ready.joinpath("datsemshift_mingrelian_english_lexical_runtime_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\tdomain_type\tmingrelian\tenglish\tlicense\t"
            "source_review_status\truntime_decision\truntime_review_reason\trepository_commit\t"
            "raw_lexemes_sha256\tcldf_exact_match\tsource_url\n"
            "datsemshift:1\tlexibank_datsemshift_mingrelian_semantic_relations_2024\t"
            "source_local_semantic_lexical_entry\tsemantic_lexicon\tჟა\tsun\tCC BY 4.0\t"
            "ready\tready_runtime\tstrict_additive_source_local_semantic_lexical_pair\t"
            "783be8651466abebeff53b8a7308d807f0e0e9d9\t"
            "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee\tyes\t"
            "https://github.com/lexibank/datsemshift/blob/test/raw/lexemes.tsv#L1\n"
            "datsemshift:2\tlexibank_datsemshift_mingrelian_semantic_relations_2024\t"
            "source_local_semantic_lexical_entry\tsemantic_lexicon\tქირსე\tChristmas\tCC BY 4.0\t"
            "ready\tready_runtime\tstrict_additive_source_local_semantic_lexical_pair\t"
            "783be8651466abebeff53b8a7308d807f0e0e9d9\t"
            "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee\t"
            "not_materialized_in_cldf\thttps://github.com/lexibank/datsemshift/blob/test/raw/lexemes.tsv#L2\n",
            encoding="utf-8",
        )
        ready.joinpath("datsemshift_mingrelian_english_lexical_ready.tsv").write_text(
            ready.joinpath("datsemshift_mingrelian_english_lexical_runtime_ready.tsv").read_text(
                encoding="utf-8"
            ),
            encoding="utf-8",
        )
        ready.joinpath("datsemshift_mingrelian_semantic_relations_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\traw_record_id\tsource_review_status\t"
            "runtime_policy\trepository_commit\tlicense\n"
            "datsemshift-relation:1\tlexibank_datsemshift_mingrelian_semantic_relations_2024\t"
            "mingrelian_semantic_derivation_or_polysemy_relation\t1\tready_source_local_relation\t"
            "typed_relation_sidecar_not_loaded\t783be8651466abebeff53b8a7308d807f0e0e9d9\tCC BY 4.0\n",
            encoding="utf-8",
        )
        ready.joinpath("enwiktionary_kaikki_mingrelian_forms_ready.tsv").write_text(
            "source_id\tlemma\tform\ttags\n"
            "kaikki:4\tჯიმა\tჯიმალეფი\tplural\n",
            encoding="utf-8",
        )
        ready.joinpath("enwiktionary_kaikki_mingrelian_lexical_relations_ready.tsv").write_text(
            "source_id\trelation_type\tsource_form\ttarget_form\n"
            "kaikki:5\talternative\tჯიმა\tჯჷმა\n",
            encoding="utf-8",
        )
        ready.joinpath("supplemental_russian_mingrelian_lexicon_ready.tsv").write_text(
            "source_id\trussian\tmingrelian\n"
            "new:3\tдом\tსუდე\n"
            "new:4\tвода\tწყარი\n",
            encoding="utf-8",
        )
        ready.joinpath("ruwiktionary_mingrelian_russian_lexical_runtime_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\tmingrelian\trussian\tlicense\t"
            "target_language\treview_status\treview_reason\traw_api_path\tcontent_sha256\t"
            "language_section_sha256\trevid\tsource_url\tdefinition_rendered\tdefinition_wikitext\n"
            "ruwiktionary:1\tru_wiktionary_xmf\tlexical_dictionary_definition\t"
            "სერი\tночь\tCC BY-SA 4.0\trussian\tready\t"
            "russian_gloss_semantically_corroborated_by_runtime_lexical_evidence\traw.json\t"
            "1111111111111111111111111111111111111111111111111111111111111111\t"
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\t"
            "1\thttps://ru.wiktionary.org/wiki/test-1\tночь\t[[ночь]]\n"
            "ruwiktionary:2\tru_wiktionary_xmf\tlexical_dictionary_definition\t"
            "წყარი\tвода\tCC BY-SA 4.0\trussian\tready\t"
            "russian_gloss_semantically_corroborated_by_runtime_lexical_evidence\traw.json\t"
            "2222222222222222222222222222222222222222222222222222222222222222\t"
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\t"
            "2\thttps://ru.wiktionary.org/wiki/test-2\tвода\t[[вода]]\n",
            encoding="utf-8",
        )
        ready.joinpath("ruwiktionary_mingrelian_russian_lexical_ready.tsv").write_text(
            ready.joinpath("ruwiktionary_mingrelian_russian_lexical_runtime_ready.tsv").read_text(
                encoding="utf-8"
            ),
            encoding="utf-8",
        )
        ready.joinpath("supplemental_mingrelian_georgian_pairs_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\tdomain_type\tmingrelian\tgeorgian\n"
            "new:5\tcourse\tordinary_example\t\tმუჭო რე?\tროგორ არის?\n"
            "new:6\tcourse\tordinary_example\t\tჯიმა ქომორთუ\tძმა მოვიდა\n",
            encoding="utf-8",
        )
        ready.joinpath("kajaia_mingrelian_georgian_lexical_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\tmingrelian\tgeorgian\t"
            "source_review_status\truntime_decision\tsource_path\tsource_sha256\t"
            "source_line_start\tsource_line_end\n"
            "kajaia_dictionary_context_source:13\tkajaia_dictionary_context_source\t"
            "lexical_dictionary_definition\tაბან-ი\tადგილი\tready\tready_runtime_private\t"
            "argo/private_data/context_source.txt\t"
            "c875d8c8d50481a69f0dfc54bbce7bc50746b6b4e928fd7878e113fc9aed1dc2\t"
            "100\t103\n",
            encoding="utf-8",
        )
        ready.joinpath("kawiktionary_mingrelian_georgian_lexical_runtime_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\tmingrelian\tgeorgian\tlicense\t"
            "target_language\treview_status\treview_reason\traw_api_path\tcontent_sha256\t"
            "language_section_sha256\trevid\tsource_url\tdefinition_rendered\tdefinition_wikitext\n"
            "kawiktionary:1\tka_wiktionary_xmf\tlexical_dictionary_definition\t"
            "ჯა\tხე\tCC BY-SA 4.0\tgeorgian\tready\t"
            "strict_novel_georgian_dictionary_gloss_row_audited\traw.json\t"
            "1111111111111111111111111111111111111111111111111111111111111111\t"
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\t"
            "1\thttps://ka.wiktionary.org/wiki/test-1\tხე\t[[ხე]]\n"
            "kawiktionary:2\tka_wiktionary_xmf_material_culture_2022\t"
            "lexical_dictionary_definition\tჯიმა ქომორთუ\tძმა მოვიდა\tCC BY-SA 4.0\t"
            "georgian\tready\tcited_material_culture_definition_row_audited\traw.json\t"
            "2222222222222222222222222222222222222222222222222222222222222222\t"
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\t"
            "2\thttps://ka.wiktionary.org/wiki/test-2\t"
            "ძმა მოვიდა\t[[ძმა]] მოვიდა\n",
            encoding="utf-8",
        )
        ready.joinpath("kawiktionary_mingrelian_georgian_lexical_ready.tsv").write_text(
            ready.joinpath("kawiktionary_mingrelian_georgian_lexical_runtime_ready.tsv").read_text(
                encoding="utf-8"
            ),
            encoding="utf-8",
        )
        ready.joinpath("maerchenforschung_mingrelian_georgian_paragraph_pairs_runtime_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\tdomain_type\tmingrelian\tgeorgian\t"
            "license\tlicense_url\tsource_review_status\truntime_decision\truntime_review_reason\t"
            "repository_commit\tmingrelian_source_path\tgeorgian_source_path\t"
            "mingrelian_source_sha256\tgeorgian_source_sha256\tmingrelian_paragraph_span\t"
            "georgian_paragraph_span\n"
            "maerchen:1\tmaerchenforschung_xmf_kat_cc_by_2026\t"
            "source_parallel_narrative_paragraph\tfolklore_parallel_prose\t"
            "თე მაშუფაქ სანადიროთ მიდართ დო ნადირ ქიმიღჷ.\t"
            "ეს მაშუფა სანადიროდ წავიდა და ნადირი მოიტანა.\t"
            "CC BY 4.0\thttps://creativecommons.org/licenses/by/4.0/\tready\tready_runtime\t"
            "strict_additive_source_parallel_narrative_or_dialogue_pair\t"
            "91efdf30ddacd0ad38c9070d0cd54044fdf64605\t"
            "output/mingrelian/sources/discovery/github-wave34/maerchenforschung/textsammlung/xmf/"
            "cc_xmf_xmf_3.xml\t"
            "output/mingrelian/sources/discovery/github-wave34/maerchenforschung/textsammlung/xmf/"
            "cc_xmf_kat_3.xml\t"
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\t"
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\t"
            "018\t018\n",
            encoding="utf-8",
        )
        ready.joinpath("maerchenforschung_mingrelian_georgian_paragraph_pairs_ready.tsv").write_text(
            ready.joinpath(
                "maerchenforschung_mingrelian_georgian_paragraph_pairs_runtime_ready.tsv"
            ).read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        ready.joinpath("kadmos_2023_mingrelian_georgian_fieldwork_runtime_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\tdomain_type\tmingrelian\tgeorgian\t"
            "license\tlicense_url\tsource_review_status\truntime_decision\t"
            "runtime_review_reason\tdoi\tsource_pdf_sha256\tsource_page\t"
            "pdf_page\tsource_page_image\tsource_page_image_sha256\tsource_reference\t"
            "verbatim_source_preserved\n"
            "kadmos:1\tkadmos_megrelian_documentation_2023\tfieldwork_parallel_sentence\t"
            "linguistic_fieldwork_sentence\t"
            "კირით დო ტუტათ ინახებუუ ჲაგვანიი დინახჲე, ნამდგა ობიქ ვემეკიდაასჷნ.\t"
            "კირით და ნაცრით ინახება ქვევრი, რომ ობი არ მოიკიდოს\t"
            "CC BY-NC 4.0\thttps://creativecommons.org/licenses/by-nc/4.0/\tready\t"
            "ready_runtime_private_noncommercial\t"
            "explicit_source_local_fieldwork_pair_private_noncommercial\t"
            "10.32859/kadmos/15/224-235\t"
            "0e2ab609698b07c7c6a2df7cdacf0844f634a186d5befd5c7ea9944c38490ee4\t232\t9\t"
            "output/mingrelian/audit/transcriptions/kadmos-megrelian-documentation-2023/"
            "rendered/page-09.png\t"
            "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff\t"
            "example_3\tyes\n",
            encoding="utf-8",
        )
        ready.joinpath("kadmos_2023_mingrelian_georgian_fieldwork_ready.tsv").write_text(
            ready.joinpath(
                "kadmos_2023_mingrelian_georgian_fieldwork_runtime_ready.tsv"
            ).read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        ready.joinpath("mlc_eaf_mingrelian_georgian_english_sentence_pairs_runtime_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\tmingrelian\tenglish\tgeorgian\t"
            "load_english\tload_georgian\treview_status\trender_agreement\n"
            "mlc:1\tmlc\tstructurally_aligned_three_way_sentence\tსქუა ქომორთუ\t"
            "The child came.\tბავშვი მოვიდა.\tyes\tyes\tready\texact\n"
            "mlc:2\tmlc\tstructurally_aligned_three_way_sentence\tჯიმა ქომორთუ\t"
            "The brother came.\tძმა მოვიდა.\tno\tyes\tready\twhitespace_only_difference\n"
            "mlc:3\tmlc\tstructurally_aligned_three_way_sentence\tმუჭო რე?\t"
            "How is it?\tროგორ არის?\tyes\tno\tready\texact\n",
            encoding="utf-8",
        )
        ready.joinpath("common_voice_mingrelian_english_sentence_pairs_runtime_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\tmingrelian\tenglish\tlicense\t"
            "mingrelian_pattern_simple\tenglish_pattern_simple\treview_status\treview_reason\n"
            "common-voice:1\tcommon_voice_github_localization\t"
            "key_aligned_software_localization_sentence\tხონარი ორთაშური რე.\t"
            "Voice is natural.\tMPL-2.0\tyes\tyes\tready\tstrict_plain_sentence_additive\n",
            encoding="utf-8",
        )
        ready.joinpath("common_voice_spontaneous_mingrelian_english_sentence_pairs_runtime_ready.tsv").write_text(
            "source_id\tsource_family\tevidence_type\tmingrelian\tenglish\tlicense\t"
            "mingrelian_pattern_simple\tenglish_pattern_simple\treview_status\treview_reason\n"
            "common-voice-spontaneous:1\tcommon_voice_spontaneous_github_localization\t"
            "key_aligned_spontaneous_speech_localization_sentence\t"
            "მუ კილი უღუ თე ზიტყვასქვილეფს?\t"
            "What issues are you experiencing with this content?\tMPL-2.0\tyes\tyes\t"
            "ready\tstrict_plain_sentence_additive\n",
            encoding="utf-8",
        )
        return ready

    def test_builder_merges_supported_ready_assets_and_preserves_baseline_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            output = root / "runtime"

            report = build_runtime_data(
                baseline_private_data_root=baseline,
                ready_dir=ready,
                output_dir=output,
            )

            self.assertEqual(report["source_ready_counts"]["mingrelian_english_lexicon"], 8)
            self.assertEqual(
                report["source_ready_counts"]["mlc_mingrelian_english_cardinal_numerals"],
                1,
            )
            self.assertEqual(report["source_ready_counts"]["diacl_mingrelian_english_lexicon"], 2)
            self.assertEqual(report["source_ready_counts"]["datsemshift_mingrelian_english_lexicon"], 2)
            self.assertEqual(report["source_ready_counts"]["kaikki_mingrelian_english_sentence_pairs"], 2)
            self.assertEqual(report["source_ready_counts"]["mlc_eaf_three_way_sentence_pairs"], 3)
            self.assertEqual(report["source_ready_counts"]["mlc_eaf_english_sentence_pairs"], 2)
            self.assertEqual(report["source_ready_counts"]["mlc_eaf_georgian_sentence_pairs"], 2)
            self.assertEqual(report["source_ready_counts"]["common_voice_mingrelian_english_sentence_pairs"], 1)
            self.assertEqual(
                report["source_ready_counts"]["common_voice_spontaneous_mingrelian_english_sentence_pairs"],
                1,
            )
            self.assertEqual(report["source_ready_counts"]["ruwiktionary_mingrelian_russian_lexicon"], 2)
            self.assertEqual(report["source_ready_counts"]["kajaia_mingrelian_georgian_lexicon"], 1)
            self.assertEqual(report["source_ready_counts"]["kawiktionary_mingrelian_georgian_lexicon"], 2)
            self.assertEqual(report["source_ready_counts"]["maerchenforschung_mingrelian_georgian_pairs"], 1)
            self.assertEqual(report["source_ready_counts"]["kadmos_mingrelian_georgian_pairs"], 1)
            self.assertEqual(report["runtime_deduped_counts"]["master_lexicon"], 8)
            self.assertEqual(report["runtime_deduped_counts"]["gal"], 3)
            self.assertEqual(report["runtime_deduped_counts"]["parallel_pairs"], 8)
            self.assertEqual(report["runtime_deduped_counts"]["sentence_pairs"], 6)
            self.assertEqual(
                report["duplicates_removed"],
                {"master_lexicon": 1, "gal": 2, "parallel_pairs": 2, "sentence_pairs": 1},
            )

            for filename in (
                "kk.tsv",
                "context_source.txt",
                "harris.txt",
                "harris_compact.txt",
                "harris_mkhedruli.txt",
            ):
                self.assertEqual(output.joinpath(filename).read_bytes(), baseline.joinpath(filename).read_bytes())
            self.assertEqual(
                output.joinpath("gal_trilingual.tsv").read_bytes(),
                baseline.joinpath("gal_trilingual.tsv").read_bytes(),
            )

            self.assertEqual(
                output.joinpath("sentence_pairs.tsv").read_text(encoding="utf-8").splitlines(),
                [
                    "baseline sentence\tEnglish sentence",
                    "ჯიმა ქომორთუ\tThe brother came.",
                    "სქუა ქომორთუ\tThe child came.",
                    "მუჭო რე?\tHow is it?",
                    "ხონარი ორთაშური რე.\tVoice is natural.",
                    "მუ კილი უღუ თე ზიტყვასქვილეფს?\tWhat issues are you experiencing with this content?",
                ],
            )
            self.assertTrue(output.joinpath("enwiktionary_kaikki_mingrelian_forms_not_loaded.tsv").exists())
            self.assertTrue(output.joinpath("enwiktionary_kaikki_mingrelian_lexical_relations_not_loaded.tsv").exists())
            self.assertTrue(output.joinpath("mlc_eaf_sentence_pairs_source_provenance.tsv").exists())
            self.assertTrue(output.joinpath("mlc_cardinal_numerals_source_provenance.tsv").exists())
            self.assertTrue(output.joinpath("diacl_mingrelian_english_lexical_source_provenance.tsv").exists())
            self.assertTrue(output.joinpath("datsemshift_mingrelian_english_lexical_source_provenance.tsv").exists())
            self.assertTrue(output.joinpath("datsemshift_mingrelian_semantic_relations_not_loaded.tsv").exists())
            self.assertTrue(output.joinpath("common_voice_sentence_pairs_source_provenance.tsv").exists())
            self.assertTrue(
                output.joinpath("common_voice_spontaneous_sentence_pairs_source_provenance.tsv").exists()
            )
            self.assertTrue(
                output.joinpath("maerchenforschung_mingrelian_georgian_source_provenance.tsv").exists()
            )
            self.assertTrue(
                output.joinpath("kadmos_mingrelian_georgian_source_provenance.tsv").exists()
            )
            self.assertTrue(
                output.joinpath("kajaia_mingrelian_georgian_lexical_source_provenance.tsv").exists()
            )

            with output.joinpath("parallel_pairs.tsv").open("r", encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file, delimiter="\t"))
            self.assertEqual(rows[1]["source_id"], "new:6")
            self.assertEqual(rows[1]["source_family"], "course")
            self.assertEqual(rows[1]["evidence_type"], "ordinary_example")
            self.assertEqual(rows[2]["source_id"], "kajaia_dictionary_context_source:13")
            self.assertEqual(rows[2]["source_family"], "kajaia_dictionary_context_source")
            self.assertEqual(rows[2]["evidence_type"], "lexical_dictionary_definition")

    def test_builder_output_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            outputs = (root / "runtime-a", root / "runtime-b")
            for output in outputs:
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=output,
                )
            for filename in (
                "master-lexicon-mkhedruli.csv",
                "gal.tsv",
                "gal_trilingual.tsv",
                "parallel_pairs.tsv",
                "sentence_pairs.tsv",
                "enwiktionary_kaikki_mingrelian_forms_not_loaded.tsv",
                "enwiktionary_kaikki_mingrelian_lexical_relations_not_loaded.tsv",
                "mlc_eaf_sentence_pairs_source_provenance.tsv",
                "mlc_cardinal_numerals_source_provenance.tsv",
                "diacl_mingrelian_english_lexical_source_provenance.tsv",
                "datsemshift_mingrelian_english_lexical_source_provenance.tsv",
                "datsemshift_mingrelian_semantic_relations_not_loaded.tsv",
                "common_voice_sentence_pairs_source_provenance.tsv",
                "common_voice_spontaneous_sentence_pairs_source_provenance.tsv",
                "maerchenforschung_mingrelian_georgian_source_provenance.tsv",
                "kadmos_mingrelian_georgian_source_provenance.tsv",
                "kajaia_mingrelian_georgian_lexical_source_provenance.tsv",
                "kawiktionary_mingrelian_georgian_lexical_source_provenance.tsv",
                "ruwiktionary_mingrelian_russian_lexical_source_provenance.tsv",
                "mingrelian_runtime_build_report.json",
            ):
                self.assertEqual(outputs[0].joinpath(filename).read_bytes(), outputs[1].joinpath(filename).read_bytes())
            json.loads(outputs[0].joinpath("mingrelian_runtime_build_report.json").read_text(encoding="utf-8"))

    def test_builder_rejects_kadmos_rows_with_wrong_license(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "kadmos_2023_mingrelian_georgian_fieldwork_runtime_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace("CC BY-NC 4.0", "unknown", 1),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "unexpected license metadata"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_builder_rejects_kadmos_rows_with_wrong_page_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "kadmos_2023_mingrelian_georgian_fieldwork_runtime_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace("\t232\t9\t", "\t231\t8\t", 1),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "unexpected source page"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_builder_rejects_protected_eval_family_ready_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "supplemental_mingrelian_english_lexicon_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace(
                    "new:1", "opus_tatoeba:1", 1
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "protected eval source family"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_builder_rejects_protected_eval_family_in_kajaia_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "kajaia_mingrelian_georgian_lexical_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace(
                    "argo/private_data/context_source.txt",
                    "argo/private_data/tatoeba_context_source.txt",
                    1,
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "protected eval source family"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_builder_rejects_non_runtime_ready_kajaia_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "kajaia_mingrelian_georgian_lexical_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace(
                    "\tready_runtime_private\t",
                    "\theld_private\t",
                    1,
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "not runtime-ready"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_zero_ready_build_preserves_historical_lexical_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            baseline.joinpath("gal.tsv").write_text(
                "Russian\tMingrelian\n"
                "дом\tსუდე\n"
                "дом\tსუდე\n",
                encoding="utf-8",
            )
            ready = root / "ready"
            ready.mkdir()
            output = root / "runtime"

            report = build_runtime_data(
                baseline_private_data_root=baseline,
                ready_dir=ready,
                output_dir=output,
            )

            self.assertEqual(report["runtime_deduped_counts"]["gal"], 2)
            self.assertEqual(report["duplicates_removed"]["gal"], 0)
            for filename in ("master-lexicon-mkhedruli.csv", "gal.tsv"):
                self.assertEqual(output.joinpath(filename).read_bytes(), baseline.joinpath(filename).read_bytes())

    def test_builder_refuses_live_private_data_root(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            live_root = root / "live-private-data"
            live_root.mkdir()
            sentinel = live_root / "sentinel.txt"
            sentinel.write_text("untouched", encoding="utf-8")

            with patch("scripts.build_mingrelian_runtime_data.DEFAULT_LIVE_PRIVATE_DATA_ROOT", live_root):
                with self.assertRaises(ValueError):
                    build_runtime_data(
                        baseline_private_data_root=baseline,
                        ready_dir=ready,
                        output_dir=live_root,
                    )
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "untouched")
            self.assertEqual(list(live_root.iterdir()), [sentinel])

    def test_builder_rejects_non_ready_mlc_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            mlc_path = ready / "mlc_eaf_mingrelian_georgian_english_sentence_pairs_runtime_ready.tsv"
            mlc_path.write_text(
                mlc_path.read_text(encoding="utf-8").replace("\tready\texact\n", "\theld\texact\n", 1),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "review_status=held"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_builder_rejects_non_ready_mlc_cardinal_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "mlc_mingrelian_english_cardinal_numerals_runtime_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace("\tready\tready_runtime\t", "\theld\tready_runtime\t", 1),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "not source-ready"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_builder_rejects_non_runtime_ready_diacl_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "diacl_mingrelian_english_lexical_runtime_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace("\tready_runtime\t", "\theld_runtime\t", 1),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "not runtime-ready"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_builder_rejects_non_runtime_ready_datsemshift_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "datsemshift_mingrelian_english_lexical_runtime_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace("\tready_runtime\t", "\theld_runtime\t", 1),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "not runtime-ready"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_builder_rejects_non_ready_common_voice_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "common_voice_mingrelian_english_sentence_pairs_runtime_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace("\tready\tstrict_", "\theld\tstrict_", 1),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "review_status=held"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_builder_rejects_non_ready_common_voice_spontaneous_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "common_voice_spontaneous_mingrelian_english_sentence_pairs_runtime_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace("\tready\tstrict_", "\theld\tstrict_", 1),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "review_status=held"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_builder_rejects_unapproved_wiktionary_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "kawiktionary_mingrelian_georgian_lexical_runtime_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace(
                    "strict_novel_georgian_dictionary_gloss_row_audited",
                    "unapproved_review_reason",
                    1,
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "unapproved review reason"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )

    def test_builder_rejects_non_runtime_ready_maerchenforschung_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            baseline = self._write_baseline(root)
            ready = self._write_ready(root)
            source = ready / "maerchenforschung_mingrelian_georgian_paragraph_pairs_runtime_ready.tsv"
            source.write_text(
                source.read_text(encoding="utf-8").replace("\tready_runtime\t", "\theld_runtime\t", 1),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "not runtime-ready"):
                build_runtime_data(
                    baseline_private_data_root=baseline,
                    ready_dir=ready,
                    output_dir=root / "runtime",
                )


if __name__ == "__main__":
    unittest.main()
