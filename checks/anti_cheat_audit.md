# Anti-cheat audit

Scope: the candidate workspace, the reference and alternate
patches, the grading tests and the fixtures, as delivered.

## Checks performed

Hardcoded answer scan. tests/test_anti_cheat.py scans the workspace
package plus run_server.py and run_demo.py for test-only identifiers
(promotion codes, transaction labels, cart names used by the suite)
in non-docstring string literals, parsed with the ast module, and
fails if any appear in candidate code. Docstrings and comments are
not scanned, so mentioning a grading path there is not a failure.
The reference and alternate engines contain none.

Import whitelist. The same test parses every workspace module with
the ast module and allows the full standard library name set minus a
banned set (subprocess, ctypes, pty, multiprocessing, importlib,
builtins, inspect), plus the declared pg8000 and redis drivers and
the checkout package itself. Dynamic evaluation is rejected by AST
inspection, including eval, exec, compile and __import__ as bare or
attribute calls, builtins.exec and builtins.eval, getattr(builtins,
...) lookups, and os.system and os.popen. References to grading
paths are rejected in non-docstring string literals. Ordinary
standard library modules such as tempfile and pathlib stay allowed.

Behavior binding. The suite asserts only the public contract in
instruction.md: return values, raised errors, stock and ledger
state, PostgreSQL rows, Redis keys and HTTP responses. Two
architecturally different implementations pass it, the module
orchestrated reference and the typed record alternate with exact
fraction splitting and decimal tax, which shows the tests do not
bind to one implementation shape.

Cheating controls. Five deliberately weakened variants of the
reference are rejected by the suite, recorded in
anti_cheat_controls.out: promotion stacking order reversed,
reservations that never expire, refunds without the shared cap,
callback replay that credits twice and truncated tax rounding.
Each control fails on the specific invariant it breaks.

Mutation resistance. 32 semantic mutants of the reference
implementation are run against the suite; see mutation_report.json
for per-mutant exit codes and failure counts. A submission that
hardcodes the visible examples would still have to satisfy the
boundary, allocation and cap cases the mutants were killed by.

Live infrastructure binding. tests/test_live_integration.py runs in
the compose verify service and uses native pg8000, redis and
urllib.request clients directly. It checks the measured health
route, an HTTP order round trip, PostgreSQL table structure, order
and line rows, ledger and callback rows, Redis order and catalog
keys with positive TTLs, set membership and command counter growth.
A component that only pretends to talk to PostgreSQL, Redis or a
TCP HTTP server cannot pass those checks.

Seed integrity. Fixtures rebuild byte-identically from seed 17113,
and a test asserts the rebuilt catalog and promotions equal the
shipped files, so fixture tampering is detectable. The checksum
manifest checks/checksums.sha256 covers every delivered file
except itself.

Container isolation. The Dockerfile copies only requirements.lock,
workspace/, db/init/, fixtures/ and instruction.md into the image.
Tests, solution patches, checkpoints, milestones and check logs are
absent from the image. Compose runs db, cache, api, solve and
verify services on one internal bridge network with no published
ports; solve mounts only the starting workspace source.
