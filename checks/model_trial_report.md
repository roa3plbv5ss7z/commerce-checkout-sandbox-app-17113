# Isolated model trial

One strong model attempt was run before delivery against the
candidate-visible layer only: `instruction.md` plus the baseline
`workspace/`, copied to an isolated directory outside this repository.
The trial model was instructed not to read the tests, the solution
patches or any other directory, and to write its own sanity checks. It
edited only the engine file in its sandbox. Scoring happened afterwards,
by copying the grading suite next to the trial workspace and running it
unchanged.

Timing: the trial started at 2026-12-29T14:56:09Z and reported completion
at 2026-12-29T14:57:43Z, 94 seconds wall clock including its own sanity
suite. Token counts were not reported by the trial runtime and are
recorded as null in `model_trial_log.jsonl` rather than estimated.

## Score by round

Round 1 pricing: 9 of 9 tests passed.
Round 2 promotions and reservations: 12 of 12 tests passed.
Round 3 split shipment and refunds: 6 of 7 tests passed.
Round 4 protection and callbacks: 7 of 8 tests passed.
Cross-round invariants: 5 of 6 tests passed.
Anti-cheat checks: 3 of 3 tests passed.
Total: 42 of 45 tests passed.

## What the trial exposed

All three failures were naming choices the instruction had not pinned,
not money or state errors. The trial refund result used different key
names than the suite reads, its callback result omitted the
`credited_cents` field, and its event kinds were short forms instead of
the names the invariant test expects. Every amount, cap, expiry boundary
and allocation the trial computed matched the suite, including cumulative
refund rounding and the shared refund and protection cap.

Calibration applied before delivery: `instruction.md` now pins the refund
return keys, the callback return fields and the full event kind list, so
a candidate is graded on the maintenance logic rather than on guessing
field names. No grading assertion was weakened and the trial was not
rerun after the clarification; the 42 of 45 score above is the as-run
result against the pre-clarification instruction.

## Difficulty reading

A strong model with only the instruction solved the coupled logic in
about a minute and a half of wall clock in this trial setting, which
says the specification is complete and the invariants are learnable from
the text. The remaining grading risk for weaker attempts sits where the
mutants were killed: stacking order, allocation remainders, expiry
boundaries, cumulative rounding and the shared cap. That is the intended
difficulty profile for a sustained maintenance task whose rounds are
meant to be attempted sequentially with checkpoint feedback, not in one
sitting.
