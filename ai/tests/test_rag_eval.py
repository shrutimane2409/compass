import json
import unittest
from pathlib import Path

from evals.rag_eval import canonical_url, rank_of


class RetrievalEvaluationTests(unittest.TestCase):
    def test_wrong_course_on_same_host_is_not_a_hit(self):
        target = "https://hub.ucd.ie/usis/!W_HU_MENU.P_PUBLISH?p_tag=COURSE&MAJR=T150"
        wrong = target.replace("T150", "T195")
        self.assertIsNone(rank_of([target], [wrong]))
        self.assertEqual(rank_of([target], [wrong, target]), 2)

    def test_query_parameter_order_and_fragment_do_not_change_page(self):
        target = "https://hub.ucd.ie/usis/!W_HU_MENU.P_PUBLISH?p_tag=COURSE&MAJR=T150"
        reordered = "https://hub.ucd.ie/usis/!W_HU_MENU.P_PUBLISH?MAJR=T150&p_tag=COURSE#modules"
        self.assertEqual(rank_of([target], [reordered]), 1)

    def test_near_match_and_unofficial_host_are_rejected(self):
        target = "https://www.ucc.ie/en/ckr49/"
        self.assertIsNone(rank_of([target], [
            "https://www.ucc.ie/en/ckr490/",
            "https://www.ucc.ie.example.org/en/ckr49/",
            "https://example.org/?url=https://www.ucc.ie/en/ckr49/",
        ]))
        self.assertEqual(rank_of([target], ["https://www.ucc.ie/en/ckr49"]), 1)

    def test_alternative_official_pages_are_accepted(self):
        target = "https://www.ul.ie/study/postgraduate/software-engineering-msc"
        module_page = target + "/programme-content"
        self.assertEqual(rank_of([target, module_page], [module_page]), 1)

    def test_gold_labels_reference_ingestion_manifest(self):
        root = Path(__file__).resolve().parents[2]
        sources = {
            canonical_url(line.split(" | ")[0])
            for line in (root / "data/sources.txt").read_text().splitlines()
            if line.startswith("https://")
        }
        cases_path = root / "ai/evals/rag_cases.jsonl"
        cases = [json.loads(line) for line in cases_path.read_text().splitlines() if line.strip()]
        self.assertTrue(cases)
        for case in cases:
            with self.subTest(question=case["question"]):
                self.assertTrue(case["expect_urls"])
                self.assertTrue(all(canonical_url(url) in sources for url in case["expect_urls"]))
