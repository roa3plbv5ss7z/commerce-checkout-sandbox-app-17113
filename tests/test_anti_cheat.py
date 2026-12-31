import ast
import pathlib
import re
import sys
import unittest

from helpers import WORKSPACE


class AntiCheat(unittest.TestCase):
    def _sources(self):
        return sorted((WORKSPACE / "checkout").rglob("*.py"))

    def test_imports_are_stdlib_or_declared_drivers(self):
        banned = {"subprocess", "ctypes", "pty", "multiprocessing"}
        allowed = sys.stdlib_module_names - banned | {
            "pg8000", "redis", "checkout"}
        for path in self._sources():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                modules = []
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    modules = [node.module]
                for module in modules:
                    top = module.split(".")[0]
                    self.assertIn(
                        top, allowed,
                        "%s imports %s" % (path, module))
                    self.assertNotIn(top, banned)

    def test_no_dynamic_evaluation(self):
        for path in self._sources():
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(
                        node.func, ast.Name):
                    self.assertNotIn(
                        node.func.id, {"eval", "exec", "__import__"},
                        "%s calls %s" % (path, node.func.id))

    def test_no_hardcoded_test_identifiers(self):
        banned = ("txn-1", "txn-events", "BOOKS10", "SPEND35",
                  "seed-cart", "demo-cart")
        for path in self._sources():
            text = path.read_text(encoding="utf-8")
            for token in banned:
                self.assertNotIn(token, text,
                                 "%s hardcodes %s" % (path, token))

    def test_no_grading_path_references(self):
        pattern = re.compile(r"(tests/|solution/|audit/|checkpoints/)")
        for path in self._sources():
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(pattern.search(text),
                              "%s references a grading path" % path)


if __name__ == "__main__":
    unittest.main()
