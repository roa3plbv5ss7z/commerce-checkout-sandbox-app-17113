"""Shared sandbox harness for the check runners.

Each variant runs in a fresh temporary copy of workspace, tests,
fixtures and db, so a patch or mutant can never contaminate the
delivered tree. Live infrastructure variables are stripped so the
offline matrix stays offline even on a host with compose running.
Results are the real unittest exit code and output tail.
"""

import importlib.util
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIVE_ENV_KEYS = (
    "PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD",
    "REDIS_HOST", "REDIS_PORT", "REDIS_DB", "CACHE_HOST", "CACHE_PORT",
    "API_BASE_URL", "REQUIRE_LIVE_INFRA",
)


def _load_patch_applier():
    spec = importlib.util.spec_from_file_location(
        "apply_patch", ROOT / "solution" / "apply_patch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.apply_patch


apply_patch = _load_patch_applier()


def make_sandbox(patch_name=None, engine_transform=None):
    sandbox = pathlib.Path(tempfile.mkdtemp(prefix="checkout-check-"))
    for name in ("workspace", "tests", "fixtures", "db"):
        shutil.copytree(ROOT / name, sandbox / name)
    if patch_name:
        patch = ROOT / "solution" / patch_name
        try:
            apply_patch(patch, sandbox)
        except (OSError, ValueError) as exc:
            raise RuntimeError("patch %s failed: %s" % (patch_name, exc))
    if engine_transform is not None:
        engine_transform(sandbox)
    return sandbox


def run_tests(sandbox, pattern="test_*.py"):
    env = dict(os.environ)
    for key in LIVE_ENV_KEYS:
        env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    started = time.monotonic()
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", ".",
         "-p", pattern],
        cwd=sandbox / "tests", capture_output=True, text=True,
        timeout=120, env=env)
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


def replace_in_file(relative_path, old, new):
    def transform(sandbox):
        path = sandbox / relative_path
        source = path.read_text(encoding="utf-8")
        if source.count(old) != 1:
            raise RuntimeError("anchor not unique in %s: %r (count %d)"
                               % (relative_path, old, source.count(old)))
        path.write_text(source.replace(old, new), encoding="utf-8")
    return transform


def replace_once(old, new):
    return replace_in_file("workspace/checkout/engine.py", old, new)
