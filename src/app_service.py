"""
Shared operations behind the desktop GUI, the browser GUI and the command line:
scan a card, load a file, compare with a baseline, build and export a report.
"""

import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

try:
    from . import baseline as baselines
    from .card_reader import SCAN_DEPTHS, CardAuth, normalize_auth, read_from_interface
    from .diff import (DiffResult, VERDICT_DIFFERS, VERDICT_INCOMPLETE, VERDICT_MATCH,
                       VERDICT_SUMMARY_LABELS, compare, fit_variants)
    from .exporters import FORMATS, Report, check_no_secrets, export
    from .profile_reader import ProfileData, detect_format_and_read
    from .profile_tools import file_detail, find_files, inspect_profile, run_self_tests
    from .reference_loader import load_reference
    from .saip import pysim_status, set_pysim_path
    from .transports import INTERFACES, list_devices
except ImportError:
    import baseline as baselines
    from card_reader import SCAN_DEPTHS, CardAuth, normalize_auth, read_from_interface
    from diff import (DiffResult, VERDICT_DIFFERS, VERDICT_INCOMPLETE, VERDICT_MATCH,
                      VERDICT_SUMMARY_LABELS, compare, fit_variants)
    from exporters import FORMATS, Report, check_no_secrets, export
    from profile_reader import ProfileData, detect_format_and_read
    from profile_tools import file_detail, find_files, inspect_profile, run_self_tests
    from reference_loader import load_reference
    from saip import pysim_status, set_pysim_path
    from transports import INTERFACES, list_devices

try:
    from .paths import project_root, reference_roots
except ImportError:
    from paths import project_root, reference_roots

_ROOT = project_root() or Path(__file__).resolve().parent.parent
DEMO_SCAN_NAME = 'demo_scan.json'
BATCH_INPUT_SUFFIXES = {'.json', '.txt', '.hex', '.der', '.upp', '.bin', '.zip'}
_SAFE_STEM = re.compile(r'[^A-Za-z0-9._-]+')

# Settings each interface asks for. ``choices`` of None means a free text field.
INTERFACE_OPTIONS: Dict[str, List[Dict[str, Any]]] = {
    'virtual': [],
    'pcsc': [
        {'name': 'reader', 'label': 'Reader', 'device_list': True, 'default': ''},
    ],
    'at': [
        {'name': 'port', 'label': 'AT port', 'device_list': True, 'default': ''},
        {'name': 'baudrate', 'label': 'Baud rate', 'default': '115200'},
        {'name': 'at_mode', 'label': 'Command set', 'choices': ['csim', 'crsm'], 'default': 'csim',
         'help': 'csim: AT+CSIM with AT+CCHO/CGLA for ISIM and eUICC. crsm: AT+CRSM, MF and USIM only.'},
    ],
    'spi': [
        {'name': 'driver', 'label': 'Bridge', 'choices': ['linux', 'ftdi'], 'default': 'ftdi',
         'help': 'linux: /dev/spidevB.C. ftdi: FT232H/FT2232H through pyftdi.'},
        {'name': 'url', 'label': 'FTDI URL', 'default': 'ftdi://ftdi:232h/1'},
        {'name': 'bus', 'label': 'Linux bus number', 'default': '0'},
        {'name': 'cs', 'label': 'Chip select', 'default': '0'},
        {'name': 'speed_hz', 'label': 'Clock (Hz)', 'default': '1000000'},
        {'name': 'mode', 'label': 'SPI mode', 'choices': ['0', '1', '2', '3'], 'default': '0'},
        {'name': 'plugin',
         'label': 'Bridge plug-in (module:Class; needs INSPECTOR_ALLOW_PLUGINS=1)',
         'default': ''},
        {'name': 'framing', 'label': 'Framing preset', 'choices': ['gp', 'iso'], 'default': 'gp'},
        {'name': 'nad', 'label': 'NAD (blank = preset)', 'default': ''},
        {'name': 'len_bytes', 'label': 'LEN field bytes (blank = preset)', 'default': ''},
        {'name': 'edc', 'label': 'Checksum (blank = preset)', 'choices': ['', 'crc', 'lrc'], 'default': ''},
    ],
    'i2c': [
        {'name': 'driver', 'label': 'Bridge', 'choices': ['linux', 'ftdi'], 'default': 'ftdi',
         'help': 'linux: /dev/i2c-N. ftdi: FT232H/FT2232H through pyftdi.'},
        {'name': 'url', 'label': 'FTDI URL', 'default': 'ftdi://ftdi:232h/1'},
        {'name': 'bus', 'label': 'Linux bus number', 'default': '1'},
        {'name': 'address', 'label': '7-bit address', 'default': '0x48'},
        {'name': 'speed_hz', 'label': 'Clock (Hz)', 'default': '400000'},
        {'name': 'plugin',
         'label': 'Bridge plug-in (module:Class; needs INSPECTOR_ALLOW_PLUGINS=1)',
         'default': ''},
        {'name': 'framing', 'label': 'Framing preset', 'choices': ['gp', 'iso'], 'default': 'gp'},
        {'name': 'nad', 'label': 'NAD (blank = preset)', 'default': ''},
        {'name': 'len_bytes', 'label': 'LEN field bytes (blank = preset)', 'default': ''},
        {'name': 'edc', 'label': 'Checksum (blank = preset)', 'choices': ['', 'crc', 'lrc'], 'default': ''},
    ],
    'i3c': [
        {'name': 'plugin',
         'label': 'Bridge plug-in (module:Class; needs INSPECTOR_ALLOW_PLUGINS=1)',
         'default': '',
         'help': 'Required. Set INSPECTOR_ALLOW_PLUGINS=1. I3C has no vendor-neutral host API.'},
        {'name': 'framing', 'label': 'Framing preset', 'choices': ['gp', 'iso'], 'default': 'gp'},
        {'name': 'nad', 'label': 'NAD (blank = preset)', 'default': ''},
        {'name': 'len_bytes', 'label': 'LEN field bytes (blank = preset)', 'default': ''},
        {'name': 'edc', 'label': 'Checksum (blank = preset)', 'choices': ['', 'crc', 'lrc'], 'default': ''},
    ],
    'simulated': [
        {'name': 'source', 'label': 'Dump or package file (blank = built-in virtual card)', 'file': True,
         'default': '',
         'help': 'Optional. Leave empty to use the built-in virtual eSIM; or choose a dump/package.'},
    ],
}

BASELINE_KINDS = {
    'ts48': 'TS.48 v7 Generic Test Profile',
    'file': 'Another package, dump or saved scan',
    'none': 'No comparison (inventory only)',
}


def ts48_variant_choices() -> List[str]:
    installed = list(baselines.list_variant_files())
    return ['auto', 'summary'] + [name for name in baselines.TS48_VARIANTS if name in installed] + \
        [name for name in installed if name not in baselines.TS48_VARIANTS]


def clean_options(kind: str, options: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    allowed = {item['name'] for item in INTERFACE_OPTIONS.get(kind, [])}
    cleaned = {key: value for key, value in (options or {}).items() if key in allowed and value not in (None, '')}
    if kind == 'simulated' and 'source' not in cleaned:
        cleaned['source'] = 'virtual'
    return cleaned


def scan(kind: str, options: Optional[Dict[str, Any]] = None, pin: Optional[str] = None,
         depth: str = 'catalog', include_euicc: bool = True,
         progress: Optional[Callable[[str], None]] = None,
         should_stop: Optional[Callable[[], bool]] = None,
         pin2: Optional[str] = None, adm: Optional[str] = None,
         adm_ref: Optional[Any] = None, auth: Optional[CardAuth] = None) -> ProfileData:
    if kind not in INTERFACES:
        raise ValueError(f'Unknown interface: {kind}')
    if depth not in SCAN_DEPTHS:
        raise ValueError(f'Unknown scan depth: {depth}')
    credentials = normalize_auth(pin=pin, pin2=pin2, adm=adm, adm_ref=adm_ref, auth=auth)
    return read_from_interface(kind, clean_options(kind, options), auth=credentials, progress=progress,
                               depth=depth, include_euicc=include_euicc, should_stop=should_stop)


def load_file(path: str) -> ProfileData:
    return detect_format_and_read(path)


def demo_scan_path() -> Path:
    """Bundled sample profile for one-click try-without-hardware walks."""
    for root in reference_roots():
        candidate = root / DEMO_SCAN_NAME
        if candidate.is_file():
            return candidate
    return reference_roots()[0] / DEMO_SCAN_NAME


def load_demo() -> ProfileData:
    path = demo_scan_path()
    if not path.is_file():
        raise FileNotFoundError(f'Bundled sample profile is missing: {path}')
    return load_file(str(path))


def run_compare(profile: ProfileData, kind: str = 'ts48', variant: str = 'auto',
                path: Optional[str] = None, member: Optional[str] = None) -> Optional[DiffResult]:
    if kind == 'none':
        return None
    reference = load_reference()
    notes: List[str] = []
    if kind == 'ts48':
        candidates, notes = baselines.ts48_baselines(variant, reference)
    elif kind == 'file':
        if not path:
            raise ValueError('Choose the baseline file.')
        candidates = baselines.file_baselines(path, member)
        for _label, candidate in candidates:
            notes.extend(f'Baseline: {message}' for message in candidate.errors)
    else:
        raise ValueError(f'Unknown baseline kind: {kind}')
    if len(candidates) > 1:
        result = fit_variants(candidates, profile, reference=reference)
    else:
        label, candidate = candidates[0]
        result = compare(candidate, profile, baseline_label=label, reference=reference)
    result.notes = notes + result.notes
    return result


def make_report(profile: ProfileData, diff: Optional[DiffResult], title: str = '',
                differences_only: bool = False) -> Report:
    if not title:
        title = 'eSIM profile comparison' if diff else 'eSIM profile inventory'
    return Report(diff=diff, profile=profile, title=title, differences_only=bool(differences_only and diff))


def export_report(report: Report, path: str, fmt: Optional[str] = None):
    return export(report, path, fmt)


def set_file_content(profile: ProfileData, key: str, *, content_hex: Optional[str] = None,
                     records_hex: Optional[List[str]] = None) -> None:
    try:
        from .profile_edit import set_file_content as _set
    except ImportError:
        from profile_edit import set_file_content as _set
    return _set(profile, key, content_hex=content_hex, records_hex=records_hex)


def apply_patch(profile: ProfileData, patch: Dict[str, Any]) -> List[Dict[str, Any]]:
    try:
        from .profile_edit import apply_patch as _apply
    except ImportError:
        from profile_edit import apply_patch as _apply
    return _apply(profile, patch)


def load_patch(path: str) -> Dict[str, Any]:
    try:
        from .profile_edit import load_patch as _load
    except ImportError:
        from profile_edit import load_patch as _load
    return _load(path)


def is_editable(profile: ProfileData, key: str) -> bool:
    try:
        from .profile_edit import is_editable as _check
    except ImportError:
        from profile_edit import is_editable as _check
    return _check(profile, key)


def describe_edit_target(profile: ProfileData, key: str) -> Dict[str, Any]:
    try:
        from .profile_edit import describe_edit_target as _describe
    except ImportError:
        from profile_edit import describe_edit_target as _describe
    return _describe(profile, key)


def validate_file_content(profile: ProfileData, key: str, *, content_hex: Optional[str] = None,
                          records_hex: Optional[List[str]] = None):
    try:
        from .profile_edit import validate_file_content as _validate
    except ImportError:
        from profile_edit import validate_file_content as _validate
    return _validate(profile, key, content_hex=content_hex, records_hex=records_hex)


def summarize_patch_results(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    try:
        from .profile_edit import summarize_patch_results as _summary
    except ImportError:
        from profile_edit import summarize_patch_results as _summary
    return _summary(results)


def save_profile_json(profile: ProfileData, path: str) -> str:
    """Write a re-importable JSON profile (secrets as digests only)."""
    target = Path(path)
    if target.suffix.lower() != '.json':
        target = target.with_suffix('.json')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(baselines.serialize_profile(profile), indent=2, ensure_ascii=False),
                      encoding='utf-8')
    check_no_secrets(Report(diff=None, profile=profile, title='edited profile'), [target])
    return str(target)


def save_scan(profile: ProfileData, path: str) -> Path:
    """Write a reusable scan JSON (secrets stored only as digests)."""
    return Path(save_profile_json(profile, path))


def discover_batch_inputs(inputs: Sequence[str]) -> List[Path]:
    """Expand directories and globs into dump/package paths (sorted, unique)."""
    found: List[Path] = []
    for raw in inputs:
        path = Path(raw)
        matches: List[Path] = []
        if any(ch in raw for ch in '*?[]'):
            matches = [Path(item) for item in sorted(Path().glob(raw))]
            if not matches and path.parent != Path('.'):
                matches = list(sorted(path.parent.glob(path.name)))
        elif path.is_dir():
            matches = sorted(
                item for item in path.iterdir()
                if item.is_file() and item.suffix.lower() in BATCH_INPUT_SUFFIXES)
        elif path.is_file():
            matches = [path]
        else:
            raise FileNotFoundError(f'No such file or directory: {raw}')
        for item in matches:
            if item.is_file() and item.suffix.lower() in BATCH_INPUT_SUFFIXES:
                found.append(item.resolve())
    unique = list(dict.fromkeys(found))
    if not unique:
        raise FileNotFoundError('No dump or package files found for batch validation.')
    return unique


def _safe_stem(path: Path) -> str:
    stem = _SAFE_STEM.sub('_', path.stem).strip('._') or 'profile'
    return stem[:80]


def _worst_verdict(verdicts: List[str]) -> Optional[str]:
    if VERDICT_DIFFERS in verdicts:
        return VERDICT_DIFFERS
    if VERDICT_INCOMPLETE in verdicts:
        return VERDICT_INCOMPLETE
    if VERDICT_MATCH in verdicts:
        return VERDICT_MATCH
    return None


def batch_validate(paths: Sequence[Path], *, baseline_kind: str = 'ts48', variant: str = 'auto',
                   baseline_path: Optional[str] = None, member: Optional[str] = None,
                   out_dir: str, formats: Optional[Sequence[str]] = None,
                   differences_only: bool = False,
                   progress: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """Validate many profiles against one baseline; write per-item reports and a summary."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fmts = [item.strip().lstrip('.') for item in (formats or ('md', 'json')) if item and item.strip()]
    if not fmts:
        fmts = ['md', 'json']
    for fmt in fmts:
        if fmt not in FORMATS:
            raise ValueError(f'Unknown export format: {fmt}')

    items: List[Dict[str, Any]] = []
    log = progress or (lambda _message: None)

    for index, path in enumerate(paths, start=1):
        stem = _safe_stem(path)
        entry: Dict[str, Any] = {
            'index': index,
            'source': str(path),
            'name': path.name,
            'verdict': None,
            'error': '',
            'reports': [],
            'difference_count': 0,
        }
        log(f'[{index}/{len(paths)}] {path.name}')
        try:
            profile = load_file(str(path))
            for error in profile.errors:
                log(f'  ! {error}')
            diff = run_compare(profile, baseline_kind, variant=variant, path=baseline_path, member=member)
            if diff is None:
                raise ValueError('Batch validation needs a baseline (ts48 or file).')
            entry['verdict'] = diff.verdict
            entry['difference_count'] = len(diff.differences())
            entry['baseline'] = diff.baseline_label
            entry['reasons'] = list(diff.reasons)
            report = make_report(profile, diff, title=f'Batch item {index}: {path.name}',
                                differences_only=differences_only)
            for fmt in fmts:
                written = export_report(report, str(out / f'{index:03d}_{stem}.{fmt}'), fmt)
                entry['reports'].extend(str(item) for item in written)
            log(f'  {diff.verdict}')
        except Exception as exc:
            entry['error'] = str(exc)
            entry['verdict'] = 'ERROR'
            log(f'  ERROR: {exc}')
        items.append(entry)

    verdicts = [item['verdict'] for item in items if item['verdict'] and item['verdict'] != 'ERROR']
    for entry in items:
        entry['result'] = VERDICT_SUMMARY_LABELS.get(entry['verdict'], entry['verdict'] or '')
    summary = {
        'total': len(items),
        'match': sum(1 for item in items if item['verdict'] == VERDICT_MATCH),
        'differs': sum(1 for item in items if item['verdict'] == VERDICT_DIFFERS),
        'incomplete': sum(1 for item in items if item['verdict'] == VERDICT_INCOMPLETE),
        'error': sum(1 for item in items if item['verdict'] == 'ERROR'),
        'passed': sum(1 for item in items if item['verdict'] == VERDICT_MATCH),
        'not_fit': sum(1 for item in items if item['verdict'] == VERDICT_DIFFERS),
        'worst_verdict': _worst_verdict(verdicts),
        'worst_result': VERDICT_SUMMARY_LABELS.get(_worst_verdict(verdicts) or '', '') or None,
        'baseline_kind': baseline_kind,
        'variant': variant if baseline_kind == 'ts48' else None,
        'baseline_file': baseline_path if baseline_kind == 'file' else None,
        'items': items,
    }
    summary_json = out / 'summary.json'
    summary_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    lines = [
        '# Batch validation summary',
        '',
        f"- Total: {summary['total']}",
        f"- Passed (MATCH): {summary['passed']}",
        f"- Not fit (DIFFERS): {summary['not_fit']}",
        f"- Incomplete (INCOMPLETE EVIDENCE): {summary['incomplete']}",
        f"- Error: {summary['error']}",
        f"- Worst result: {summary['worst_result'] or 'n/a'} ({summary['worst_verdict'] or 'n/a'})",
        '',
        '| # | File | Result | Verdict | Differences | Notes |',
        '|---|---|---|---|---|---|',
    ]
    for item in items:
        note = item['error'] or '; '.join(item.get('reasons') or [])[:120]
        lines.append(
            f"| {item['index']} | `{item['name']}` | {item.get('result') or ''} | "
            f"{item['verdict'] or ''} | {item.get('difference_count', 0)} | "
            f"{note.replace('|', '/')} |")
    summary_md = out / 'summary.md'
    summary_md.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    summary['summary_json'] = str(summary_json)
    summary['summary_md'] = str(summary_md)
    return summary


def environment_status() -> Dict[str, Any]:
    try:
        import smartcard  # noqa: F401
        pcsc = 'pyscard available'
    except Exception:
        pcsc = 'pyscard not installed (pip install pyscard)'
    try:
        import serial  # noqa: F401
        at = 'pyserial available'
    except Exception:
        at = 'pyserial not installed (pip install pyserial)'
    try:
        import pyftdi  # noqa: F401
        ftdi = 'pyftdi available'
    except Exception:
        ftdi = 'pyftdi not installed (optional, for FTDI SPI/I2C bridges)'
    return {'pcsc': pcsc, 'at': at, 'ftdi': ftdi, 'pysim': pysim_status(),
            'ts48_variants': list(baselines.list_variant_files()),
            'demo_scan': demo_scan_path().is_file()}


def check_setup() -> Dict[str, Any]:
    """Human-oriented readiness report for Check Setup launchers and the CLI."""
    env = environment_status()
    readers: List[str] = []
    reader_note = ''
    try:
        readers = list_devices('pcsc')
    except Exception as exc:
        reader_note = str(exc)
    tips: List[str] = []
    if 'not installed' in env['pcsc']:
        tips.append('Install pyscard (pip install pyscard) and a PC/SC service to read USB smart cards.')
    elif not readers:
        tips.append('No PC/SC reader found. Connect a reader, then run check-setup again (Windows: Smart Card service must be running).')
    if 'not installed' in env['at']:
        tips.append('Install pyserial (pip install pyserial) to talk to cellular modems over AT.')
    if not env['pysim'].startswith('pySim available'):
        tips.append('Optional: install a pySim checkout and set PYSIM_PATH to decode SAIP packages.')
    if not env['ts48_variants']:
        tips.append('Per-variant TS.48 baselines are not installed. Use the official SAIP zip as baseline, or run build-reference.')
    tips.append('No hardware? Choose interface "Virtual eSIM card" and click Read card and compare '
                '(PIN1=1234 / PIN2=5678 / ADM=0123456789ABCDEF), or Try sample profile / python -m src.cli demo.')
    return {
        'environment': env,
        'pcsc_readers': readers,
        'reader_note': reader_note,
        'tips': tips,
        'ok_for_demo': bool(env.get('demo_scan')),
        'ok_for_virtual': True,
        'ok_for_pcsc': 'available' in env['pcsc'] and bool(readers),
    }


__all__ = ['INTERFACES', 'INTERFACE_OPTIONS', 'SCAN_DEPTHS', 'BASELINE_KINDS', 'FORMATS', 'scan', 'load_file',
           'load_demo', 'demo_scan_path', 'run_compare', 'make_report', 'export_report', 'save_scan',
           'discover_batch_inputs', 'batch_validate', 'list_devices', 'ts48_variant_choices',
           'environment_status', 'check_setup', 'set_pysim_path', 'set_file_content', 'apply_patch',
           'load_patch', 'save_profile_json', 'is_editable', 'describe_edit_target',
           'validate_file_content', 'summarize_patch_results',
           'inspect_profile', 'find_files', 'file_detail', 'run_self_tests']
