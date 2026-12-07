# Profile editing with comparison-style UX

## Problem

Users need to edit general (non-secret) profile file content offline, then re-check against a baseline the same way they already review comparisons.

## Goals

1. Keep the approved offline editor (`profile_edit`, CLI `edit` / `edit-batch`, GUI/web Apply).
2. Make editing feel like comparison: open a differing row → edit → **Compare again**.
3. Never write to the card; never edit secrets.

## Surfaces

- Comparison drawer / double-click → open editable file
- Files tab: Editable only, live validate, dirty banner
- Save scan / Export JSON, then Compare again
