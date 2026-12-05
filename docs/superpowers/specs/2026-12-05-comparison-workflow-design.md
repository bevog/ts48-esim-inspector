# Comparison workflow on the PIN/ADM stack

## Problem

PIN1/PIN2/ADM protected reads landed on a branch stacked on overall usability, while the comparison workflow extensions (save-scan, batch-validate, differences-only export) lived on a sibling branch. Users need both together: unlock protected files, then compare, save baselines, batch-validate, and export differences only.

## Goals

1. Keep PIN1 / PIN2 / ADM VERIFY for protected reads.
2. Ship comparison workflow tools on the same line of work:
   - **Save scan JSON** / `save-scan`
   - **`batch-validate`**
   - **Differences-only export** (`--differences-only` / GUI checkbox)
3. `save-scan` accepts the same `--pin` / `--pin2` / `--adm` / `--adm-ref` source options as `validate` / `scan`.

## Non-goals

- New comparison marks or verdict rules.
- Live multi-card GUI batch.

## Surfaces

Unchanged from the batch/diffs-only specs, plus PIN/ADM fields from §4.6 on card reads that feed comparison.
