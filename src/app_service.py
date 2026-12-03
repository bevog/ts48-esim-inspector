"""
Shared operations behind the desktop GUI, the browser GUI and the command line:
scan a card, load a file, compare with a baseline, build and export a report.
"""

import json
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from . import baseline as baselines
    from .card_reader import SCAN_DEPTHS, read_from_interface
    from .diff import DiffResult, compare, fit_variants
    from .exporters import FORMATS, Report, export
    from .profile_reader import ProfileData, detect_format_and_read
    from .reference_loader import load_reference
    from .saip import pysim_status, set_pysim_path
    from .transports import INTERFACES, list_devices
except ImportError:
    import baseline as baselines
    from card_reader import SCAN_DEPTHS, read_from_interface
    from diff import DiffResult, compare, fit_variants
    from exporters import FORMATS, Report, export
    from profile_reader import ProfileData, detect_format_and_read
    from reference_loader import load_reference
    from saip import pysim_status, set_pysim_path
    from transports import INTERFACES, list_devices

# Settings each interface asks for. ``choices`` of None means a free text field.
INTERFACE_OPTIONS: Dict[str, List[Dict[str, Any]]] = {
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
        {'name': 'plugin', 'label': 'Bridge plug-in (module:Class)', 'default': ''},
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
        {'name': 'plugin', 'label': 'Bridge plug-in (module:Class)', 'default': ''},
        {'name': 'framing', 'label': 'Framing preset', 'choices': ['gp', 'iso'], 'default': 'gp'},
        {'name': 'nad', 'label': 'NAD (blank = preset)', 'default': ''},
        {'name': 'len_bytes', 'label': 'LEN field bytes (blank = preset)', 'default': ''},
        {'name': 'edc', 'label': 'Checksum (blank = preset)', 'choices': ['', 'crc', 'lrc'], 'default': ''},
    ],
    'i3c': [
        {'name': 'plugin', 'label': 'Bridge plug-in (module:Class)', 'default': '',
         'help': 'Required. I3C has no vendor-neutral host API; supply a plug-in for your bridge.'},
        {'name': 'framing', 'label': 'Framing preset', 'choices': ['gp', 'iso'], 'default': 'gp'},
        {'name': 'nad', 'label': 'NAD (blank = preset)', 'default': ''},
        {'name': 'len_bytes', 'label': 'LEN field bytes (blank = preset)', 'default': ''},
        {'name': 'edc', 'label': 'Checksum (blank = preset)', 'choices': ['', 'crc', 'lrc'], 'default': ''},
    ],
    'simulated': [
        {'name': 'source', 'label': 'Dump or package file', 'file': True, 'default': ''},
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
    return {key: value for key, value in (options or {}).items() if key in allowed and value not in (None, '')}


def scan(kind: str, options: Optional[Dict[str, Any]] = None, pin: Optional[str] = None,
         depth: str = 'catalog', include_euicc: bool = True,
         progress: Optional[Callable[[str], None]] = None,
         should_stop: Optional[Callable[[], bool]] = None) -> ProfileData:
    if kind not in INTERFACES:
        raise ValueError(f'Unknown interface: {kind}')
    if depth not in SCAN_DEPTHS:
        raise ValueError(f'Unknown scan depth: {depth}')
    return read_from_interface(kind, clean_options(kind, options), pin=pin or None, progress=progress,
                               depth=depth, include_euicc=include_euicc, should_stop=should_stop)


def load_file(path: str) -> ProfileData:
    return detect_format_and_read(path)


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


def make_report(profile: ProfileData, diff: Optional[DiffResult], title: str = '') -> Report:
    if not title:
        title = 'eSIM profile comparison' if diff else 'eSIM profile inventory'
    return Report(diff=diff, profile=profile, title=title)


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
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(baselines.serialize_profile(profile), indent=2, ensure_ascii=False),
                      encoding='utf-8')
    return str(target)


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
            'ts48_variants': list(baselines.list_variant_files())}


__all__ = ['INTERFACES', 'INTERFACE_OPTIONS', 'SCAN_DEPTHS', 'BASELINE_KINDS', 'FORMATS', 'scan', 'load_file',
           'run_compare', 'make_report', 'export_report', 'list_devices', 'ts48_variant_choices',
           'environment_status', 'set_pysim_path', 'set_file_content', 'apply_patch', 'load_patch',
           'save_profile_json', 'is_editable', 'describe_edit_target', 'validate_file_content',
           'summarize_patch_results']
