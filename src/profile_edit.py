"""
Offline editing of profile file content (hex / records).

Never talks to a card. Sensitive keys cannot be changed.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

try:
    from .profile_reader import ProfileData
    from .uicc_names import is_sensitive_key
except ImportError:
    from profile_reader import ProfileData
    from uicc_names import is_sensitive_key

EDIT_NOTE = 'Profile content was edited offline (not written to a card).'
_HEX_CLEAN = re.compile(r'[\s:_-]+')


class ProfileEditError(ValueError):
    """Raised when a single-file content edit cannot be applied."""


@dataclass
class EditResult:
    key: str
    ok: bool
    error: Optional[str] = None

    def as_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {'key': self.key, 'ok': self.ok}
        if self.error:
            out['error'] = self.error
        return out


def normalize_hex(value: str, *, label: str = 'hex') -> str:
    if value is None:
        raise ProfileEditError(f'Missing {label}.')
    cleaned = _HEX_CLEAN.sub('', str(value)).upper()
    if not cleaned:
        raise ProfileEditError(f'Empty {label}.')
    if len(cleaned) % 2:
        raise ProfileEditError(f'{label} must have an even number of hex digits.')
    if any(ch not in '0123456789ABCDEF' for ch in cleaned):
        raise ProfileEditError(f'Invalid hex in {label}.')
    return cleaned


def _mark_edited(profile: ProfileData, key: Optional[str] = None) -> None:
    profile.edited = True  # type: ignore[attr-defined]
    keys = getattr(profile, 'edited_keys', None)
    if not isinstance(keys, set):
        keys = set()
        profile.edited_keys = keys  # type: ignore[attr-defined]
    if key:
        keys.add(key)
    if EDIT_NOTE not in profile.warnings:
        profile.warnings.append(EDIT_NOTE)


def _is_directory(record: Dict[str, Any]) -> bool:
    structure = (record.get('structure') or '').lower()
    return structure in ('df', 'adf', 'mf') or record.get('type') in ('DF', 'ADF', 'MF')


def _is_record_file(record: Dict[str, Any]) -> bool:
    structure = (record.get('structure') or '').lower()
    return structure in ('linear_fixed', 'cyclic') or record.get('access_type') == 'RECORD'


def is_editable(profile: ProfileData, key: str) -> bool:
    """True when ``set_file_content`` would accept a valid payload for this key."""
    record = profile.files.get(key)
    if record is None:
        return False
    if record.get('sensitive') or is_sensitive_key(key):
        return False
    if _is_directory(record):
        return False
    if (record.get('structure') or '').lower() == 'ber_tlv' and not record.get('content_hex') and not record.get('records_hex'):
        return False
    return True


def describe_edit_target(profile: ProfileData, key: str) -> Dict[str, Any]:
    """UI/CLI hints for the selected file."""
    record = profile.files.get(key)
    if record is None:
        return {'key': key, 'editable': False, 'reason': 'File not found.'}
    if record.get('sensitive') or is_sensitive_key(key):
        return {'key': key, 'editable': False, 'reason': 'Secret file — content cannot be edited.', 'mode': 'secret'}
    if _is_directory(record):
        return {'key': key, 'editable': False, 'reason': 'Directories cannot be edited.', 'mode': 'directory'}
    if _is_record_file(record):
        return {
            'key': key,
            'editable': True,
            'mode': 'records',
            'name': record.get('name') or '',
            'record_size': int(record.get('record_size') or 0),
            'num_records': int(record.get('num_records') or len(record.get('records_hex') or [])),
            'reason': 'Edit one hex record per line.',
        }
    if (record.get('structure') or '').lower() == 'ber_tlv' and not record.get('content_hex'):
        return {'key': key, 'editable': False, 'reason': 'BER-TLV has no editable content in v1.', 'mode': 'ber_tlv'}
    return {
        'key': key,
        'editable': True,
        'mode': 'transparent',
        'name': record.get('name') or '',
        'length': int(record.get('length') or 0),
        'reason': 'Edit as a single hex string.',
    }


def validate_file_content(profile: ProfileData, key: str, *,
                          content_hex: Optional[str] = None,
                          records_hex: Optional[Sequence[str]] = None) -> tuple:
    """Validate an edit without mutating the profile. Returns ``(ok, message)``."""
    try:
        record = profile.files.get(key)
        if record is None:
            raise ProfileEditError(f'File not found: {key}')
        # Dry-run on a shallow copy of the file record only.
        probe = dict(record)
        temp = ProfileData()
        temp.files[key] = probe
        temp.file_records.append(probe)
        set_file_content(temp, key, content_hex=content_hex, records_hex=records_hex)
        if _is_record_file(probe):
            message = (f"{probe.get('num_records')} record(s) × "
                       f"{probe.get('record_size')} bytes "
                       f"({probe.get('length')} bytes total)")
        else:
            message = f"{probe.get('length')} bytes"
        return True, message
    except ProfileEditError as exc:
        return False, str(exc)


def summarize_patch_results(results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    failed = [item for item in results if not item.get('ok')]
    ok_items = [item for item in results if item.get('ok')]
    return {
        'ok': len(ok_items),
        'failed': len(failed),
        'ok_keys': [item.get('key') for item in ok_items],
        'failed_keys': [item.get('key') for item in failed],
        'errors': [{ 'key': item.get('key'), 'error': item.get('error') } for item in failed],
    }


def set_file_content(profile: ProfileData, key: str, *,
                     content_hex: Optional[str] = None,
                     records_hex: Optional[Sequence[str]] = None) -> None:
    """Update content of an existing non-secret file in ``profile``."""
    if not key:
        raise ProfileEditError('File key is required.')
    record = profile.files.get(key)
    if record is None:
        raise ProfileEditError(f'File not found: {key}')
    if record.get('sensitive') or is_sensitive_key(key):
        raise ProfileEditError(f'Sensitive/secret file cannot be edited: {key}')

    if _is_directory(record):
        raise ProfileEditError(f'Cannot edit directory content: {key}')

    if content_hex is None and records_hex is None:
        raise ProfileEditError('Provide content_hex or records_hex.')

    if _is_record_file(record):
        _set_records(record, content_hex=content_hex, records_hex=records_hex)
    elif (record.get('structure') or '').lower() == 'ber_tlv' and not record.get('content_hex') and not record.get('records_hex'):
        raise ProfileEditError(f'BER-TLV file has no editable content in v1: {key}')
    else:
        if records_hex is not None and content_hex is None:
            content_hex = ''.join(records_hex)
        if content_hex is None:
            raise ProfileEditError('Transparent files require content_hex.')
        hex_value = normalize_hex(content_hex, label='content_hex')
        record['content_hex'] = hex_value
        record['length'] = len(hex_value) // 2
        record.pop('records_hex', None)
        record['access_type'] = record.get('access_type') or 'BINARY'

    record['read_status'] = 'ok'
    record.pop('sw', None)
    _mark_edited(profile, key)


def _set_records(record: Dict[str, Any], *, content_hex: Optional[str],
                 records_hex: Optional[Sequence[str]]) -> None:
    record_size = int(record.get('record_size') or 0)
    if records_hex is not None:
        normalized = [normalize_hex(item, label='records_hex') for item in records_hex]
        if not normalized:
            raise ProfileEditError('records_hex must not be empty.')
        sizes = {len(item) // 2 for item in normalized}
        if len(sizes) != 1:
            raise ProfileEditError('All records must have the same byte length.')
        size = sizes.pop()
        if record_size and size != record_size:
            raise ProfileEditError(
                f'Record size mismatch: expected {record_size} bytes, got {size}.')
        record['records_hex'] = normalized
        record['record_size'] = record_size or size
        record['num_records'] = len(normalized)
        record['length'] = record['record_size'] * record['num_records']
        record['content_hex'] = ''.join(normalized)
        record['access_type'] = 'RECORD'
        return

    hex_value = normalize_hex(content_hex or '', label='content_hex')
    if not record_size:
        raise ProfileEditError('Record file needs record_size to accept content_hex.')
    width = record_size * 2
    if len(hex_value) % width:
        raise ProfileEditError(
            f'content_hex length must be a multiple of record size ({record_size} bytes).')
    parts = [hex_value[i:i + width] for i in range(0, len(hex_value), width)]
    record['records_hex'] = parts
    record['num_records'] = len(parts)
    record['length'] = record_size * len(parts)
    record['content_hex'] = hex_value
    record['access_type'] = 'RECORD'


def apply_patch(profile: ProfileData, patch: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Apply a patch dict; return per-edit results without aborting the whole list."""
    edits = patch.get('edits')
    if not isinstance(edits, list):
        raise ProfileEditError('Patch must contain an "edits" list.')
    results: List[Dict[str, Any]] = []
    for item in edits:
        if not isinstance(item, dict):
            results.append({'key': '', 'ok': False, 'error': 'Each edit must be an object.'})
            continue
        key = str(item.get('key') or '')
        try:
            set_file_content(profile, key,
                             content_hex=item.get('content_hex'),
                             records_hex=item.get('records_hex'))
            results.append({'key': key, 'ok': True})
        except ProfileEditError as exc:
            results.append({'key': key, 'ok': False, 'error': str(exc)})
    return results


def load_patch(path: Union[str, Path]) -> Dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ProfileEditError('Patch file must be a JSON object.')
    if 'edits' not in data:
        raise ProfileEditError('Patch file must contain an "edits" list.')
    return data


__all__ = ['ProfileEditError', 'EditResult', 'normalize_hex', 'set_file_content',
           'apply_patch', 'load_patch', 'EDIT_NOTE', 'is_editable', 'describe_edit_target',
           'validate_file_content', 'summarize_patch_results']
