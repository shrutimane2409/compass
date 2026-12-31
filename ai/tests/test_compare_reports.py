import unittest
from evals.compare_reports import compare

URL="https://example.org/case"
def report(hit=True):
    return {"status":"complete","k":3,"case_count":1,"evaluated_count":1,
            "metadata":{"dataset_sha256":"fixture","embedding_model":"fixture"},
            "results":[{"question":"synthetic example","category":"demo","expected_urls":[URL],
                        "retrieved_urls":[URL] if hit else [],"rank":1 if hit else None}]}
class ComparisonTests(unittest.TestCase):
    def test_gain(self):
        r=compare(report(False),report())
        self.assertEqual(r["overall"]["mrr_delta"],1)
        self.assertEqual(r["changes"][0]["direction"],"improved")
    def test_regression(self):
        self.assertEqual(compare(report(),report(False))["changes"][0]["direction"],"regressed")
    def test_incomplete(self):
        a=report();a["status"]="incomplete"
        with self.assertRaises(ValueError): compare(a,report())
    def test_different_dataset(self):
        a=report();a["metadata"]["dataset_sha256"]="other"
        with self.assertRaises(ValueError): compare(a,report())
    def test_reject_inconsistent_rank(self):
        a=report();a["results"][0]["rank"]=2
        with self.assertRaises(ValueError): compare(a,report())
    def test_reject_changed_labels(self):
        a=report(False);a["results"][0]["expected_urls"]=["https://example.org/other"]
        with self.assertRaises(ValueError): compare(a,report(False))
