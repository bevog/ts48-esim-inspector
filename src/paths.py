"""Resolve bundled data paths for both a source checkout and an installed package."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable, Optional

_MODULE_DIR = Path(__file__).resolve().parent


def _unique(paths: Iterable[Path]) -> list[Path]:
    seen = set()
    result = []
    for path in paths:
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        result.append(path)
    return result


def reference_roots() -> list[Path]:
    """Candidate folders that may hold ``ts48_v7_reference.json`` and ``ts48_v7/`` variants."""
    env = os.environ.get('TS48_REFERENCE_DIR')
    roots = []
    if env:
        roots.append(Path(env))
    # Source checkout / portable Windows zip: <root>/reference_data next to src/
    roots.append(_MODULE_DIR.parent / 'reference_data')
    # Installed wheel: data shipped inside the package
    roots.append(_MODULE_DIR / 'reference_data')
    return _unique(roots)


def find_reference_file(name: str = 'ts48_v7_reference.json') -> Path:
    for root in reference_roots():
        candidate = root / name
        if candidate.is_file():
            return candidate
    return reference_roots()[0] / name


def variant_dir() -> Path:
    """Directory for per-variant TS.48 baselines built with ``build-reference``."""
    env = os.environ.get('TS48_VARIANT_DIR')
    if env:
        return Path(env)
    for root in reference_roots():
        candidate = root / 'ts48_v7'
        if candidate.is_dir():
            return candidate
    # Prefer the checkout/portable location for new builds
    return reference_roots()[0] / 'ts48_v7'


def project_root() -> Optional[Path]:
    """Repo root when ``reference_data`` sits next to ``src``; otherwise ``None``."""
    root = _MODULE_DIR.parent
    if (root / 'reference_data').exists() or (root / 'tests').exists():
        return root
    return None


def docs_roots() -> list[Path]:
    """Folders that may hold ``USER_MANUAL.md``."""
    return _unique([
        _MODULE_DIR.parent / 'docs',
        _MODULE_DIR / 'docs',
    ])


def find_user_manual() -> Path:
    for root in docs_roots():
        candidate = root / 'USER_MANUAL.md'
        if candidate.is_file():
            return candidate
    return docs_roots()[0] / 'USER_MANUAL.md'
