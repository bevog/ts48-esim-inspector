# Design: Offline profile content editor (v1)

**Date:** 2026-11-30  
**Status:** Approved for implementation planning (user approved Approach 1 and this design)  
**Related product:** TS.48 eSIM Profile Inspector

---

## 1. Problem

Users need to change file content inside eSIM profiles that contain hundreds or thousands of elementary files, and to apply the same content changes across many saved profiles on disk. Today the app can read, compare, and export profiles, but cannot edit content.

## 2. Goals

- Edit **hex / record content** of **existing** files in a loaded `ProfileData`.
- Make large file lists workable (filter/search; select → edit → apply).
- Expose the same capability in **desktop GUI**, **browser GUI**, and **CLI**.
- Support **batch** application of a patch JSON to many profile JSON files.
- Keep the **card session read-only** (no UPDATE APDUs).
- Keep **secrets** uneditable and unexported (existing redaction rules).

## 3. Non-goals (v1)

- Writing content to a physical card / modem / SPI bridge.
- Adding or deleting files in the profile tree.
- Changing structure independently of content (e.g. transparent → linear) as a free-form edit.
- Re-encoding SAIP `.der` / `.zip` packages (decode → edit → **save JSON** only).
- Editing sensitive keys (Ki, OPc, ADM, PIN/PUK material, activation codes, EF_Keys, etc.).
- Spreadsheet CSV round-trip (deferred).
- Undo stack beyond “reload file” / discard dirty profile (nice-to-have later).

## 4. Decisions locked in brainstorming

| Decision | Choice |
|---|---|
| Card vs offline | Offline only |
| Scope of “both” | Single-profile editor first, then batch |
| Edit types in v1 | Content hex / records only |
| Surfaces | GUI + CLI sharing one API |
| Architecture approach | Patch file + shared editor core |

## 5. Core design

### 5.1 Module

Add `src/profile_edit.py` (or equivalent helpers used by `app_service.py`) with:

```text
set_file_content(profile, key, *, content_hex=None, records_hex=None) -> None
apply_patch(profile, patch) -> list[EditResult]
load_patch(path) -> patch dict
```

`app_service` exposes thin wrappers so GUI / web / CLI do not reimplement rules.

### 5.2 `set_file_content` rules

1. Resolve `key` via `profile.files` (canonical path, e.g. `ADF.USIM/6F3E`).
2. If missing → error.
3. If `sensitive` or `is_sensitive_key(key)` → error (never accept new secret bytes).
4. Normalize hex: strip whitespace/colons; uppercase; even length; hex digits only.
5. **Transparent** (and binary-like): require `content_hex`; set `content_hex`; set `length` from byte length; clear or sync `records_hex` if previously present only as joined content.
6. **Linear fixed / cyclic**: prefer `records_hex` (list of equal-length hex strings). If only `content_hex` is supplied and `record_size` is known, split into records. Update `num_records` and `length` consistently. If `record_size` is set, each record’s byte length must match it.
7. **BER-TLV / DF / unknown without content**: refuse content edit with a clear error (v1), unless the record already has editable `content_hex` and is not sensitive.
8. Set `read_status` to `ok` if it was a successful content-bearing file; do not invent FCP.
9. Mark profile dirty: e.g. `profile.warnings` note or `profile.edited = True` / `source_type` suffix — exact field chosen in implementation, but GUI must detect dirty state.
10. Do not touch the card transport layer.

### 5.3 Patch format

```json
{
  "format": "esim-profile-inspector/edits/1",
  "edits": [
    { "key": "ADF.USIM/6F3E", "content_hex": "FFFF" },
    { "key": "ADF.USIM/6FC5", "records_hex": ["FF…", "FF…"] }
  ]
}
```

- `apply_patch` applies edits in order.
- Per-edit result: `{key, ok, error?}`.
- `edit-batch` v1: for each input profile, apply the full patch; if any edit fails, skip writing that profile and count it as failed; continue with the next input. Process exit code is non-zero if any profile failed. No in-place overwrite of inputs (`--out-dir` required).

### 5.4 Persistence

- Save via existing `serialize_profile` → JSON (`format: esim-profile-inspector/1`).
- Sensitive files remain digest-only in exports.
- Loading edited JSON uses existing dump/saved-scan path.

## 6. GUI (desktop)

**Files tab**

- Keep filter text box (primary navigation for thousands of rows).
- When a non-secret file is selected, show an editable content area:
  - Transparent: single hex text field.
  - Record files: one record per line (or numbered list).
- Buttons: **Apply edit**, **Save JSON** (asks path), existing **Compare again**.
- When profile is dirty, show a short banner: offline edit — not written to the card.
- Secret selection: detail stays redacted; Apply disabled with explanation.

## 7. Browser GUI

- Mirror desktop behaviour.
- New API e.g. `POST /api/file/edit` with `{key, content_hex?, records_hex?}` against the in-memory profile.
- `POST /api/export` JSON already saves; ensure edited profile is what gets exported.
- Same Host / header CSRF protections as existing mutating routes.

## 8. CLI

```text
python -m src.cli edit --input scan.json --key ADF.USIM/6F3E --hex FFFF -o out.json
python -m src.cli edit --input scan.json --patch edits.json -o out.json
python -m src.cli edit-batch --dir ./profiles --glob "*.json" --patch edits.json --out-dir ./out
```

- `edit` also accepts `--input` that is a SAIP/dump the loader already supports; output is always JSON profile.
- Exit codes: `0` success; non-zero on load/edit/save failure (reuse style of existing CLI: prefer simple 1 for failure unless fitting existing codes cleanly).

## 9. Testing

Deterministic unit tests (no hardware):

- Transparent content update round-trip through serialize/load.
- Record file update with matching `record_size`.
- Refuse sensitive key.
- Refuse unknown key.
- Invalid hex rejected.
- `apply_patch` reports per-key failures.
- CLI `edit` smoke via existing cli test patterns.

## 10. Documentation

- Short section in User Manual + QUICKSTART pointer: offline edit, patch format, batch command.
- Explicit reminder: does not write to the card; secrets cannot be edited.

## 11. Implementation order

1. `profile_edit` core + tests.
2. `app_service` wrappers + CLI `edit` / `edit-batch`.
3. Desktop GUI Files-tab editor.
4. Browser API + UI.
5. Docs.

## 12. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Accidental secret write | Hard refuse sensitive keys; tests |
| Hex length mismatch vs card FCP | v1 updates `length` from content; comparison will show size diffs vs baseline — acceptable |
| Users expect `.der` rewrite | Docs + CLI message: output is JSON |
| Batch overwrites | `edit-batch` writes to `--out-dir`, does not overwrite inputs by default |

---

## Approval

- Approach 1 (patch + shared core): approved by user  
- Design sections above: approved by user (`yes`, 2026-11-30)  
- Next: user reviews this written spec file, then implementation plan via writing-plans skill  
