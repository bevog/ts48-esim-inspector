"""
SAIP (TCA eUICC Profile Package) decoding.

Full decoding uses pySim (osmocom, GPL-2.0), loaded at run time and never bundled.
pySim is found on ``sys.path``, through the ``PYSIM_PATH`` environment variable, through
a folder chosen in the app, or at ``D:\\pysim-master\\pysim-master`` / ``D:\\pysim-master``.
Without pySim the built-in decoder lists the Profile Elements only, so file content
comparison reports "incomplete evidence".

Secret-bearing Profile Elements (akaParameter, pinCodes, pukCodes, securityDomain keys)
are never extracted. Only an in-memory keyed digest is kept so two packages can be
compared as match / mismatch without the values ever being shown or exported.
"""

import hashlib
import hmac
import io
import os
import secrets as _secrets
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from .profile_reader import ProfileData
    from .uicc_names import app_for_aid, file_name_for, is_sensitive_key
except ImportError:
    from profile_reader import ProfileData
    from uicc_names import app_for_aid, file_name_for, is_sensitive_key

# CHOICE alternatives of ProfileElement (TCA SAIP ASN.1), in tag order [0]..[33].
PE_TYPES = [
    'header', 'genericFileManagement', 'pinCodes', 'pukCodes', 'akaParameter', 'cdmaParameter',
    'securityDomain', 'rfm', 'application', 'nonStandard', 'end', 'rfu1', 'rfu2', 'rfu3', 'rfu4',
    'rfu5', 'mf', 'cd', 'telecom', 'usim', 'opt-usim', 'isim', 'opt-isim', 'phonebook',
    'gsm-access', 'csim', 'opt-csim', 'eap', 'df-5gs', 'df-saip', 'df-snpn', 'df-5gprose', 'iot',
    'opt-iot',
]

SECRET_PE_TYPES = {'akaParameter', 'pinCodes', 'pukCodes', 'cdmaParameter', 'securityDomain'}

DEFAULT_PYSIM_DIRS = [r'D:\pysim-master\pysim-master', r'D:\pysim-master']

_SESSION_KEY = _secrets.token_bytes(32)

_configured_pysim_dir: Optional[str] = None


def set_pysim_path(path: Optional[str]) -> None:
    global _configured_pysim_dir
    _configured_pysim_dir = path or None


def secret_digest(data: bytes) -> str:
    """Keyed digest valid for this process only; never written to a report."""
    return hmac.new(_SESSION_KEY, data, hashlib.sha256).hexdigest()


def load_pysim():
    """Return pySim's saip module, or None with the reason in ``pysim_status()``."""
    try:
        from pySim.esim import saip as pysim_saip  # noqa: F401
        return pysim_saip
    except Exception:
        pass
    candidates = [_configured_pysim_dir, os.environ.get('PYSIM_PATH'), *DEFAULT_PYSIM_DIRS]
    for candidate in candidates:
        if candidate and (Path(candidate) / 'pySim' / 'esim').is_dir():
            if candidate not in sys.path:
                sys.path.insert(0, candidate)
            try:
                from pySim.esim import saip as pysim_saip
                return pysim_saip
            except Exception:
                continue
    return None


def pysim_status() -> str:
    if load_pysim() is not None:
        import pySim
        return f'pySim available ({Path(pySim.__file__).parent.parent})'
    return ('pySim not found. Install its requirements and set the pySim folder '
            '(or PYSIM_PATH) for full package decoding.')


# --------------------------------------------------------------------------- loading

def find_der_files(path: str) -> List[Tuple[str, bytes]]:
    """DER profile packages inside a file, zip or folder. Returns (name, bytes) pairs."""
    target = Path(path)
    found: List[Tuple[str, bytes]] = []
    if target.is_file() and target.suffix.lower() == '.zip':
        with zipfile.ZipFile(target) as archive:
            for name in sorted(archive.namelist()):
                if name.lower().endswith(('.der', '.upp', '.bin')) and not name.endswith('/'):
                    found.append((name, archive.read(name)))
    elif target.is_dir():
        for item in sorted(target.rglob('*')):
            if item.is_file() and item.suffix.lower() in ('.der', '.upp', '.bin'):
                found.append((str(item.relative_to(target)), item.read_bytes()))
    elif target.is_file():
        data = target.read_bytes()
        if target.suffix.lower() in ('.hex', '.txt'):
            data = bytes.fromhex(''.join(data.decode('ascii', errors='ignore').split()))
        found.append((target.name, data))
    return found


def read_package(path: str, member: Optional[str] = None) -> ProfileData:
    """Decode one SAIP package. ``member`` picks a file inside a zip or folder."""
    profile = ProfileData()
    profile.source_type = 'saip_package'
    profile.source_path = path
    try:
        packages = find_der_files(path)
    except Exception as exc:
        profile.errors.append(f'Could not open {path}: {exc}')
        return profile
    if not packages:
        profile.errors.append(f'No .der profile package found in {path}')
        return profile
    if member:
        packages = [item for item in packages if item[0] == member] or packages
    if len(packages) > 1:
        profile.warnings.append(
            f'{len(packages)} packages found; using {packages[0][0]}. '
            'Use the TS.48 variant auto-fit to compare against all of them.')
    name, der = packages[0]
    profile.source_path = f'{path}::{name}' if name != Path(path).name else path
    decode_der(der, profile)
    return profile


def read_all_packages(path: str) -> List[ProfileData]:
    profiles = []
    for name, der in find_der_files(path):
        profile = ProfileData()
        profile.source_type = 'saip_package'
        profile.source_path = f'{path}::{name}'
        decode_der(der, profile)
        profiles.append(profile)
    return profiles


def decode_der(der: bytes, profile: ProfileData) -> ProfileData:
    pysim_saip = load_pysim()
    if pysim_saip is None:
        _builtin_decode(der, profile)
        profile.warnings.append(pysim_status())
        profile.complete = False
        return profile
    try:
        _pysim_decode(pysim_saip, der, profile)
        profile.complete = True
    except Exception as exc:
        profile.errors.append(f'pySim could not decode the package: {exc}')
        _builtin_decode(der, profile)
        profile.complete = False
    return profile


# --------------------------------------------------------------------------- built-in

def _read_tlv_header(data: bytes, index: int) -> Tuple[int, int, int]:
    """Return (tag_number, value_start, value_length) for a BER TLV at ``index``."""
    first = data[index]
    index += 1
    tag = first & 0x1F
    if tag == 0x1F:
        tag = 0
        while True:
            byte = data[index]
            index += 1
            tag = (tag << 7) | (byte & 0x7F)
            if not byte & 0x80:
                break
    length = data[index]
    index += 1
    if length & 0x80:
        count = length & 0x7F
        length = int.from_bytes(data[index:index + count], 'big')
        index += count
    return tag, index, length


def list_pe_types(der: bytes) -> List[str]:
    types = []
    index = 0
    while index < len(der):
        if der[index] in (0x00, 0xFF):
            break
        tag, start, length = _read_tlv_header(der, index)
        types.append(PE_TYPES[tag] if tag < len(PE_TYPES) else f'tag{tag}')
        index = start + length
    return types


def _builtin_decode(der: bytes, profile: ProfileData) -> None:
    try:
        types = list_pe_types(der)
    except Exception as exc:
        profile.errors.append(f'Not a SAIP DER package: {exc}')
        return
    profile.package = {
        'decoder': 'built-in (Profile Element list only)',
        'pe_types': types,
        'variant': detect_variant(types, ber_tlv=None),
    }
    for app, pe in (('USIM', 'usim'), ('ISIM', 'isim'), ('CSIM', 'csim')):
        if pe in types:
            profile.add_application(app, {'source': 'package', 'selected': True, 'aid': ''})


def detect_variant(pe_types: List[str], ber_tlv: Optional[bool]) -> Dict[str, Any]:
    ram = 'rfm' in pe_types
    info = {'ram_rfm': ram, 'ber_tlv': ber_tlv}
    if ber_tlv is None:
        info['name'] = f'unknown BER-TLV, {"RAM" if ram else "NoRAM"}'
    else:
        info['name'] = f'{"BER-TLV" if ber_tlv else "NoBER-TLV"}-{"RAM" if ram else "NoRAM"}'
    return info


# --------------------------------------------------------------------------- pySim

_TYPE_MAP = {'TR': 'transparent', 'LF': 'linear_fixed', 'CY': 'cyclic', 'BT': 'ber_tlv'}


def _safe(obj, attr):
    try:
        return getattr(obj, attr)
    except Exception:
        return None


def file_image(file_obj) -> Optional[bytes]:
    """Content of an EF as it reads back from the card. Erased bytes are FF."""
    ftype = file_obj.file_type
    if ftype == 'BT':
        return None
    size = _safe(file_obj, 'file_size')
    body = file_obj.body
    if size is None:
        return bytes(body) if body else None
    if body is None:
        pattern = file_obj.fill_pattern
        if pattern:
            return bytes(file_obj.expand_fill_pattern())
        return b'\xff' * size
    body = bytes(body)
    if len(body) >= size:
        return body[:size]
    if file_obj.fill_pattern:
        filled = bytes(file_obj.expand_fill_pattern())
        return body + filled[len(body):size]
    return body + b'\xff' * (size - len(body))


def _pysim_decode(pysim_saip, der: bytes, profile: ProfileData) -> None:
    pes = pysim_saip.ProfileElementSequence.from_der(der)
    types = [pe.type for pe in pes.pe_list]
    has_bt = False

    def visit(node, parent_key: str, app: str) -> None:
        nonlocal has_bt
        file_obj = node.file
        ftype = file_obj.file_type if file_obj else None
        raw_fid = file_obj.fid if file_obj else None
        if isinstance(raw_fid, int):
            fid = f'{raw_fid:04X}'
        else:
            fid = raw_fid.hex().upper() if raw_fid else ''
        if ftype == 'MF':
            key, app_here = 'MF', 'MF'
        elif ftype == 'ADF':
            aid = file_obj.df_name.hex().upper() if file_obj.df_name else ''
            app_here = app_for_aid(aid) or fid
            key = f'ADF.{app_here}'
        else:
            key = f'{parent_key}/{fid}'
            app_here = app
            if parent_key == 'MF' and fid == '7F10':
                app_here = 'TELECOM'
        name = _pysim_name(node.name, key)
        record: Dict[str, Any] = {
            'key': key, 'file_id': fid or '3F00', 'name': name, 'parent': parent_key,
            'application': app_here, 'read_status': 'ok', 'path': node.fid_path_str,
        }
        if ftype in ('MF', 'DF', 'ADF'):
            record['type'] = ftype
            record['structure'] = 'df'
            if ftype == 'ADF':
                record['aid'] = file_obj.df_name.hex().upper() if file_obj.df_name else ''
                profile.add_application(app_here, {
                    'aid': record['aid'], 'file_id': fid, 'source': 'package', 'selected': True,
                })
        else:
            record['type'] = 'EF'
            record['structure'] = _TYPE_MAP.get(ftype, 'transparent')
            size = _safe(file_obj, 'file_size')
            if record['structure'] in ('linear_fixed', 'cyclic'):
                record['access_type'] = 'RECORD'
                record['record_size'] = file_obj.rec_len
                record['num_records'] = _safe(file_obj, 'nb_rec')
            else:
                record['access_type'] = 'BINARY'
            if size is not None:
                record['length'] = size
            if ftype == 'BT':
                has_bt = True
                record['content_note'] = 'BER-TLV EF: structure and size compared, content not compared'
            else:
                image = file_image(file_obj)
                if image is not None:
                    _set_content(record, image)
        profile.add_file(record['file_id'], record)
        for child in (getattr(node, 'children', None) or {}).values():
            visit(child, key, app_here)

    visit(pes.mf, '', 'MF')

    for pe in pes.pe_list:
        if pe.type in ('csim', 'opt-csim'):
            _decode_generic_naa(pe, profile, 'CSIM')

    secret_counts: Dict[str, int] = {}
    profile.secrets = {}
    for pe in pes.pe_list:
        if pe.type in SECRET_PE_TYPES:
            secret_counts[pe.type] = secret_counts.get(pe.type, 0) + 1
            label = f'{pe.type} #{secret_counts[pe.type]}'
            try:
                profile.secrets[label] = secret_digest(pe.to_der())
            except Exception:
                profile.secrets[label] = ''

    header = pes.pe_list[0].decoded if pes.pe_list and pes.pe_list[0].type == 'header' else {}
    profile.package = {
        'decoder': 'pySim',
        'pe_types': types,
        'variant': detect_variant(types, ber_tlv=has_bt),
        'profile_type': str(header.get('profileType', '')) if header else '',
        'major_version': header.get('major-version') if header else None,
        'minor_version': header.get('minor-version') if header else None,
        'services': sorted(str(item) for item in (header.get('eUICC-Mandatory-services') or {}).keys()) if header else [],
    }
    _mark_ef_dir(profile)


def _set_content(record: Dict[str, Any], image: bytes) -> None:
    record['content_hex'] = image.hex().upper()
    if record['structure'] in ('linear_fixed', 'cyclic'):
        size = record.get('record_size') or 0
        if size:
            record['records_hex'] = [image[i:i + size].hex().upper() for i in range(0, len(image), size)]
    if is_sensitive_key(record['key']):
        record['sensitive'] = True


def _pysim_name(name: str, key: str) -> str:
    if name and name.upper()[:3] in ('EF.', 'DF.', 'ADF') or (name and name.startswith('MF')):
        return name.replace('.', '_')
    return file_name_for(key) or (name or '')


def _decode_generic_naa(pe, profile: ProfileData, app: str) -> None:
    """Files of a NAA that pySim has no template for, from explicit file descriptors only."""
    adf_key = f'ADF.{app}'
    for element, value in pe.decoded.items():
        if not isinstance(value, list):
            continue
        descriptor = next((item[1] for item in value if item and item[0] == 'fileDescriptor'), None)
        if not isinstance(descriptor, dict):
            continue
        fid = descriptor.get('fileID')
        fid_hex = fid.hex().upper() if fid else ''
        if descriptor.get('dfName'):
            aid = descriptor['dfName'].hex().upper()
            app_name = app_for_aid(aid) or app
            adf_key = f'ADF.{app_name}'
            profile.add_application(app_name, {'aid': aid, 'file_id': fid_hex, 'source': 'package', 'selected': True})
            profile.add_file(fid_hex, {
                'key': adf_key, 'file_id': fid_hex, 'name': f'ADF_{app_name}', 'parent': 'MF',
                'application': app_name, 'type': 'ADF', 'structure': 'df', 'aid': aid, 'read_status': 'ok',
            })
            continue
        if not fid_hex:
            continue
        record: Dict[str, Any] = {
            'key': f'{adf_key}/{fid_hex}', 'file_id': fid_hex, 'parent': adf_key, 'application': app,
            'name': 'EF_' + element[3:].upper().replace('-', '_') if element.startswith('ef-') else element,
            'type': 'EF', 'read_status': 'ok',
        }
        fd = descriptor.get('fileDescriptor') or b''
        size_raw = descriptor.get('efFileSize')
        if fd:
            kind = fd[0] & 0x07
            record['structure'] = {1: 'transparent', 2: 'linear_fixed', 6: 'cyclic', 7: 'ber_tlv'}.get(kind, 'transparent')
            if record['structure'] in ('linear_fixed', 'cyclic') and len(fd) >= 4:
                record['record_size'] = int.from_bytes(fd[2:4], 'big')
                record['access_type'] = 'RECORD'
            else:
                record['access_type'] = 'BINARY'
        else:
            record['structure'] = 'unknown'
            record['content_note'] = 'Defined by a template pySim does not provide; structure not decoded'
        if size_raw:
            record['length'] = int.from_bytes(size_raw, 'big')
            if record.get('record_size'):
                record['num_records'] = record['length'] // record['record_size']
        content = b''.join(item[1] for item in value if item and item[0] == 'fillFileContent' and isinstance(item[1], bytes))
        if record.get('length') and record['structure'] in ('transparent', 'linear_fixed', 'cyclic'):
            image = (content + b'\xff' * record['length'])[:record['length']]
            _set_content(record, image)
        profile.add_file(fid_hex, record)


def _mark_ef_dir(profile: ProfileData) -> None:
    ef_dir = profile.files.get('MF/2F00')
    listed = set()
    if ef_dir:
        try:
            from .card_reader import _parse_dir_applications
        except ImportError:
            from card_reader import _parse_dir_applications
        listed = {aid for aid, _label in _parse_dir_applications(ef_dir.get('records_hex') or [])}
    for app in profile.applications.values():
        if app.get('aid'):
            app['in_ef_dir'] = app['aid'].upper() in listed


__all__ = ['read_package', 'read_all_packages', 'decode_der', 'load_pysim', 'pysim_status',
           'set_pysim_path', 'list_pe_types', 'detect_variant', 'file_image', 'find_der_files']
