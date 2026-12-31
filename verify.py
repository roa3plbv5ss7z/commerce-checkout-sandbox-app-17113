"""Top level offline verification for the checkout task package.

Usage: python3 verify.py offline

Runs the behavior matrix, mutation testing, milestone checkpoint replay,
SPDX scan and checksum manifest verification in order. Exit code 0 only
when every stage passes.
"""

import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent

STAGES = [
    ("matrix", [sys.executable, "-B", "checks/run_matrix.py"]),
    ("mutation", [sys.executable, "-B", "checks/mutation_runner.py"]),
    ("milestones", [sys.executable, "-B", "checks/milestone_replay.py"]),
    ("spdx", [sys.executable, "-B", "checks/spdx_scan.py"]),
    ("checksums", ["sha256sum", "-c", "checks/checksums.sha256"]),
]


def main(argv):
    if len(argv) > 1 and argv[1] != "offline":
        print("usage: python3 verify.py offline")
        return 2
    for name, command in STAGES:
        print("stage %s: %s" % (name, " ".join(command)))
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run(command, cwd=ROOT, env=env)
        if proc.returncode != 0:
            print("stage %s FAILED exit=%d" % (name, proc.returncode))
            return 1
        print("stage %s ok" % name)
    print("verify_ok=true")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
