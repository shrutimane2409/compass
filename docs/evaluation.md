# Retrieval evaluation

The 24-question suite is a source-retrieval evaluation, not an assessment of final answers,
citation entailment or counselling correctness. Labels designate official source pages;
new live scores must be measured, not inferred from successful unit tests.

## Local run

After ingesting the official pages into a dedicated local/evaluation database, run from `ai/`:

```bash
python -m evals.rag_eval 6 --json-output /tmp/compass-rag-results.json
```

This uses 24 query embeddings when there are no cached queries. It writes the dataset
SHA-256, Git revision, embedding model, start time, ranks and per-category metrics. Exit
code 0 means the overall hit-rate threshold was met, 1 means it was missed, and 2 means
evaluation was interrupted (e.g. database or provider failure). Incomplete reports
intentionally omit aggregate quality scores.

## Optional manual GitHub Actions run

1. Provision a separate evaluation database containing the ingested public-document corpus
   with the same embedding model. Use a reader login granted only the required schema
   usage and SELECT on `documents`. Do not connect this workflow to student accounts or
   production data; do not grant writes.
2. In GitHub Settings → Environments, configure `compass-evaluation` with
   `COMPASS_EVAL_DATABASE_URL` (the read-only connection) and
   `COMPASS_EVAL_GEMINI_API_KEY` (a dedicated evaluation key). Restrict this environment to the reviewed `main` branch (and require owner approval if available). Never commit or share values.
3. From Actions, run **Manual retrieval evaluation** on the reviewed main branch.
4. Download the evaluation artifact. Check status and inspect misses by category before
   reporting any score. The workflow retains artifacts for 14 days.

The workflow is not scheduled and does not run on pull requests. A quota or connection
failure cannot be mistaken for a passing quality score. No secrets are included in the
report; it contains the public case questions and retrieved source URLs, so use only a
public-document evaluation corpus.

## Compare two completed runs offline

From `ai/`, save independently generated baseline and candidate reports, then run:

```bash
python -m evals.compare_reports baseline.json candidate.json > comparison.json
python -m unittest discover -s tests -p 'test_compare_reports.py'
```

The comparison checks the same dataset fingerprint, cutoff, labels and questions, recomputes ranks from returned URLs, and reports paired changes in hit rate, MRR and category metrics. It refuses incomplete reports. Record the corpus snapshot and retrieval configuration separately; identical labels alone do not prove identical indexed documents. No live retrieval scores are implied by passing the offline tool's tests.

