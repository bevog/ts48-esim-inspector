"""
Baselines to compare a profile against.

* ``ts48``: the TS.48 v7 Generic Test Profile. When per-variant references exist in
  ``reference_data/ts48_v7/`` (built from the official SAIP packages with
  ``cli.py build-reference``), the chosen variant, or the best fit of all of them, is used.
  Otherwise the bundled summary of the checked TS.48 files is used, which is partial.
* ``file``: any other SAIP package (.zip, .der, folder), a JSON/text dump, or a saved scan.
  A zip holding several packages is treated like the TS.48 variants: best fit, or one by name.
"""

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from .profile_reader import ProfileData, detect_format_and_read, read_json_dump
    from .reference_loader import load_reference
    from .saip import find_der_files, read_all_packages
    from .uicc_names import canonical_key, is_sensitive_key
except ImportError:
    from profile_reader import ProfileData, detect_format_and_read, read_json_dump
    from reference_loader import load_reference
    from saip import find_der_files, read_all_packages
    from uicc_names import canonical_key, is_sensitive_key

try:
    from .paths import variant_dir as _variant_dir
except ImportError:
    from paths import variant_dir as _variant_dir

VARIANT_DIR = _variant_dir()
TS48_VARIANTS = ['BER-TLV-RAM', 'BER-TLV-NoRAM', 'NoBER-TLV-RAM', 'NoBER-TLV-NoRAM']
SUMMARY_LABEL = 'TS.48 v7 summary (bundled, partial)'


def ts48_summary_baseline(reference=None) -> ProfileData:
    reference = reference or load_reference()
    baseline = ProfileData()
    baseline.source_type = 'ts48_summary'
    baseline.source_path = SUMMARY_LABEL
    baseline.complete = False
    for name, spec in reference.files.items():
        fid = str(spec.get('file_id') or '').upper()
        kind = spec.get('type') or 'EF'
        record: Dict[str, Any] = {'file_id': fid, 'name': name, 'parent': spec.get('parent') or '',
                                  'type': kind, 'read_status': 'ok'}
        if kind == 'ADF':
            app = 'USIM' if fid in ('7FD0', '7FFF') else 'ISIM' if fid == '7FB0' else ''
            record.update(application=app, structure='df')
            aid = (reference.get_application_spec(app) or {}).get('aid')
            if aid:
                record['aid'] = aid
        elif kind in ('DF', 'MF'):
            record['structure'] = 'df'
        else:
            for field_name in ('structure', 'length', 'record_size', 'num_records', 'access_type'):
                if spec.get(field_name) is not None:
                    record[field_name] = spec[field_name]
            expected = spec.get('expected_content')
            if expected == 'all_ff_per_record' and spec.get('record_size') and spec.get('num_records'):
                record['records_hex'] = ['FF' * spec['record_size']] * spec['num_records']
                record['content_hex'] = ''.join(record['records_hex'])
            elif isinstance(expected, str) and expected and all(c in '0123456789ABCDEFabcdef' for c in expected):
                record['content_hex'] = expected.upper()
        record['key'] = canonical_key(record)
        baseline.add_file(fid, record)
    for app in ('USIM', 'ISIM'):
        spec = reference.get_application_spec(app) or {}
        if spec.get('aid'):
            baseline.add_application(app, {'aid': spec['aid'], 'file_id': spec.get('file_id'),
                                           'in_ef_dir': True, 'selected': True})
    return baseline


def list_variant_files() -> Dict[str, Path]:
    if not VARIANT_DIR.is_dir():
        return {}
    return {path.stem: path for path in sorted(VARIANT_DIR.glob('*.json'))}


def ts48_baselines(variant: str = 'auto', reference=None) -> Tuple[List[Tuple[str, ProfileData]], List[str]]:
    """Candidate TS.48 baselines and notes. ``variant`` is 'auto', 'summary' or a variant name."""
    notes: List[str] = []
    files = list_variant_files()
    if variant not in ('auto', 'summary') and variant in files:
        return [(f'TS.48 v7 {variant}', load_saved_baseline(files[variant]))], notes
    if variant == 'auto' and files:
        return [(f'TS.48 v7 {name}', load_saved_baseline(path)) for name, path in files.items()], notes
    if variant not in ('auto', 'summary'):
        notes.append(f'No per-variant reference for {variant} is installed; using the bundled summary.')
    elif variant == 'auto':
        notes.append('No per-variant TS.48 v7 references are installed (reference_data/ts48_v7). '
                     'The bundled summary covers the checked files only. Build the variants from '
                     'TS48_v7.0_SAIP2.3 with: python src/cli.py build-reference --package <zip>')
    return [(SUMMARY_LABEL, ts48_summary_baseline(reference))], notes


def load_saved_baseline(path: Path) -> ProfileData:
    profile = read_json_dump(str(path))
    profile.source_type = 'baseline'
    profile.source_path = path.stem
    data = profile.raw_data or {}
    profile.complete = bool(data.get('complete', True))
    profile.package = data.get('package') or {}
    return profile


def file_baselines(path: str, member: Optional[str] = None) -> List[Tuple[str, ProfileData]]:
    """One baseline per package in a zip/folder, or one for a dump or saved scan."""
    target = Path(path)
    try:
        packages = find_der_files(path) if target.suffix.lower() in ('.zip', '.der', '.upp') or target.is_dir() else []
    except Exception:
        packages = []
    if len(packages) > 1 and not member:
        return [(_package_label(profile), profile) for profile in read_all_packages(path)]
    profile = detect_format_and_read(path) if not member else _read_member(path, member)
    if profile.source_type.startswith('json_dump') and (profile.raw_data or {}).get('complete') is not None:
        profile.complete = bool(profile.raw_data['complete'])
    return [(profile.label, profile)]


def _read_member(path: str, member: str) -> ProfileData:
    try:
        from .saip import read_package
    except ImportError:
        from saip import read_package
    return read_package(path, member=member)


def _package_label(profile: ProfileData) -> str:
    variant = (profile.package.get('variant') or {}).get('name', '')
    name = (profile.source_path or '').split('::')[-1]
    return f'{name} [{variant}]' if variant else name


# --------------------------------------------------------------------------- serialization

def serialize_profile(profile: ProfileData) -> Dict[str, Any]:
    """JSON form of a profile for export and re-import. Secret content becomes a SHA-256 digest."""
    records = []
    for record in profile.file_records:
        item = {key: value for key, value in record.items() if key not in ('fcp_hex',)}
        if record.get('sensitive') or is_sensitive_key(record.get('key', '')):
            content = record.get('content_hex') or ''.join(record.get('records_hex') or [])
            item.pop('content_hex', None)
            item.pop('content', None)
            item.pop('records_hex', None)
            if content and content != '[REDACTED]':
                item['content_sha256'] = hashlib.sha256(bytes.fromhex(content)).hexdigest()
            elif record.get('content_sha256'):
                item['content_sha256'] = record['content_sha256']
            item['sensitive'] = True
        else:
            item.pop('content', None)
        records.append(item)
    return {
        'format': 'esim-profile-inspector/1',
        'source_type': profile.source_type,
        'source': profile.source_path,
        'interface': profile.interface,
        'complete': profile.complete,
        'coverage': profile.coverage,
        'package': profile.package,
        'applications': profile.applications,
        'euicc': {key: value for key, value in (profile.euicc or {}).items()},
        'records': records,
        'warnings': profile.warnings,
        'errors': profile.errors,
    }


def build_reference(package_path: str, out_dir: Optional[str] = None) -> List[Path]:
    """Decode every package in ``package_path`` and save one baseline JSON per variant."""
    target_dir = Path(out_dir) if out_dir else VARIANT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []
    used = set()
    for profile in read_all_packages(package_path):
        if profile.errors:
            raise RuntimeError(f'{profile.source_path}: ' + '; '.join(profile.errors))
        if not profile.complete:
            raise RuntimeError('pySim is required to build references: ' + '; '.join(profile.warnings))
        name = (profile.package.get('variant') or {}).get('name') or Path(profile.source_path).stem
        if name in used:
            name = f"{name}-{len(used) + 1}"
        used.add(name)
        data = serialize_profile(profile)
        data['source'] = (profile.source_path or '').replace('\\', '/').split('/')[-1]
        data['complete'] = True
        path = target_dir / f'{name}.json'
        path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')
        written.append(path)
    return written


__all__ = ['ts48_summary_baseline', 'ts48_baselines', 'file_baselines', 'serialize_profile',
           'build_reference', 'list_variant_files', 'load_saved_baseline', 'TS48_VARIANTS', 'SUMMARY_LABEL']
