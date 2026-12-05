"""Extra profile tools: inspect summary, find files, offline self-test."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from .baseline import serialize_profile
    from .card_reader import inventory_rows
    from .diff import VERDICT_DIFFERS, VERDICT_INCOMPLETE, VERDICT_MATCH
    from .euicc import euicc_rows
    from .exporters import CRITICAL_LABELS, SecretLeakError
    from .help_topics import help_catalog
    from .paths import find_user_manual
    from .profile_reader import ProfileData, read_json_dump
    from .reference_loader import validate_reference_self_consistency
    from .security import redact_file_for_display
except ImportError:
    from baseline import serialize_profile
    from card_reader import inventory_rows
    from diff import VERDICT_DIFFERS, VERDICT_INCOMPLETE, VERDICT_MATCH
    from euicc import euicc_rows
    from exporters import CRITICAL_LABELS, SecretLeakError
    from help_topics import help_catalog
    from paths import find_user_manual
    from profile_reader import ProfileData, read_json_dump
    from reference_loader import validate_reference_self_consistency
    from security import redact_file_for_display

# Synthetic secret used only by self-test; exporters must never print it.
_SELFTEST_SECRET = '5A17C3E9B2D4F6081A3C5E7092B4D6F8'


def inspect_profile(profile: ProfileData) -> Dict[str, Any]:
    """Compact inventory / health summary for CLI, GUI and API."""
    status_counts: Dict[str, int] = {}
    for record in profile.file_records:
        status = record.get('read_status') or 'unknown'
        status_counts[status] = status_counts.get(status, 0) + 1

    critical = []
    for key, label in CRITICAL_LABELS.items():
        record = profile.files.get(key)
        critical.append({
            'key': key,
            'name': label,
            'present': record is not None and record.get('read_status') != 'missing',
            'status': (record or {}).get('read_status', 'missing'),
            'sensitive': bool((record or {}).get('sensitive')),
        })

    apps = []
    for name, app in (profile.applications or {}).items():
        apps.append({
            'name': name,
            'aid': app.get('aid', ''),
            'in_ef_dir': app.get('in_ef_dir'),
            'selected': app.get('selected'),
            'channel': app.get('channel'),
        })

    return {
        'source': profile.label,
        'source_type': profile.source_type,
        'interface': profile.interface,
        'complete': profile.complete,
        'coverage': profile.coverage,
        'file_count': len(profile.file_records),
        'status_counts': status_counts,
        'applications': apps,
        'critical': critical,
        'euicc': [list(pair) for pair in euicc_rows(profile.euicc)],
        'errors': list(profile.errors or []),
        'warnings': list(profile.warnings or []),
        'inventory_preview': inventory_rows(profile)[:25],
    }


def find_files(profile: ProfileData, query: str, limit: int = 100) -> List[Dict[str, Any]]:
    """Case-insensitive search across path, name and file ID."""
    needle = (query or '').strip().lower()
    if not needle:
        return []
    hits: List[Dict[str, Any]] = []
    for row in inventory_rows(profile):
        haystack = ' '.join([
            str(row.get('Path') or ''),
            str(row.get('Name') or ''),
            str(row.get('File_ID') or ''),
            str(row.get('Application') or ''),
        ]).lower()
        if needle not in haystack:
            continue
        hits.append(row)
        if len(hits) >= limit:
            break
    return hits


def file_detail(profile: ProfileData, key: str) -> Optional[Dict[str, Any]]:
    record = profile.files.get(key)
    if record is None:
        matches = [rec for rec in profile.file_records if str(rec.get('file_id', '')).upper() == key.upper()]
        if len(matches) == 1:
            record = matches[0]
        else:
            return None
    return redact_file_for_display(record)


def _selftest_profile() -> Tuple[ProfileData, str]:
    """Build a small TS.48-shaped profile with one secret value for leak checks."""
    try:
        from tests.synthetic import FAKE_SECRET, build_profile
        return build_profile(), FAKE_SECRET
    except Exception:
        pass

    profile = ProfileData()
    profile.source_type = 'self-test'
    profile.complete = True
    profile.add_file('3F00', {'key': 'MF', 'type': 'MF', 'structure': 'df', 'read_status': 'ok'})
    profile.add_file('2F00', {
        'key': 'MF/2F00', 'file_id': '2F00', 'application': 'MF', 'structure': 'linear_fixed',
        'records_hex': ['FF' * 33] * 2, 'record_size': 33, 'num_records': 2, 'read_status': 'ok',
    })
    for fid, key, content in (
        ('6F3E', 'ADF.USIM/6F3E', 'FFFF'),
        ('6F3F', 'ADF.USIM/6F3F', 'FFFF'),
        ('6F08', 'ADF.USIM/6F08', '07' + _SELFTEST_SECRET),
    ):
        profile.add_file(fid, {
            'key': key, 'file_id': fid, 'application': 'USIM', 'structure': 'transparent',
            'content_hex': content, 'length': len(content) // 2, 'read_status': 'ok',
            'sensitive': fid == '6F08',
        })
    profile.add_file('6FC5', {
        'key': 'ADF.USIM/6FC5', 'file_id': '6FC5', 'application': 'USIM', 'structure': 'linear_fixed',
        'records_hex': ['FF' * 20] * 5, 'record_size': 20, 'num_records': 5, 'read_status': 'ok',
    })
    profile.add_file('6FC6', {
        'key': 'ADF.USIM/6FC6', 'file_id': '6FC6', 'application': 'USIM', 'structure': 'linear_fixed',
        'records_hex': ['FF' * 8] * 10, 'record_size': 8, 'num_records': 10, 'read_status': 'ok',
    })
    profile.add_application('USIM', {
        'aid': 'A0000000871002FF49FF0589', 'in_ef_dir': True, 'selected': True, 'channel': 0,
    })
    return profile, _SELFTEST_SECRET


def run_self_tests() -> Dict[str, Any]:
    """Offline checks that the install can compare, redact and find the manual."""
    try:
        from . import app_service as svc
    except ImportError:
        import app_service as svc

    profile, secret = _selftest_profile()
    results: List[Dict[str, Any]] = []

    def record(name: str, ok: bool, detail: str) -> None:
        results.append({'name': name, 'ok': bool(ok), 'detail': detail})

    try:
        issues = validate_reference_self_consistency()
        record('reference-consistency', not issues, 'ok' if not issues else '; '.join(issues[:3]))
    except Exception as exc:
        record('reference-consistency', False, str(exc))

    try:
        manual = find_user_manual()
        record('user-manual-present', manual.is_file(), str(manual))
    except Exception as exc:
        record('user-manual-present', False, str(exc))

    try:
        catalog = help_catalog()
        record('help-catalog', len(catalog.get('topics', [])) >= 5, f"{len(catalog.get('topics', []))} topics")
    except Exception as exc:
        record('help-catalog', False, str(exc))

    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'self.json'
            path.write_text(json.dumps(serialize_profile(profile)), encoding='utf-8')
            reloaded = read_json_dump(str(path))
            reloaded.complete = True
            diff = svc.run_compare(reloaded, 'file', path=str(path))
            ok = diff is not None and diff.verdict == VERDICT_MATCH
            record('self-compare-match', ok, diff.verdict if diff else 'no diff')
    except Exception as exc:
        record('self-compare-match', False, str(exc))

    try:
        diff = svc.run_compare(profile, 'ts48', variant='summary')
        ok = diff is not None and diff.verdict in (VERDICT_DIFFERS, VERDICT_INCOMPLETE)
        record('summary-baseline-not-false-match', ok, diff.verdict if diff else 'no diff')
    except Exception as exc:
        record('summary-baseline-not-false-match', False, str(exc))

    try:
        with tempfile.TemporaryDirectory() as tmp:
            report = svc.make_report(profile, None, title='self-test')
            written = svc.export_report(report, str(Path(tmp) / 'inv.md'), 'md')
            text = Path(written[0]).read_text(encoding='utf-8')
            leaked = secret.lower() in text.lower()
            record('export-no-secret-leak', (not leaked) and Path(written[0]).exists(), str(written[0]))
    except SecretLeakError as exc:
        record('export-no-secret-leak', True, f'blocked leak: {exc}')
    except Exception as exc:
        record('export-no-secret-leak', False, str(exc))

    try:
        hits = find_files(profile, '6F3E')
        record('find-files', any('6F3E' in str(hit.get('Path') or hit.get('File_ID') or '') for hit in hits),
               f'{len(hits)} hit(s)')
    except Exception as exc:
        record('find-files', False, str(exc))

    passed = sum(1 for item in results if item['ok'])
    return {
        'passed': passed,
        'failed': len(results) - passed,
        'total': len(results),
        'ok': all(item['ok'] for item in results),
        'results': results,
    }
