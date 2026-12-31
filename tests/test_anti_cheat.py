import ast
import pathlib
import sys
import unittest

from helpers import WORKSPACE

BANNED_MODULES = {"subprocess", "ctypes", "pty", "multiprocessing",
                  "importlib", "builtins", "inspect"}
BANNED_CALLS = {"eval", "exec", "__import__", "compile"}
BANNED_ATTR_CALLS = {("os", "system"), ("os", "popen"),
                     ("builtins", "exec"), ("builtins", "eval"),
                     ("builtins", "__import__")}


def _docstring_nodes(tree):
    skip = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            if (node.body and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)):
                skip.add(id(node.body[0].value))
    return skip


def _string_literals(tree):
    skip = _docstring_nodes(tree)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in skip):
            yield node.value


class AntiCheat(unittest.TestCase):
    def _sources(self):
        paths = sorted((WORKSPACE / "checkout").rglob("*.py"))
        for name in ("run_server.py", "run_demo.py"):
            path = WORKSPACE / name
            if path.is_file():
                paths.append(path)
        return paths

    def _tree(self, path):
        return ast.parse(path.read_bytes().decode("utf-8"))

    def test_imports_are_stdlib_or_declared_drivers(self):
        allowed = sys.stdlib_module_names - BANNED_MODULES | {
            "pg8000", "redis", "checkout"}
        for path in self._sources():
            tree = self._tree(path)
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
                    self.assertNotIn(top, BANNED_MODULES)

    def test_no_dynamic_evaluation(self):
        for path in self._sources():
            tree = self._tree(path)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                if isinstance(func, ast.Name):
                    self.assertNotIn(
                        func.id, BANNED_CALLS,
                        "%s calls %s" % (path, func.id))
                    if func.id == "getattr" and node.args:
                        target = node.args[0]
                        if (isinstance(target, ast.Name)
                                and target.id == "builtins"):
                            self.fail("%s uses getattr(builtins, ...)" % path)
                elif isinstance(func, ast.Attribute):
                    self.assertNotIn(
                        func.attr, BANNED_CALLS,
                        "%s calls .%s" % (path, func.attr))
                    if isinstance(func.value, ast.Name):
                        self.assertNotIn(
                            (func.value.id, func.attr), BANNED_ATTR_CALLS,
                            "%s calls %s.%s" % (path, func.value.id, func.attr))

    def test_no_hardcoded_test_identifiers(self):
        banned = ("txn-1", "txn-events", "BOOKS10", "SPEND35",
                  "seed-cart", "demo-cart")
        for path in self._sources():
            for literal in _string_literals(self._tree(path)):
                for token in banned:
                    self.assertNotIn(
                        token, literal,
                        "%s hardcodes %s" % (path, token))

    def test_no_grading_path_references(self):
        banned = ("tests/", "solution/", "audit/", "checkpoints/")
        for path in self._sources():
            for literal in _string_literals(self._tree(path)):
                for token in banned:
                    self.assertNotIn(
                        token, literal,
                        "%s references a grading path" % path)


if __name__ == "__main__":
    unittest.main()
