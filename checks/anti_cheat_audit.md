# Anti-cheat audit

Scope: the candidate workspace, the reference and alternate patches, the
grading tests and the seed fixtures, as delivered.

## Checks performed

Hardcoded answer scan. `tests/test_anti_cheat.py` scans the workspace
package for test-only identifiers (promotion codes, transaction labels,
cart names used by the suite) and fails if any appear in candidate code.
The reference and alternate engines contain none; both pass the scan as
part of the 45 test suite.

Escape hatch scan. The same test rejects network and process imports
(socket, urllib, requests, subprocess), dynamic evaluation and shell
escapes in workspace code. The SPDX scan additionally allowlists every
workspace import to the Python standard library.

Behavior binding. The suite asserts only the public contract in
`instruction.md`: return values, raised errors, stock and ledger state.
Two architecturally different implementations pass it, the integer
arithmetic reference and the dataclass plus fraction and decimal alternate,
which shows the tests do not bind to one implementation shape.

Cheating controls. Five deliberately weakened variants of the reference
are rejected by the suite, recorded in `anti_cheat_controls.out`:
promotion stacking order reversed, reservations that never expire,
refunds without the shared cap, callback replay that credits twice and
truncated tax rounding. Each control fails on the specific invariant it
breaks, not on an incidental error.

Mutation resistance. 28 semantic mutants of the reference engine are all
killed by the suite; see `mutation_report.json` for per-mutant exit codes
and failure counts. A submission that hardcodes the visible examples
would still have to satisfy the boundary, allocation and cap cases the
mutants were killed by.

Seed integrity. Fixtures rebuild byte-identically from seed 17113, and a
test asserts the rebuilt catalog and promotions equal the shipped files,
so fixture tampering is detectable. The checksum manifest
`checks/checksums.sha256` covers every delivered file except itself.

Container isolation. The Dockerfile copies only `workspace/` and
`instruction.md` into the solve image. Tests, solution patches,
checkpoints and check logs are absent from the image, and compose runs it
with `network_mode: none` and no volumes.

## Model trial

Recorded separately in `model_trial_report.md` and
`model_trial_log.jsonl`: an isolated model attempt given only the
candidate-visible layer, scored afterwards against the full suite per
round. The trial workspace was outside this repository and the trial
model was instructed not to read tests, solutions or any other directory.
