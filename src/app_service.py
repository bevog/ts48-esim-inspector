"""
Shared operations behind the desktop GUI, the browser GUI and the command line:
scan a card, load a file, compare with a baseline, build and export a report.
"""

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from . import baseline as baselines
    from .card_reader import SCAN_DEPTHS, CardAuth, normalize_auth, read_from_interface
    from .diff import DiffResult, compare, fit_variants
    from .exporters import FORMATS, Report, export
    from .profile_reader import ProfileData, detect_format_and_read
    from .reference_loader import load_reference
    from .saip import pysim_status, set_pysim_path
    from .transports import INTERFACES, list_devices
except ImportError:
    import baseline as baselines
    from card_reader import SCAN_DEPTHS, CardAuth, normalize_auth, read_from_interface
    from diff import DiffResult, compare, fit_variants
    from exporters import FORMATS, Report, export
    from profile_reader import ProfileData, detect_format_and_read
    from reference_loader import load_reference
    from saip import pysim_status, set_pysim_path
    from transports import INTERFACES, list_devices

_ROOT = Path(__file__).resolve().parent.parent
DEMO_SCAN_RELATIVE = Path('reference_data') / 'demo_scan.json'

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
    return _ROOT / DEMO_SCAN_RELATIVE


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


def make_report(profile: ProfileData, diff: Optional[DiffResult], title: str = '') -> Report:
    if not title:
        title = 'eSIM profile comparison' if diff else 'eSIM profile inventory'
    return Report(diff=diff, profile=profile, title=title)


def export_report(report: Report, path: str, fmt: Optional[str] = None):
    return export(report, path, fmt)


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
    if env.get('demo_scan'):
        tips.append('No hardware? Run: python -m src.cli demo   or click Try sample profile in the GUI.')
    return {
        'environment': env,
        'pcsc_readers': readers,
        'reader_note': reader_note,
        'tips': tips,
        'ok_for_demo': bool(env.get('demo_scan')),
        'ok_for_pcsc': 'available' in env['pcsc'] and bool(readers),
    }


__all__ = ['INTERFACES', 'INTERFACE_OPTIONS', 'SCAN_DEPTHS', 'BASELINE_KINDS', 'FORMATS', 'scan', 'load_file',
           'load_demo', 'demo_scan_path', 'run_compare', 'make_report', 'export_report', 'list_devices',
           'ts48_variant_choices', 'environment_status', 'check_setup', 'set_pysim_path']
