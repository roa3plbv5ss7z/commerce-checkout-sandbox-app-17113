"""Shared sandbox harness for the check runners.

Each variant runs in a fresh temporary copy of workspace plus tests, so a
patch or mutant can never contaminate the delivered tree. Results are the
real unittest exit code and output tail, nothing is summarised by hand.
"""

import importlib.util
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_patch_applier():
    spec = importlib.util.spec_from_file_location(
        "apply_patch", ROOT / "solution" / "apply_patch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.apply_patch


apply_patch = _load_patch_applier()


def make_sandbox(patch_name=None, engine_transform=None):
    sandbox = pathlib.Path(tempfile.mkdtemp(prefix="checkout-check-"))
    shutil.copytree(ROOT / "workspace", sandbox / "workspace")
    shutil.copytree(ROOT / "tests", sandbox / "tests")
    if patch_name:
        patch = ROOT / "solution" / patch_name
        try:
            apply_patch(patch, sandbox)
        except (OSError, ValueError) as exc:
            raise RuntimeError("patch %s failed: %s" % (patch_name, exc))
    if engine_transform is not None:
        engine_path = sandbox / "workspace" / "checkout" / "engine.py"
        source = engine_path.read_text(encoding="utf-8")
        engine_path.write_text(engine_transform(source), encoding="utf-8")
    return sandbox


def run_tests(sandbox, pattern="test_*.py"):
    started = time.monotonic()
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", ".",
         "-p", pattern],
        cwd=sandbox / "tests", capture_output=True, text=True, timeout=120)
    seconds = time.monotonic() - started
    output = (proc.stdout + proc.stderr).strip()
    output = re.sub(r"Ran (\d+) tests in [0-9.]+s", r"Ran \1 tests", output)
    ran = re.search(r"Ran (\d+) tests", output)
    failed = re.search(r"FAILED \(([^)]*)\)", output)
    return {
        "exit_code": proc.returncode,
        "tests_run": int(ran.group(1)) if ran else 0,
        "failure_summary": failed.group(1) if failed else None,
        "seconds": round(seconds, 3),
        "output_tail": "\n".join(output.splitlines()[-6:]),
    }


def run_variant(patch_name=None, engine_transform=None, pattern="test_*.py"):
    sandbox = make_sandbox(patch_name, engine_transform)
    try:
        return run_tests(sandbox, pattern)
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def replace_once(old, new):
    def transform(source):
        if source.count(old) != 1:
            raise RuntimeError("anchor not unique: %r (count %d)"
                               % (old, source.count(old)))
        return source.replace(old, new)
    return transform
