# Offline Profile Content Editor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Offline hex/record editing of existing profile files via shared API, CLI, desktop GUI, and browser GUI — card remains read-only; secrets uneditable.

**Architecture:** New `src/profile_edit.py` owns validation and mutation of `ProfileData` file records. `app_service` wraps it; CLI adds `edit` / `edit-batch`; GUI/web call the same helpers and save via `serialize_profile`.

**Tech Stack:** Python 3.9+, existing pytest suite, click CLI, tkinter GUI, local webapp.

**Spec:** `docs/superpowers/specs/2026-11-30-profile-content-editor-design.md`

## File map

| File | Responsibility |
|---|---|
| `src/profile_edit.py` | `normalize_hex`, `set_file_content`, `apply_patch`, `load_patch`, dirty flag |
| `src/app_service.py` | Thin wrappers + `save_profile_json` |
| `src/cli.py` | `edit`, `edit-batch` |
| `src/gui.py` | Files-tab editor UI |
| `src/webapp.py` + `src/web/app.js` | `/api/file/edit` + editable detail |
| `tests/test_profile_edit.py` | Unit tests |
| `tests/test_cli.py` | CLI smoke |
| Docs | Manual / quickstart pointers |

## Tasks

1. Core `profile_edit` + tests (TDD)
2. `app_service` + CLI
3. Desktop GUI
4. Browser GUI
5. Docs + PR

Each task: failing tests → implement → pass → commit.
