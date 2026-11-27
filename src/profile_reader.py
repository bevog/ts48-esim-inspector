"""
Profile model and file loaders.

Every source (card scan, JSON or text dump, SAIP package) becomes a ``ProfileData`` whose
file records are keyed by canonical path, for example ``ADF.USIM/6FC5``.
"""

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from .uicc_names import canonical_key, file_name_for, is_sensitive_key
except ImportError:
    from uicc_names import canonical_key, file_name_for, is_sensitive_key

_APP_PARENTS = {'7FD0': 'USIM', '7FFF': 'USIM', 'USIM': 'USIM', 'ADF.USIM': 'USIM',
                '7FB0': 'ISIM', 'ISIM': 'ISIM', 'ADF.ISIM': 'ISIM',
                '7FC0': 'CSIM', 'CSIM': 'CSIM', 'ADF.CSIM': 'CSIM'}


class ProfileData:
    """Files, applications and eUICC information from one source."""

    def __init__(self):
        self.source_type: str = 'unknown'
        self.source_path: Optional[str] = None
        self.applications: Dict[str, Dict] = {}
        self.files: Dict[str, Dict] = {}
        self.file_records: List[Dict[str, Any]] = []
        self.raw_data: Optional[Dict] = None
        self.errors: List[str] = []
        self.warnings: List[str] = []
        # True when the source lists every file (package, full scan). Extra files in the
        # profile are only reported as unexpected against a complete baseline.
        self.complete: bool = False
        self.package: Dict[str, Any] = {}
        self.euicc: Dict[str, Any] = {}
        self.coverage: Dict[str, Any] = {}
        self.interface: str = ''
        # Keyed digests of secret Profile Elements; in memory only, never exported.
        self.secrets: Dict[str, str] = {}

    def add_file(self, file_id: str, file_data: Dict[str, Any]) -> None:
        data = dict(file_data)
        fid = str(file_id or data.get('file_id') or '').upper().replace('0X', '').replace(' ', '')
        data['file_id'] = fid
        if data.get('parent') is not None:
            data['parent'] = str(data['parent']).replace(' ', '')
        key = canonical_key(data)
        data['key'] = key
        if not data.get('name'):
            data['name'] = file_name_for(key) or fid
        if is_sensitive_key(key):
            data['sensitive'] = True
        previous = self.files.get(key)
        if previous is not None and previous in self.file_records:
            self.file_records.remove(previous)
        self.file_records.append(data)
        self.files[key] = data

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        return self.files.get(key)

    def get_file(self, file_id: str, parent: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Present file by ID and optional parent (``3F00``, ``7FD0``/``7FFF``/``USIM``, ``7FB0``...)."""
        fid = str(file_id).upper().replace('0X', '').replace(' ', '')
        candidates = [item for item in self.file_records
                      if item.get('file_id') == fid and item.get('read_status') != 'missing']
        if not candidates:
            return None
        if parent is None:
            return candidates[0]
        parent_norm = str(parent).upper().replace(' ', '')
        app = _APP_PARENTS.get(parent_norm)
        adf_app = _APP_PARENTS.get(fid)
        for item in candidates:
            if adf_app and item.get('key') == f'ADF.{adf_app}':
                return item
            key = item.get('key', '')
            if app and key == f'ADF.{app}/{fid}':
                return item
            if parent_norm in ('3F00', 'MF') and key == f'MF/{fid}':
                return item
            if not app and parent_norm not in ('3F00', 'MF') and key.endswith(f'/{parent_norm}/{fid}'):
                return item
        if len(candidates) == 1 and not candidates[0].get('parent') and not candidates[0].get('application'):
            return candidates[0]
        return None

    def has_file(self, file_id: str, parent: Optional[str] = None) -> bool:
        return self.get_file(file_id, parent=parent) is not None

    def add_application(self, app_name: str, app_data: Dict[str, Any]) -> None:
        existing = self.applications.get(app_name, {})
        existing.update(app_data)
        self.applications[app_name] = existing

    def get_application(self, app_name: str) -> Optional[Dict[str, Any]]:
        return self.applications.get(app_name)

    def has_application(self, app_name: str) -> bool:
        return app_name in self.applications

    @property
    def label(self) -> str:
        """Short name for reports: file sources lose their folder so local paths are not exported."""
        if not self.source_path:
            return self.source_type
        path, sep, member = self.source_path.partition('::')
        if os.path.exists(path):
            return os.path.basename(path.rstrip('/\\')) + sep + member
        return self.source_path


def read_json_dump(file_path: str) -> ProfileData:
    """JSON dump: this app's own scan export, or a list/dict of file entries."""
    profile = ProfileData()
    profile.source_type = 'json_dump'
    profile.source_path = file_path
    with open(file_path, 'r', encoding='utf-8') as handle:
        data = json.load(handle)
    profile.raw_data = data if isinstance(data, dict) else {'files': data}
    entries: List[Dict[str, Any]] = []
    if isinstance(data, list):
        entries = [item for item in data if isinstance(item, dict)]
    elif isinstance(data, dict):
        for field in ('records', 'files'):
            value = data.get(field)
            if isinstance(value, list):
                entries.extend(item for item in value if isinstance(item, dict))
            elif isinstance(value, dict):
                for key, item in value.items():
                    if isinstance(item, dict):
                        entries.append({'key': key, **item} if '/' in key or key == 'MF' else {'file_id': key, **item})
        for app_name, app_data in (data.get('applications') or {}).items():
            if isinstance(app_data, dict):
                profile.add_application(app_name, app_data)
        for key, value in data.items():
            if key in ('records', 'files', 'applications') or not isinstance(value, dict):
                continue
            if 'file_id' in value or 'content' in value or 'content_hex' in value:
                entries.append({'file_id': value.get('file_id') or key, **value})
        if isinstance(data.get('euicc'), dict):
            profile.euicc = data['euicc']
        profile.complete = bool(data.get('complete'))
        if data.get('source_type'):
            profile.source_type = f"json_dump ({data['source_type']})"
    for entry in entries:
        entry = _normalize_entry(entry)
        fid = entry.get('file_id') or entry.get('fid') or entry.get('id') or ''
        if fid or entry.get('key'):
            profile.add_file(str(fid), entry)
    return profile


def _normalize_entry(entry: Dict[str, Any]) -> Dict[str, Any]:
    entry = dict(entry)
    if not entry.get('file_id'):
        entry['file_id'] = entry.get('fid') or entry.get('id') or (entry.get('key', '').split('/')[-1] if entry.get('key') else '')
    content = entry.get('content_hex') or entry.get('content')
    if isinstance(content, str) and content and content != '[REDACTED]':
        cleaned = content.replace(' ', '').replace('0x', '')
        if re.fullmatch(r'[0-9A-Fa-f]*', cleaned) and len(cleaned) % 2 == 0:
            entry['content_hex'] = cleaned.upper()
    records = entry.get('records_hex') or entry.get('records')
    if isinstance(records, list) and records and all(isinstance(item, str) for item in records):
        entry['records_hex'] = [item.replace(' ', '').upper() for item in records]
        if not entry.get('content_hex'):
            entry['content_hex'] = ''.join(entry['records_hex'])
    if entry.get('content_hex') == '[REDACTED]':
        entry.pop('content_hex', None)
    entry.setdefault('read_status', 'ok')
    return entry


_TEXT_LINE = re.compile(
    r'^\s*(?P<path>(?:MF|ADF\.[A-Z]+|[0-9A-Fa-f]{4})(?:/[0-9A-Fa-f]{4})*)\s*[:=]?\s*(?P<hex>[0-9A-Fa-f ]*)\s*$')


def read_text_dump(file_path: str) -> ProfileData:
    """Text dump with one file per line: ``ADF.USIM/6F3E: FFFF`` or ``3F00/7FD0/6F3E FFFF``.

    Linear files may repeat the path once per record, in record order.
    """
    profile = ProfileData()
    profile.source_type = 'text_dump'
    profile.source_path = file_path
    collected: Dict[str, List[str]] = {}
    for number, line in enumerate(Path(file_path).read_text(encoding='utf-8', errors='replace').splitlines(), 1):
        if not line.strip() or line.lstrip().startswith(('#', ';', '//')):
            continue
        match = _TEXT_LINE.match(line)
        if not match:
            profile.warnings.append(f'Line {number} not understood and skipped')
            continue
        collected.setdefault(_path_to_key(match.group('path')), []).append(match.group('hex').replace(' ', '').upper())
    for key, values in collected.items():
        entry: Dict[str, Any] = {'key': key, 'file_id': key.split('/')[-1] if '/' in key else '3F00', 'read_status': 'ok'}
        if len(values) > 1:
            entry['structure'] = 'linear_fixed'
            entry['records_hex'] = values
            entry['record_size'] = len(values[0]) // 2
            entry['num_records'] = len(values)
            entry['content_hex'] = ''.join(values)
        elif values[0]:
            entry['content_hex'] = values[0]
            entry['length'] = len(values[0]) // 2
        entry['parent'] = key.rsplit('/', 1)[0] if '/' in key else ''
        profile.add_file(entry['file_id'], entry)
    return profile


def _path_to_key(path: str) -> str:
    parts = [part.upper() for part in path.split('/')]
    if parts[0] in ('3F00', 'MF'):
        parts = parts[1:]
        if not parts:
            return 'MF'
        if parts[0] in ('7FD0', '7FFF'):
            return '/'.join(['ADF.USIM', *parts[1:]]) if len(parts) > 1 else 'ADF.USIM'
        if parts[0] == '7FB0':
            return '/'.join(['ADF.ISIM', *parts[1:]]) if len(parts) > 1 else 'ADF.ISIM'
        return '/'.join(['MF', *parts])
    if parts[0].startswith('ADF.'):
        return '/'.join([parts[0].replace('ADF.', 'ADF.'), *parts[1:]])
    return '/'.join(['MF', *parts])


def read_saip_package(package_path: str, member: Optional[str] = None) -> ProfileData:
    try:
        from .saip import read_package
    except ImportError:
        from saip import read_package
    return read_package(package_path, member=member)


def read_from_pcsc_reader(reader_name: Optional[str] = None, pin: Optional[str] = None,
                          progress=None, **kwargs) -> ProfileData:
    try:
        from .card_reader import read_from_pcsc
    except ImportError:
        from card_reader import read_from_pcsc
    return read_from_pcsc(reader_name=reader_name, pin=pin, progress=progress, **kwargs)


def detect_format_and_read(input_path: str) -> ProfileData:
    """Read a dump or a package, chosen by file type."""
    path = Path(input_path)
    if not path.exists():
        profile = ProfileData()
        profile.errors.append(f'Path not found: {input_path}')
        return profile
    suffix = path.suffix.lower()
    if path.is_file() and suffix == '.json':
        return read_json_dump(input_path)
    if path.is_file() and suffix in ('.zip', '.der', '.upp', '.bin'):
        return read_saip_package(input_path)
    if path.is_file() and suffix in ('.txt', '.hex', '.log'):
        head = path.read_text(encoding='utf-8', errors='replace')[:4096]
        if re.fullmatch(r'[0-9A-Fa-f\s]+', head.strip()) and head.strip()[:2].upper() == 'A0':
            return read_saip_package(input_path)
        return read_text_dump(input_path)
    if path.is_dir():
        packages = [item for item in path.rglob('*') if item.suffix.lower() in ('.der', '.upp')]
        if packages:
            return read_saip_package(input_path)
        json_files = sorted(path.glob('*.json'))
        if json_files:
            return read_json_dump(str(json_files[0]))
    profile = ProfileData()
    profile.errors.append(f'Unknown format for: {input_path}')
    return profile


__all__ = ['ProfileData', 'read_json_dump', 'read_text_dump', 'read_saip_package',
           'read_from_pcsc_reader', 'detect_format_and_read']
