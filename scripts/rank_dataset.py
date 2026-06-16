"""Rank a real candidate dataset against a job description and export a CSV.

This is the submission entry point for the INDIA.RUNS Data & AI Challenge.
Unlike scripts/run_demo.py (which only ranks the bundled synthetic payload),
this reads an arbitrary candidate CSV plus a job-description JSON file, runs the
MeritRank pipeline, and writes the ranked shortlist to CSV. If relevance labels
are supplied it also reports NDCG@10, precision@10, recall@10, and MRR.

Usage:
    python3 scripts/rank_dataset.py \
        --job data/official_job.json \
        --candidates data/official_candidates.csv \
        --out artifacts/ranked_candidates.csv \
        [--labels data/official_labels.csv] \
        [--k 10]

The candidate CSV must follow data/candidate_import_template.csv. The job JSON
must follow the "job" object in data/demo_request.json.
"""

import argparse
import csv
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from talent_ranker.evaluation import ranking_metrics  # noqa: E402
from talent_ranker.server import rank_payload  # noqa: E402
from talent_ranker.store import Store  # noqa: E402


def load_candidates(csv_path: Path) -> list[dict]:
    reader = csv.DictReader(io.StringIO(csv_path.read_text()))
    if not reader.fieldnames or "candidate_id" not in reader.fieldnames:
        raise ValueError(f"{csv_path} must contain a candidate_id column")
    candidates = [Store._candidate_from_row(row) for row in reader]
    if not candidates:
        raise ValueError(f"{csv_path} contains no candidate rows")
    return candidates


def load_labels(csv_path: Path) -> dict[str, int]:
    reader = csv.DictReader(io.StringIO(csv_path.read_text()))
    if not reader.fieldnames or "candidate_id" not in reader.fieldnames or "relevance" not in reader.fieldnames:
        raise ValueError(f"{csv_path} must contain candidate_id and relevance columns")
    return {row["candidate_id"].strip(): int(row["relevance"]) for row in reader if row.get("candidate_id")}


def write_shortlist(shortlist: list[dict], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["rank", "candidate_id", "display_name", "score", "matched_required", "missing_required"])
        for candidate in shortlist:
            writer.writerow([
                candidate["rank"],
                candidate["candidate_id"],
                candidate["display_name"],
                candidate["score"],
                "|".join(candidate["matched_required_skills"]),
                "|".join(candidate["missing_required_skills"]),
            ])


def main() -> None:
    parser = argparse.ArgumentParser(description="Rank a candidate dataset and export a CSV shortlist.")
    parser.add_argument("--job", required=True, type=Path, help="Job description JSON (see data/demo_request.json 'job').")
    parser.add_argument("--candidates", required=True, type=Path, help="Candidate CSV (see data/candidate_import_template.csv).")
    parser.add_argument("--out", default=ROOT / "artifacts" / "ranked_candidates.csv", type=Path, help="Output CSV path.")
    parser.add_argument("--labels", type=Path, help="Optional relevance labels CSV for offline metrics.")
    parser.add_argument("--k", type=int, default=10, help="Cutoff for ranking metrics (default 10).")
    args = parser.parse_args()

    job = json.loads(args.job.read_text())
    candidates = load_candidates(args.candidates)
    result = rank_payload({"job": job, "candidates": candidates})
    shortlist = result["shortlist"]
    write_shortlist(shortlist, args.out)

    print(f"Ranked {result['candidate_count']} candidates for job {result['job_id']}.")
    for candidate in shortlist[: args.k]:
        print(f'{candidate["rank"]:>3}. {candidate["display_name"]:<22} {candidate["score"]:>6.2f}')
    print(f"\nCSV export: {args.out}")

    if args.labels:
        labels = load_labels(args.labels)
        metrics = ranking_metrics(shortlist, labels, k=args.k)
        print(f"\nOffline ranking metrics @ k={args.k}:")
        print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
