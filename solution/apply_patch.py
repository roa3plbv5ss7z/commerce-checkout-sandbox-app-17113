"""Apply a unified diff with the Python standard library only.

The slim solve image carries no external patch tooling, so solution
application must not depend on one. This applier handles the delivered
reference and alternate patches: one or more files, context hunks with
exact context verification, and the no-newline marker. It refuses to
write anything when a hunk does not match the target file.
"""

import pathlib
import re
import sys

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _strip_prefix(path):
    parts = pathlib.PurePosixPath(path).parts
    if parts and parts[0] in ("a", "b"):
        parts = parts[1:]
    return pathlib.Path(*parts)


def parse_patch(text):
    """Return [(target_path, [(old_start, old_lines, new_lines), ...]), ...]."""
    files = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        if not lines[index].startswith("--- "):
            index += 1
            continue
        if index + 1 >= len(lines) or not lines[index + 1].startswith("+++ "):
            raise ValueError("patch header without +++ line at %d" % (index + 1))
        target = _strip_prefix(lines[index + 1][4:].strip())
        index += 2
        hunks = []
        while index < len(lines) and lines[index].startswith("@@ "):
            match = HUNK_RE.match(lines[index])
            if not match:
                raise ValueError("bad hunk header: %r" % lines[index])
            old_start = int(match.group(1))
            old_count = int(match.group(2) or "1")
            new_count = int(match.group(4) or "1")
            index += 1
            old_lines, new_lines = [], []
            while len(old_lines) < old_count or len(new_lines) < new_count:
                if index >= len(lines):
                    raise ValueError("patch ends inside a hunk")
                line = lines[index]
                index += 1
                if line.startswith("\\"):
                    continue
                if line.startswith("+"):
                    new_lines.append(line[1:])
                elif line.startswith("-"):
                    old_lines.append(line[1:])
                elif line.startswith(" ") or line == "":
                    old_lines.append(line[1:])
                    new_lines.append(line[1:])
                else:
                    raise ValueError("bad patch line: %r" % line)
            if len(old_lines) != old_count or len(new_lines) != new_count:
                raise ValueError("hunk line counts do not match its header")
            hunks.append((old_start, old_lines, new_lines))
        if not hunks:
            raise ValueError("patch file %s has no hunks" % target)
        files.append((target, hunks))
    if not files:
        raise ValueError("no file patches found")
    return files


def apply_patch(patch_path, root):
    """Apply patch_path under root; verify every hunk before writing."""
    root = pathlib.Path(root)
    parsed = parse_patch(pathlib.Path(patch_path).read_text(encoding="utf-8"))
    staged = []
    for target, hunks in parsed:
        if target.is_absolute() or ".." in target.parts:
            raise ValueError("unsafe patch target: %s" % target)
        destination = root / target
        original = destination.read_text(encoding="utf-8")
        had_trailing_newline = original.endswith("\n")
        current = original.splitlines()
        offset = 0
        for old_start, old_lines, new_lines in hunks:
            position = (old_start - 1 if old_start else 0) + offset
            if current[position:position + len(old_lines)] != old_lines:
                raise ValueError(
                    "hunk for %s does not match at line %d" % (target, old_start))
            current[position:position + len(old_lines)] = new_lines
            offset += len(new_lines) - len(old_lines)
        text = "\n".join(current)
        if had_trailing_newline:
            text += "\n"
        staged.append((destination, text))
    for destination, text in staged:
        destination.write_text(text, encoding="utf-8")
    return [str(target) for target, _ in parsed]


def main(argv):
    if len(argv) != 2:
        print("usage: apply_patch.py <patch-file>", file=sys.stderr)
        return 2
    root = pathlib.Path.cwd()
    try:
        applied = apply_patch(argv[1], root)
    except (OSError, ValueError) as exc:
        print("patch failed: %s" % exc, file=sys.stderr)
        return 1
    print("applied %s to %s" % (argv[1], ", ".join(applied)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
