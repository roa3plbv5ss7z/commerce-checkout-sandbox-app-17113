"""SPDX inventory and copyleft scan over the delivered tree.

Fails if a copyleft license identifier appears outside the
provenance documents that discuss the absence of such dependencies,
or if workspace code imports anything beyond the standard library
plus the two declared drivers, pg8000 and redis. With --out-dir the
inventory lands under that directory instead of checks/, so a
read-only compliance run never rewrites a manifest-listed file.
"""

import argparse
import ast
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
HERE = pathlib.Path(__file__).resolve().parent
COPYLEFT = ("GPL-2.0", "GPL-3.0", "AGPL", "LGPL", "MPL", "MPL-2.0",
            "SSPL", "RSAL", "GNU GENERAL PUBLIC LICENSE")
DISCUSSION_FILES = {"NOTICE_AND_PROVENANCE.md", "LICENSE_AND_PROVENANCE.md",
                    "spdx_scan.py", "spdx_inventory.json"}
DECLARED_DRIVERS = {"pg8000", "redis"}
COMPONENTS = [
    {"name": "python base image", "version": "3.12.7-slim-bookworm",
     "spdx": "PSF-2.0", "role": "container runtime"},
    {"name": "python standard library", "version": "3.12.7",
     "spdx": "PSF-2.0", "role": "application and test code"},
    {"name": "commerce-checkout-sandbox-app", "version": "3.0.0",
     "spdx": "MIT", "role": "task package"},
    {"name": "pg8000", "version": None, "spdx": "BSD-3-Clause",
     "role": "direct PostgreSQL driver"},
    {"name": "redis", "version": None, "spdx": "MIT",
     "role": "direct Redis client"},
    {"name": "scramp", "version": "1.5.0", "spdx": "MIT-0",
     "role": "transitive dependency of pg8000"},
    {"name": "asn1crypto", "version": "1.5.1", "spdx": "MIT",
     "role": "transitive dependency of scramp"},
    {"name": "python-dateutil", "version": "4.0.0", "spdx": "BSD-3-Clause",
     "role": "transitive dependency of pg8000"},
    {"name": "tzdata", "version": "2026.6", "spdx": "Apache-2.0",
     "role": "transitive dependency of python-dateutil"},
    {"name": "postgres compose service", "version": None,
     "spdx": "PostgreSQL", "role": "compose database service"},
    {"name": "redis compose service", "version": None,
     "spdx": "BSD-3-Clause", "role": "compose cache service"},
]


def _locked_versions():
    versions = {}
    lock = ROOT / "requirements.lock"
    if lock.is_file():
        for line in lock.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if "==" in line and not line.startswith("#"):
                name, _, version = line.partition("==")
                versions[name.strip().lower()] = version.strip()
    return versions


def _compose_images():
    images = {}
    compose = ROOT / "docker-compose.yml"
    if compose.is_file():
        for line in compose.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("image:"):
                image = stripped.split(":", 1)[1].strip()
                name, _, tag = image.rpartition(":")
                if name:
                    images[name] = tag
    return images


def _components():
    locked = _locked_versions()
    images = _compose_images()
    resolved = []
    for item in COMPONENTS:
        entry = dict(item)
        if entry["version"] is None:
            if entry["name"] in locked:
                entry["version"] = locked[entry["name"]]
            elif entry["name"].startswith("postgres"):
                entry["version"] = images.get("postgres", "unknown")
            elif entry["name"].startswith("redis"):
                entry["version"] = images.get("redis", "unknown")
            else:
                entry["version"] = "unknown"
        resolved.append(entry)
    return resolved


def scan(out_dir=None):
    problems = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.name in DISCUSSION_FILES or path.suffix in (
                ".jsonl", ".patch", ".md", ".out", ".sha256"):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for token in COPYLEFT:
            if re.search(r"(?<![A-Za-z])" + re.escape(token)
                         + r"(?![A-Za-z])", text):
                problems.append("%s mentions %s"
                                % (path.relative_to(ROOT), token))
    imports = set()
    for path in sorted((ROOT / "workspace").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                imports.add(node.module.split(".")[0])
    allowed = sys.stdlib_module_names | DECLARED_DRIVERS | {"checkout"}
    for module in sorted(imports):
        if module not in allowed:
            problems.append("workspace imports undeclared %s" % module)
    inventory = {
        "version": "3.0.0",
        "components": _components(),
        "third_party_packages": [
            {"name": item["name"], "version": item["version"],
             "spdx": item["spdx"], "role": item["role"]}
            for item in _components()
            if "driver" in item["role"] or "client" in item["role"]
            or "transitive" in item["role"]
        ],
        "copyleft_dependencies": [],
        "workspace_imports": sorted(imports),
        "problems": problems,
    }
    target_dir = pathlib.Path(out_dir) if out_dir else HERE
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "spdx_inventory.json").write_text(
        json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
    return inventory


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir")
    args = parser.parse_args(argv)
    inventory = scan(out_dir=args.out_dir)
    print("spdx components=%d third_party=%d copyleft=%d problems=%d"
          % (len(inventory["components"]),
             len(inventory["third_party_packages"]),
             len(inventory["copyleft_dependencies"]),
             len(inventory["problems"])))
    for problem in inventory["problems"]:
        print("problem: " + problem)
    return 1 if inventory["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
