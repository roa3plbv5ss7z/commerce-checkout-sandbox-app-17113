# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gemini-4-carbon-low` via Google Gemini API in an isolated read-only clean-room session with zero filesystem/shell tool calls) on a physically isolated clean-room workspace containing only the starter source tree and `instruction.md`. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_m1 | gemini-4-carbon-low | 19918 / 1213 | 14.902 s | edited 1 file(s) |
| 2 | blind_model_attempt_m2 | gemini-4-carbon-low | 17939 / 3098 | 25.58 s | edited 3 file(s) |
| 3 | blind_model_attempt_m3 | gemini-4-carbon-low | 18139 / 16378 | 140.847 s | edited 1 file(s) |
| 4 | blind_model_attempt_m4 | gemini-4-carbon-low | 22309 / 608 | 10.107 s | edited 1 file(s) |
| 5 | blind_model_live_grading | gemini-4-carbon-low (cumulative clean-room diff) | 0 / 0 | 40.618 s | exit 1; Ran 48 tests in 0.425s / FAILED (failures=13, errors=26) |

## Calibration Summary

- Total API-metered tokens consumed: `78305` input tokens, `21297` output tokens.
- Distinct files modified autonomously by the blind model: `6` (`workspace/checkout/event_log.py, workspace/checkout/inventory_reservation.py, workspace/checkout/money_allocation.py, workspace/checkout/pricing_promotions.py, workspace/checkout/refund_engine.py, workspace/checkout/shipping_policy.py`).
- Complete unified diff preserved in `checks/model_trial_diff.patch` (`20875` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; Ran 48 tests in 0.425s | FAILED (failures=13, errors=26)`).
