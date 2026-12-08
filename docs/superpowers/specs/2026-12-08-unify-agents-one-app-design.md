# Unify two agent paths into one app

## Goal

Merge the parallel agent stacks into a single product surface:

- **45e2**: PIN/ADM reads, comparison workflow, offline profile edit, export diff marking
- **cd6c**: packaging/CI, path resolution for checkout vs installed package, Using/help menu, inspect/find/self-test tools

## One app

- Shared service layer (`app_service`) exposes both eSIM workflow APIs and tool APIs
- Browser GUI is the primary launcher (`./start.sh` / `start.bat`); desktop GUI remains optional (`start_desktop.*`)
- Bundled data (reference, demo scan, User Manual) resolves through `src/paths.py` for both source and installed layouts

## Non-goals

- Card writes remain forbidden
- Secrets are never logged or exported
