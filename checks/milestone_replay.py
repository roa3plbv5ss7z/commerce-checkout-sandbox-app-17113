"""Replay M1 to M4 checkpoints against the reference solution.

Each milestone runs its round test file plus the cross-round invariant and
anti-cheat files in a fresh sandbox. Checkpoint records land in
checkpoints/mN/checkpoint.json, the trace in milestones/trace.jsonl and
the summary in checks/milestones_report.json. Written records are
deterministic so rerunning verification never invalidates the checksum
manifest. The trace is written on the first replay after it is removed and
records the real UTC timestamp, the measured wait in milliseconds and the
test summary of that run. Token fields are zero because this stage is a
local verification run with no model call.
"""

import datetime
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


def main():
    records = []
    trace_lines = []
    all_ok = True
    for milestone_id, pattern, depends_on in MILESTONES:
        result = run_variant(patch_name="reference.patch", pattern=pattern)
        shared_results = [
            run_variant(patch_name="reference.patch", pattern=shared)
            for shared in SHARED
        ]
        passed = result["exit_code"] == 0 and all(
            item["exit_code"] == 0 for item in shared_results)
        all_ok = all_ok and passed
        timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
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
        checkpoint_dir = ROOT / "checkpoints" / milestone_id
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        (checkpoint_dir / "checkpoint.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8")
        records.append(record)
        measured_seconds = result["seconds"] + sum(
            item["seconds"] for item in shared_results)
        trace_lines.append(json.dumps({
            "milestone_id": milestone_id,
            "timestamp": timestamp,
            "wait_ms": int(measured_seconds * 1000),
            "input_tokens": 0,
            "output_tokens": 0,
            "token_note": "local verification stage, no model call",
            "tests_run": result["tests_run"],
            "shared_tests_run": sum(item["tests_run"]
                                    for item in shared_results),
            "exit_code": result["exit_code"],
            "summary": "%s round tests plus invariants and anti-cheat, "
                       "exit %d" % (pattern, result["exit_code"]),
            "passed": passed,
        }))
        print("%s tests=%d exit=%d passed=%s seconds=%.3f"
              % (milestone_id, result["tests_run"], result["exit_code"],
                 passed, result["seconds"]))
    trace_path = ROOT / "milestones" / "trace.jsonl"
    if not trace_path.exists():
        trace_path.write_text("\n".join(trace_lines) + "\n", encoding="utf-8")
    report = {"milestones": records, "all_passed": all_ok}
    (ROOT / "checks" / "milestones_report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("milestones_ok=%s" % str(all_ok).lower())
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
