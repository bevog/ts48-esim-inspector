# Overall usability improvements

## Problem

First-time and no-hardware users hit friction: there is no bundled sample to click, settings reset every visit, the browser layout is awkward on narrow screens, and Linux/mac users only get Windows `.bat` launchers. The comparison UI also does not steer people toward differences after a run.

## Goals

1. One-click sample walkthrough with no hardware or file picking.
2. Remember common browser GUI choices between visits.
3. Make narrow / mobile browser use workable (setup vs results).
4. Surface differences and copyable detail after a run.
5. Cross-platform start scripts and a single `check-setup` command.

## Non-goals

- Profile editing (separate PR).
- New comparison rules or export formats.
- Hosting the GUI beyond localhost.

## Design

### Bundled demo

- Ship `reference_data/demo_scan.json` (synthetic TS.48-shaped scan; secrets as digests only).
- Shared helper `demo_scan_path()` in `app_service`.
- Browser: empty-state **Try sample profile** → `POST /api/demo` loads the demo and runs the current baseline (default TS.48).
- Desktop: same button next to Run.
- CLI: `python -m src.cli demo` prints the verdict (and optional `-o` reports).

### Browser persistence and focus

- `localStorage` for source mode, interface, depth, baseline kind/variant, differences-only.
- After a result with ≠ / − / +, auto-check **Differences only** (unless the user already toggled it this session).
- Detail drawer: **Copy path** and **Copy hex** when content is present.
- Keyboard: `/` focuses the active filter; Escape closes the drawer (already).

### Narrow layout

- Below ~980px: a **Setup / Results** segmented control; sticky Run bar while Setup is visible.

### Setup helpers

- `start.sh` / `start_web.sh` (bash, same checks as the `.bat` files).
- CLI `check-setup`: readiness summary (PC/SC, pyserial, pySim, TS.48 variants, readers) with next-step hints.

## Success

- Fresh browser open → Try sample → verdict and comparison rows without picking a file.
- Reload keeps interface/baseline choices.
- `check-setup` and `demo` work from CLI; shell scripts start the app on Linux/mac.
