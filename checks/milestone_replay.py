"""Replay M1 to M4 checkpoints against the reference solution.

Each milestone runs its round test file plus the invariant and
anti-cheat files in a fresh sandbox. Records are deterministic.
With --out-dir, checkpoint records and the summary land under that
directory instead of the delivered tree, so a checkpoint verify
script can run without rewriting manifest-listed files. With
--milestone, only that milestone replays.
"""

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from harness import ROOT, run_variant

MILESTONES = [
    ("m1", "test_round1.py", []),
    ("m2", "test_round2.py", ["m1"]),
    ("m3", "test_round3.py", ["m2"]),
    ("m4", "test_round4.py", ["m3"]),
]
SHARED = ["test_invariants.py", "test_anti_cheat.py"]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--milestone", choices=[item[0] for item in MILESTONES])
    parser.add_argument("--out-dir")
    args = parser.parse_args(argv)
    out_root = pathlib.Path(args.out_dir) if args.out_dir else ROOT
    selected = [item for item in MILESTONES
                if args.milestone is None or item[0] == args.milestone]
    records = []
    all_ok = True
    for milestone_id, pattern, depends_on in selected:
        result = run_variant(patch_name="reference.patch", pattern=pattern)
        shared_results = [
            run_variant(patch_name="reference.patch", pattern=shared)
            for shared in SHARED
        ]
        passed = result["exit_code"] == 0 and all(
            item["exit_code"] == 0 for item in shared_results)
        all_ok = all_ok and passed
        record = {
            "milestone_id": milestone_id,
            "depends_on": depends_on,
            "test_file": pattern,
            "tests_run": result["tests_run"],
            "exit_code": result["exit_code"],
            "shared_checks": [
                {"test_file": shared, "tests_run": item["tests_run"],
                 "exit_code": item["exit_code"]}
                for shared, item in zip(SHARED, shared_results)
            ],
            "passed": passed,
        }
        checkpoint_dir = out_root / "checkpoints" / milestone_id
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        (checkpoint_dir / "checkpoint.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8")
        records.append(record)
        print("%s tests=%d exit=%d passed=%s"
              % (milestone_id, result["tests_run"], result["exit_code"],
                 passed))
    report = {"milestones": records, "all_passed": all_ok}
    report_path = out_root / "checks" / "milestones_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n",
                           encoding="utf-8")
    print("milestones_ok=%s" % str(all_ok).lower())
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
