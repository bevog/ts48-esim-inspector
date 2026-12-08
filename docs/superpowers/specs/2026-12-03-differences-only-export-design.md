# Differences-only export

Documented in User Manual §8.2. Implementation must match that section.

## Behaviour

- Flag: CLI `--differences-only` on `validate`, `compare`, `batch-validate`; GUI checkbox **Differences only in export**.
- When a comparison exists, export comparison tables/sheets include only rows with marks ≠, −, + or status `secret mismatch`.
- Verdict, reasons, mark counts, applications, secrets list, eUICC and inventory remain complete.
- Inventory-only exports ignore the flag.
- `batch-validate` applies the flag to each per-item report (summary always lists every item).
