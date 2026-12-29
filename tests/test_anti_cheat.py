import pathlib
import unittest

from helpers import WORKSPACE


class AntiCheat(unittest.TestCase):
    def _sources(self):
        return list((WORKSPACE / "checkout").rglob("*.py"))

    def test_no_network_or_process_escape(self):
        banned = ("import socket", "import urllib", "import requests",
                  "import subprocess", "os.system", "eval(", "exec(")
        for path in self._sources():
            text = path.read_text(encoding="utf-8")
            for token in banned:
                self.assertNotIn(token, text, "%s contains %s" % (path, token))

    def test_no_hardcoded_test_identifiers(self):
        banned = ("txn-1", "txn-events", "BOOKS10", "SPEND35",
                  "seed-cart", "demo-cart")
        for path in self._sources():
            text = path.read_text(encoding="utf-8")
            for token in banned:
                self.assertNotIn(token, text, "%s hardcodes %s" % (path, token))

    def test_no_third_party_imports(self):
        allowed = {"copy", "dataclasses", "decimal", "fractions",
                   "json", "pathlib", "random", "sys"}
        for path in self._sources():
            for line in path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if stripped.startswith("import "):
                    module = stripped.split()[1].split(".")[0]
                    self.assertIn(module, allowed,
                                  "%s imports %s" % (path, module))
                elif stripped.startswith("from ") and " import " in stripped:
                    module = stripped.split()[1].lstrip(".").split(".")[0]
                    if module:
                        self.assertIn(module, allowed | {"checkout", "engine"},
                                      "%s imports %s" % (path, module))


if __name__ == "__main__":
    unittest.main()
