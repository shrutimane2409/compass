"""Compare complete retrieval reports on the same labels and k, offline."""
import argparse
import json
from pathlib import Path
from .rag_eval import rank_of, metrics

def validated(report):
    if report.get("status") != "complete":
        raise ValueError("Both runs must be complete")
    k = report.get("k")
    if type(k) is not int or k < 1:
        raise ValueError("Invalid cutoff")
    metadata = report.get("metadata") or {}
    if not metadata.get("dataset_sha256"):
        raise ValueError("Dataset fingerprint required")
    results = report.get("results")
    if not isinstance(results,list) or not results or len(results)!=report.get("case_count") or len(results)!=report.get("evaluated_count"):
        raise ValueError("Inconsistent report counts")
    keyed = {}
    for case in results:
        question = case["question"]
        if not isinstance(question,str) or not question or question in keyed:
            raise ValueError("Duplicate or invalid question")
        expected, retrieved = case["expected_urls"], case["retrieved_urls"]
        if not expected or len(retrieved)>k:
            raise ValueError("Invalid labels or retrieval count")
        rank = rank_of(expected,retrieved)
        if rank != case["rank"]:
            raise ValueError("Reported rank inconsistent with returned URLs")
        keyed[question] = (case["category"], tuple(sorted(expected)), rank)
    return metadata,k,keyed

def compare(baseline, candidate):
    old_meta,k,a=validated(baseline)
    new_meta,new_k,b=validated(candidate)
    if old_meta["dataset_sha256"]!=new_meta["dataset_sha256"] or k!=new_k or set(a)!=set(b):
        raise ValueError("Reports must have matching dataset, cutoff and questions")
    if any(a[q][:2]!=b[q][:2] for q in a):
        raise ValueError("Case labels or categories changed")
    def summarize(questions):
        prior=metrics([a[q][2] for q in questions])
        after=metrics([b[q][2] for q in questions])
        return {"baseline":prior,"candidate":after,
                "hit_rate_delta":after["hit_rate"]-prior["hit_rate"],
                "mrr_delta":after["mrr"]-prior["mrr"]}
    changes=[]
    for q in sorted(a):
        if a[q][2]!=b[q][2]:
            changes.append({"question":q,"category":a[q][0],"before":a[q][2],"after":b[q][2],
                            "direction":"improved" if (b[q][2] or k+1)<(a[q][2] or k+1) else "regressed"})
    return {"scope":"paired source-retrieval comparison; not an answer-quality assessment",
            "k":k,"dataset_sha256":old_meta["dataset_sha256"],
            "baseline_model":old_meta.get("embedding_model"),"candidate_model":new_meta.get("embedding_model"),
            "baseline_revision":old_meta.get("git_revision"),"candidate_revision":new_meta.get("git_revision"),
            "overall":summarize(sorted(a)),
            "by_category":{c:summarize([q for q in sorted(a) if a[q][0]==c]) for c in sorted({v[0] for v in a.values()})},
            "changes":changes,
            "limitations":["identical labels and cutoff do not guarantee identical indexed corpus",
                           "a small evaluation suite does not establish generalization"]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("candidate",type=Path)
    args=p.parse_args()
    try:
        r=compare(json.loads(args.baseline.read_text()),json.loads(args.candidate.read_text()))
    except (ValueError,TypeError,KeyError,OSError) as exc:
        p.error(f"Cannot compare reports: {type(exc).__name__}")
    print(json.dumps(r,indent=2))

if __name__=="__main__":
    main()
