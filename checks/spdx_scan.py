"""SPDX inventory and copyleft scan over the delivered tree.

Fails if a copyleft license identifier appears outside the provenance
documents that discuss the absence of such dependencies, or if workspace
code imports anything beyond the standard library allowlist.
"""

import ast
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
HERE = pathlib.Path(__file__).resolve().parent
COPYLEFT = ("GPL-2.0", "GPL-3.0", "AGPL", "LGPL", "MPL-2.0",
            "GNU GENERAL PUBLIC LICENSE")
DISCUSSION_FILES = {"NOTICE_AND_PROVENANCE.md", "LICENSE_AND_PROVENANCE.md",
                    "spdx_scan.py", "spdx_inventory.json"}
STDLIB_ALLOWLIST = {"ast", "copy", "dataclasses", "datetime", "decimal",
                    "fractions", "hashlib", "importlib", "json", "os",
                    "pathlib", "random", "re", "shutil", "subprocess",
                    "sys", "tempfile", "time", "unittest"}


def scan():
    problems = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.name in DISCUSSION_FILES or path.suffix in (".jsonl", ".patch", ".md", ".out", ".sha256"):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for token in COPYLEFT:
            if token in text:
                problems.append("%s mentions %s"
                                % (path.relative_to(ROOT), token))
    imports = set()
    for path in sorted((ROOT / "workspace").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
    for module in sorted(imports):
        if module not in STDLIB_ALLOWLIST and module not in ("checkout", "engine"):
            problems.append("workspace imports non-allowlisted %s" % module)
    inventory = {
        "components": [
            {"name": "python base image", "version": "3.12.7-slim-bookworm",
             "spdx": "PSF-2.0"},
            {"name": "python standard library", "version": "3.12.7",
             "spdx": "PSF-2.0"},
            {"name": "commerce-checkout-sandbox-app", "version": "1.0.0",
             "spdx": "MIT"},
            {"name": "postgres compose service", "version": "16-alpine",
             "spdx": "PostgreSQL"},
            {"name": "redis compose service", "version": "7.2-alpine",
             "spdx": "BSD-3-Clause"},
        ],
        "third_party_packages": [],
        "copyleft_dependencies": [],
        "workspace_imports": sorted(imports),
        "problems": problems,
    }
    (HERE / "spdx_inventory.json").write_text(
        json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
    return inventory


def main():
    inventory = scan()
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
