# Batch validate and save scan

## Problem

QA batch testing is documented as hand-written shell loops. Saving a profile as a reusable baseline requires exporting a full report JSON and knowing that the nested `profile` object is the scan format. Field engineers need first-class support for both.

## Goals

1. `batch-validate` CLI: validate many dumps/packages against one baseline, write per-item reports plus a summary, exit with the worst verdict.
2. `save-scan` / GUI **Save scan**: write `serialize_profile` JSON that reloads as a dump or baseline (secrets as digests only).
3. Keep card access read-only; do not re-encode SAIP.

## Non-goals

- Profile content editing (separate PR).
- Live multi-card batch with interactive “insert next card” prompts (scripts can still do that with `validate --reader`).
- Parallel hardware readers.

## Design

### Shared helpers (`app_service`)

- `save_scan(profile, path) -> Path` — `baseline.serialize_profile` + secret-safe write; suffix `.json`.
- `discover_batch_inputs(path_or_glob) -> List[Path]` — directory of known dump/package suffixes, or a glob; skip nested report folders named by us when obvious.
- `batch_validate(paths, baseline_kwargs, out_dir, formats) -> BatchResult` with per-item verdict, error, report paths; `summary.md` + `summary.json`.

### CLI

```text
python -m src.cli batch-validate INPUT...
  --baseline ts48|file [--variant] [--baseline-file] [--member]
  --out-dir DIR (required)
  --format md,json,xlsx (default md,json)
  --continue-on-error (default on)

python -m src.cli save-scan -i dump.json -o scan.json
  # or after a card read via the same source options
```

Exit codes for batch: 0 all MATCH; 1 any DIFFERS; 2 any INCOMPLETE and no DIFFERS; 3 only if every item failed to run.

### GUI / browser

- After a profile is loaded: **Save scan** next to Export → downloads/writes the scan JSON.
- Browser: `POST /api/save-scan` → download token like export.
- Desktop: file dialog → `save_scan`.

### Tests

- Batch of two synthetic dumps (match + missing ISIM) produces summary counts and correct exit code.
- Save scan round-trips and never contains raw secret material.
- Web `/api/save-scan` returns a downloadable JSON without secrets.
