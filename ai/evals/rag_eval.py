"""Retrieval evaluation: does the expected official page appear in the top-k results?

Usage (from ai/, after ingesting data/sources.txt):  python -m evals.rag_eval [k]
Reports hit@k and MRR (mean reciprocal rank). Exits non-zero if hit@k falls below the threshold.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from urllib.parse import parse_qsl, urlsplit

THRESHOLD = 0.8


def canonical_url(url: str) -> tuple:
    """Match the official source page, not an arbitrary URL substring."""
    parts = urlsplit(url)
    return (
        parts.scheme.lower(),
        parts.netloc.lower(),
        parts.path.rstrip("/") or "/",
        tuple(sorted(parse_qsl(parts.query, keep_blank_values=True))),
    )


def rank_of(expected: list[str], urls: list[str]) -> int | None:
    accepted = {canonical_url(url) for url in expected}
    for i, url in enumerate(urls, start=1):
        if canonical_url(url) in accepted:
            return i
    return None


def metrics(ranks: list[int | None]) -> dict:
    if not ranks:
        raise ValueError("At least one result is required")
    return {
        "cases": len(ranks),
        "hits": sum(rank is not None for rank in ranks),
        "hit_rate": sum(rank is not None for rank in ranks) / len(ranks),
        "mrr": sum(1 / rank if rank else 0 for rank in ranks) / len(ranks),
    }


def build_report(results: list[dict], k: int) -> dict:
    groups: dict[str, list[int | None]] = {}
    for result in results:
        groups.setdefault(result["category"], []).append(result["rank"])
    return {
        "k": k,
        "threshold": THRESHOLD,
        "overall": metrics([result["rank"] for result in results]),
        "by_category": {category: metrics(ranks) for category, ranks in sorted(groups.items())},
        "results": results,
    }


def git_revision() -> str | None:
    if os.getenv("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"]
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def evaluate(cases: list[dict], k: int, find_urls, metadata: dict) -> dict:
    """An incomplete run is evidence of an evaluation failure, not a quality score."""
    results = []
    for case in cases:
        try:
            urls = find_urls(case["question"], k)
        except Exception as ex:
            return {
                "status": "incomplete", "k": k, "threshold": THRESHOLD,
                "case_count": len(cases), "evaluated_count": len(results),
                "error_type": type(ex).__name__, "metadata": metadata,
                "results": results,
            }
        rank = rank_of(case["expect_urls"], urls)
        results.append({
            "question": case["question"], "category": case["category"],
            "rank": rank, "expected_urls": case["expect_urls"], "retrieved_urls": urls,
        })
        print(f"{'HIT ' if rank else 'MISS'} rank={rank or '-':<2} {case['question']}")
    return {
        **build_report(results, k), "status": "complete",
        "case_count": len(cases), "evaluated_count": len(results), "metadata": metadata,
    }


def main(k: int = 6, output: Path | None = None) -> None:
    from app import retrieval
    from app.config import get_settings

    if k < 1:
        sys.exit("k must be positive")
    data = Path(__file__).with_name("rag_cases.jsonl").read_bytes()
    cases = [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]
    if not cases:
        sys.exit("No retrieval evaluation cases found")
    metadata = {
        "dataset_sha256": hashlib.sha256(data).hexdigest(),
        "git_revision": git_revision(),
        "embedding_model": get_settings().embedding_model,
        "started_utc": datetime.now(timezone.utc).isoformat(),
    }
    report = evaluate(cases, k, lambda question, count: [
        chunk.source_url for chunk in retrieval.search(question, k=count)
    ], metadata)
    if output is not None:
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if report["status"] != "complete":
        print(f"Stopped after {report['evaluated_count']}/{report['case_count']} cases ({report['error_type']}).")
        sys.exit(2)
    overall = report["overall"]
    print(f"\nhit@{k} = {overall['hit_rate']:.2f}   MRR = {overall['mrr']:.2f}   ({overall['cases']} cases)")
    for category, values in report["by_category"].items():
        print(f"  {category}: hit@{k}={values['hit_rate']:.2f} MRR={values['mrr']:.2f} ({values['cases']} cases)")
    sys.exit(0 if overall["hit_rate"] >= THRESHOLD else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("k", nargs="?", type=int, default=6)
    parser.add_argument("--json-output", type=Path, help="Write detailed result and category metrics.")
    args = parser.parse_args()
    main(args.k, args.json_output)
