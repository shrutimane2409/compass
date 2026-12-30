import json
import unittest
from pathlib import Path

from evals.rag_eval import build_report, canonical_url, evaluate, rank_of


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

    def test_metrics_keep_misses_in_denominator(self):
        results = [
            {"category": "course", "rank": 1},
            {"category": "course", "rank": None},
            {"category": "cost", "rank": 2},
        ]
        report = build_report(results, 6)
        self.assertEqual(report["overall"]["cases"], 3)
        self.assertAlmostEqual(report["overall"]["hit_rate"], 2 / 3)
        self.assertAlmostEqual(report["overall"]["mrr"], 0.5)
        self.assertEqual(report["by_category"]["course"]["hit_rate"], 0.5)
        self.assertEqual(report["by_category"]["cost"]["mrr"], 0.5)

    def test_case_questions_unique_and_categories_present(self):
        root = Path(__file__).resolve().parents[2]
        cases = [json.loads(line) for line in (root / "ai/evals/rag_cases.jsonl").read_text().splitlines() if line.strip()]
        self.assertEqual(len(cases), len({case["question"] for case in cases}))
        self.assertEqual({case["category"] for case in cases}, {"course", "cost", "scholarship"})
        self.assertGreaterEqual(len(cases), 24)

    def test_completed_evaluation_includes_provenance(self):
        cases = [{"question": "fees", "category": "cost", "expect_urls": ["https://example.org/fees"]}]
        metadata = {"dataset_sha256": "test", "embedding_model": "fixture"}
        report = evaluate(cases, 6, lambda question, k: ["https://example.org/fees"], metadata)
        self.assertEqual(report["status"], "complete")
        self.assertEqual(report["overall"]["hit_rate"], 1.0)
        self.assertEqual(report["metadata"], metadata)
        self.assertEqual(report["evaluated_count"], 1)

    def test_incomplete_run_never_claims_quality_score(self):
        cases = [
            {"question": "first", "category": "course", "expect_urls": ["https://example.org/first"]},
            {"question": "second", "category": "cost", "expect_urls": ["https://example.org/second"]},
        ]

        def find_urls(question, k):
            if question == "second":
                raise RuntimeError("private connection detail")
            return ["https://example.org/first"]

        report = evaluate(cases, 6, find_urls, {"dataset_sha256": "fixture"})
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["evaluated_count"], 1)
        self.assertEqual(report["case_count"], 2)
        self.assertEqual(report["error_type"], "RuntimeError")
        self.assertNotIn("overall", report)
        self.assertNotIn("private connection detail", json.dumps(report))
