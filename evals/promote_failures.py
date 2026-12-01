"""Turn real failed / low-scoring jobs into candidate golden cases.

Usage (needs the Aurora Data API env vars from .env):
    python promote_failures.py --limit 50 > datasets/candidates.jsonl
A human reviews candidates, fills in must_include_any / must_not, then appends them
to reporter_golden.jsonl. Nothing is added to the golden set automatically.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend" / "database"))

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
USER_ID = re.compile(r"user_[A-Za-z0-9]+")


def redact(obj):
    s = json.dumps(obj)
    s = EMAIL.sub("<email>", s)
    s = USER_ID.sub("<user>", s)
    return json.loads(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=50)
    args = ap.parse_args()
    from src import Database  # noqa

    db = Database()
    for job in db.jobs.find_all(limit=args.limit):
        if job.get("status") != "failed":
            continue
        print(json.dumps({
            "id": f"prod-{str(job['id'])[:8]}",
            "tags": ["from-incident"],
            "source": f"production failed job; error: {str(job.get('error_message'))[:200]}",
            "request": redact(job.get("request_payload")),
            "must_include_any": [],
            "must_not": [],
        }))


if __name__ == "__main__":
    main()
