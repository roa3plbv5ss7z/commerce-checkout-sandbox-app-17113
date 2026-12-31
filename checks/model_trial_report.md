# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_m1 | gpt-6.3-astra | 20300 / 2539 | 55.652 s | edited 1 file(s) |
| 2 | blind_model_attempt_m2 | gpt-6.3-astra | 19259 / 2202 | 48.081 s | edited 2 file(s) |
| 3 | blind_model_attempt_m3 | gpt-6.3-astra | 18536 / 870 | 21.813 s | edited 1 file(s) |
| 4 | blind_model_attempt_m4 | gpt-6.3-astra | 20593 / 67 | 6.073 s | edited 0 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 36.926 s | exit 1; #15 resolving provenance for metadata file / #15 DONE 0.0s |

## Calibration Summary

- Total API-metered tokens consumed: `78688` input tokens, `5678` output tokens.
- Distinct files modified autonomously by the blind model: `4` (`workspace/checkout/engine.py, workspace/checkout/inventory_reservation.py, workspace/checkout/pricing_promotions.py, workspace/checkout/refund_engine.py`).
- Complete unified diff preserved in `checks/model_trial_diff.patch` (`6471` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; #15 resolving provenance for metadata file | #15 DONE 0.0s`).
