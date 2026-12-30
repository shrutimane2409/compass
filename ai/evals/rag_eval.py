"""Retrieval evaluation: does the expected official page appear in the top-k results?

Usage (from ai/, after ingesting data/sources.txt):  python -m evals.rag_eval [k]
Reports hit@k and MRR (mean reciprocal rank). Exits non-zero if hit@k falls below the threshold.
"""
import argparse
import json
import sys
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


def main(k: int = 6, output: Path | None = None) -> None:
    from app import retrieval
    from app.embeddings import EmbeddingQuotaExhausted

    if k < 1:
        sys.exit("k must be positive")
    cases = [json.loads(l) for l in Path(__file__).with_name("rag_cases.jsonl").read_text().splitlines() if l.strip()]
    if not cases:
        sys.exit("No retrieval evaluation cases found")
    results = []
    for c in cases:
        try:
            urls = [ch.source_url for ch in retrieval.search(c["question"], k=k)]
        except EmbeddingQuotaExhausted as ex:
            sys.exit(f"\nStopped: {ex}")
        r = rank_of(c["expect_urls"], urls)
        results.append({
            "question": c["question"], "category": c["category"],
            "rank": r, "expected_urls": c["expect_urls"], "retrieved_urls": urls,
        })
        print(f"{'HIT ' if r else 'MISS'} rank={r or '-':<2} {c['question']}")
    report = build_report(results, k)
    overall = report["overall"]
    print(f"\nhit@{k} = {overall['hit_rate']:.2f}   MRR = {overall['mrr']:.2f}   ({overall['cases']} cases)")
    for category, values in report["by_category"].items():
        print(f"  {category}: hit@{k}={values['hit_rate']:.2f} MRR={values['mrr']:.2f} ({values['cases']} cases)")
    if output is not None:
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    sys.exit(0 if overall["hit_rate"] >= THRESHOLD else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("k", nargs="?", type=int, default=6)
    parser.add_argument("--json-output", type=Path, help="Write detailed result and category metrics.")
    args = parser.parse_args()
    main(args.k, args.json_output)
