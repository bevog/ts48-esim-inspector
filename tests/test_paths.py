"""Bundled reference path resolution for checkout and packaged installs."""

from pathlib import Path

from src.paths import find_reference_file, reference_roots, variant_dir


def test_find_reference_file_resolves_bundled_summary():
    path = find_reference_file()
    assert path.is_file()
    assert path.name == 'ts48_v7_reference.json'
    assert path.stat().st_size > 0


def test_reference_roots_include_checkout_and_package_locations():
    roots = reference_roots()
    assert any(root.name == 'reference_data' for root in roots)
    assert any((root / 'ts48_v7_reference.json').is_file() for root in roots)


def test_checkout_and_package_reference_files_match_when_both_present():
    files = [root / 'ts48_v7_reference.json' for root in reference_roots() if (root / 'ts48_v7_reference.json').is_file()]
    if len(files) < 2:
        return
    contents = {path.read_bytes() for path in files}
    assert len(contents) == 1, 'root and src/reference_data copies of the summary drifted apart'


def test_variant_dir_is_under_a_reference_root():
    path = variant_dir()
    assert path.name == 'ts48_v7'
    assert path.parent in reference_roots() or path.parent.name == 'reference_data'
