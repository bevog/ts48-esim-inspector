"""
eUICC information through SGP.22 ES10 (local profile assistant reads).

Only these STORE DATA payloads are ever sent to the ISD-R, and the card reader rejects
any other:

* ``BF20 00``          GetEuiccInfo1
* ``BF22 00``          GetEuiccInfo2
* ``BF3E 03 5C 01 5A`` GetEuiccData (EID)
* ``BF2D 00``          ProfileInfoList (all profiles, no search filter)
* ``BF3C 00``          EuiccConfiguredAddresses

None of them enables, disables, deletes, renames or downloads a profile.
"""

from typing import Any, Dict, List, Optional, Tuple

try:
    from .uicc_names import ISD_R_AID
except ImportError:
    from uicc_names import ISD_R_AID

ES10_READS = {
    'euicc_info1': bytes.fromhex('BF2000'),
    'euicc_info2': bytes.fromhex('BF2200'),
    'eid': bytes.fromhex('BF3E035C015A'),
    'profiles': bytes.fromhex('BF2D00'),
    'addresses': bytes.fromhex('BF3C00'),
}
ALLOWED_STORE_DATA = frozenset(ES10_READS.values())

PROFILE_STATES = {0: 'disabled', 1: 'enabled'}
PROFILE_CLASSES = {0: 'test', 1: 'provisioning', 2: 'operational'}


def parse_ber(data: bytes) -> List[Tuple[int, bytes, bool]]:
    """Flat list of (tag, value, constructed) for one level of BER-TLV."""
    items = []
    index = 0
    while index < len(data):
        if data[index] in (0x00, 0xFF):
            index += 1
            continue
        start = index
        first = data[index]
        index += 1
        tag = first
        if first & 0x1F == 0x1F:
            while index < len(data):
                tag = (tag << 8) | data[index]
                index += 1
                if not data[index - 1] & 0x80:
                    break
        if index >= len(data):
            break
        length = data[index]
        index += 1
        if length & 0x80:
            count = length & 0x7F
            length = int.from_bytes(data[index:index + count], 'big')
            index += count
        value = data[index:index + length]
        index += length
        items.append((tag, value, bool(data[start] & 0x20)))
    return items


def _children(data: bytes) -> Dict[int, bytes]:
    return {tag: value for tag, value, _ in parse_ber(data)}


def _unwrap(data: bytes, tag: int) -> bytes:
    for item_tag, value, _ in parse_ber(data):
        if item_tag == tag:
            return value
    return b''


def _version(value: bytes) -> str:
    return '.'.join(str(byte) for byte in value) if value else ''


def swap_bcd(value: bytes) -> str:
    """ICCID as printed on the card: nibble-swapped BCD with F padding removed."""
    digits = ''.join(f'{byte & 0x0F:X}{byte >> 4:X}' for byte in value)
    return digits.rstrip('F')


def decode_euicc_info1(data: bytes) -> Dict[str, Any]:
    body = _children(_unwrap(data, 0xBF20))
    return {
        'svn': _version(body.get(0x82, b'')),
        'ci_pkid_verification': [value.hex().upper() for _, value, _ in parse_ber(body.get(0xA9, b''))],
        'ci_pkid_signing': [value.hex().upper() for _, value, _ in parse_ber(body.get(0xAA, b''))],
    }


def decode_euicc_info2(data: bytes) -> Dict[str, Any]:
    body = _children(_unwrap(data, 0xBF22))
    out: Dict[str, Any] = {
        'profile_version': _version(body.get(0x81, b'')),
        'svn': _version(body.get(0x82, b'')),
        'firmware_version': _version(body.get(0x83, b'')),
        'ext_card_resource': body.get(0x84, b'').hex().upper(),
        'uicc_capability': body.get(0x85, b'').hex().upper(),
        'ts102241_version': _version(body.get(0x86, b'')),
        'globalplatform_version': _version(body.get(0x87, b'')),
        'rsp_capability': body.get(0x88, b'').hex().upper(),
        'ci_pkid_verification': [value.hex().upper() for _, value, _ in parse_ber(body.get(0xA9, b''))],
        'ci_pkid_signing': [value.hex().upper() for _, value, _ in parse_ber(body.get(0xAA, b''))],
    }
    if 0x8B in body:
        out['euicc_category'] = int.from_bytes(body[0x8B], 'big')
    if 0x04 in body:
        out['pp_version'] = _version(body[0x04])
    if 0x0C in body:
        out['sas_accreditation_number'] = body[0x0C].decode('utf-8', errors='replace')
    ext = _children(body.get(0x84, b''))
    if ext:
        out['installed_applications'] = int.from_bytes(ext.get(0x81, b''), 'big') if 0x81 in ext else None
        out['free_nvm_bytes'] = int.from_bytes(ext.get(0x82, b''), 'big') if 0x82 in ext else None
        out['free_ram_bytes'] = int.from_bytes(ext.get(0x83, b''), 'big') if 0x83 in ext else None
    return {key: value for key, value in out.items() if value not in ('', None, [])}


def decode_eid(data: bytes) -> str:
    body = _children(_unwrap(data, 0xBF3E))
    return body.get(0x5A, b'').hex().upper()


def decode_profiles(data: bytes) -> List[Dict[str, Any]]:
    container = _unwrap(data, 0xBF2D)
    listing = _unwrap(container, 0xA0)
    profiles = []
    for tag, value, _ in parse_ber(listing):
        if tag != 0xE3:
            continue
        fields = _children(value)
        state = fields.get(0x9F70)
        klass = fields.get(0x95)
        profiles.append({
            'iccid': swap_bcd(fields.get(0x5A, b'')),
            'isdp_aid': fields.get(0x4F, b'').hex().upper(),
            'state': PROFILE_STATES.get(int.from_bytes(state, 'big'), str(state.hex())) if state else '',
            'nickname': fields.get(0x90, b'').decode('utf-8', errors='replace'),
            'service_provider': fields.get(0x91, b'').decode('utf-8', errors='replace'),
            'profile_name': fields.get(0x92, b'').decode('utf-8', errors='replace'),
            'profile_class': PROFILE_CLASSES.get(int.from_bytes(klass, 'big'), klass.hex()) if klass else '',
        })
    return profiles


def decode_addresses(data: bytes) -> Dict[str, str]:
    body = _children(_unwrap(data, 0xBF3C))
    return {
        'default_smdp_address': body.get(0x80, b'').decode('utf-8', errors='replace'),
        'root_smds_address': body.get(0x81, b'').decode('utf-8', errors='replace'),
    }


def read_euicc(reader, progress=None) -> Dict[str, Any]:
    """Select the ISD-R on a logical channel and run the allow-listed ES10 reads."""
    aid = bytes.fromhex(ISD_R_AID)
    if progress:
        progress('Selecting ISD-R for eUICC information')
    channel = reader.open_channel_for(aid, p2=0x00)
    if channel is None:
        return {'status': 'ISD-R not selectable', 'detail': f'SW={reader.last_sw}. The card may be a '
                'plain UICC, or the interface does not allow logical channels.'}
    info: Dict[str, Any] = {'status': 'read', 'isd_r_aid': ISD_R_AID, 'channel': channel}
    decoders = {
        'euicc_info1': decode_euicc_info1, 'euicc_info2': decode_euicc_info2, 'eid': decode_eid,
        'profiles': decode_profiles, 'addresses': decode_addresses,
    }
    for name, payload in ES10_READS.items():
        data, sw = reader.store_data(payload, channel)
        if not sw.startswith(('90', '91')):
            info[f'{name}_sw'] = sw
            continue
        try:
            info[name] = decoders[name](bytes(data))
        except Exception as exc:
            info[f'{name}_error'] = str(exc)
        info[f'{name}_raw'] = bytes(data).hex().upper()
    reader.close_channel(channel)
    return info


def euicc_rows(info: Dict[str, Any]) -> List[Tuple[str, str]]:
    """(field, value) pairs for display and export."""
    rows: List[Tuple[str, str]] = []
    if not info:
        return rows
    rows.append(('Status', str(info.get('status', ''))))
    if info.get('eid'):
        rows.append(('EID', info['eid']))
    titles = {'euicc_info1': 'EUICCInfo1', 'euicc_info2': 'EUICCInfo2', 'addresses': 'Addresses',
              'eid': 'EID', 'profiles': 'Profile list'}
    for section in ('euicc_info1', 'euicc_info2', 'addresses'):
        for key, value in (info.get(section) or {}).items():
            if isinstance(value, list):
                value = ', '.join(str(item) for item in value)
            if value in ('', None):
                continue
            rows.append((f'{titles[section]}.{key}', str(value)))
    for index, profile in enumerate(info.get('profiles') or [], 1):
        summary = ', '.join(f'{key}={value}' for key, value in profile.items() if value)
        rows.append((f'Profile {index}', summary))
    for key, value in info.items():
        if key.endswith('_sw'):
            rows.append((titles.get(key[:-3], key[:-3]), f'not returned (SW {value})'))
        elif key.endswith('_error'):
            rows.append((titles.get(key[:-6], key[:-6]), f'could not be decoded: {value}'))
    if info.get('detail'):
        rows.append(('Detail', info['detail']))
    return rows
