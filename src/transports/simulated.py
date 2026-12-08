"""
A simulated UICC built from a dump, a saved scan or a SAIP package.

It answers the same read APDUs a real card does, so the full scan path (selection,
logical channels, FCP parsing, record reads) can be exercised without hardware.
Files whose content is only known as a digest answer READ with 6982 (not readable).
"""

import os
from typing import Dict, List, Optional, Sequence, Tuple

from . import Transport, TransportError

try:
    from ..uicc_names import app_for_aid
except (ImportError, ValueError):
    from uicc_names import app_for_aid


def _descriptor(record: Dict) -> bytes:
    structure = record.get('structure')
    if structure == 'df' or record.get('type') in ('MF', 'DF', 'ADF'):
        return bytes([0x78, 0x21])
    if structure == 'ber_tlv':
        return bytes([0x79, 0x21])
    if structure in ('linear_fixed', 'cyclic'):
        size = int(record.get('record_size') or 0)
        count = int(record.get('num_records') or 0)
        kind = 0x42 if structure == 'linear_fixed' else 0x46
        return bytes([kind, 0x21, (size >> 8) & 0xFF, size & 0xFF, count & 0xFF])
    return bytes([0x41, 0x21])


def build_fcp(record: Dict) -> bytes:
    body = bytes([0x82]) + bytes([len(_descriptor(record))]) + _descriptor(record)
    fid = record.get('file_id') or '3F00'
    body += bytes([0x83, 0x02]) + bytes.fromhex(fid)
    if record.get('aid'):
        aid = bytes.fromhex(record['aid'])
        body += bytes([0x84, len(aid)]) + aid
    if record.get('structure') not in ('df', None) or record.get('length'):
        size = int(record.get('length') or 0)
        if not size and record.get('record_size') and record.get('num_records'):
            size = int(record['record_size']) * int(record['num_records'])
        body += bytes([0x80, 0x02, (size >> 8) & 0xFF, size & 0xFF])
    return bytes([0x62, len(body)]) + body


class SimulatedCard(Transport):
    description = 'Simulated card'
    # Optional map of VERIFY P2 → expected secret string (PIN digits or hex ADM).
    accept_credentials: Dict[int, str] = {}

    def __init__(self, profile, label: str = ''):
        self.profile = profile
        self.description = f'Simulated card from {label or profile.label}'
        self.records = {key: rec for key, rec in profile.files.items() if rec.get('read_status') != 'missing'}
        self.adfs: Dict[str, str] = {}
        for key, rec in self.records.items():
            if key.startswith('ADF.') and '/' not in key and rec.get('aid'):
                self.adfs[rec['aid'].upper()] = key
        for name, app in profile.applications.items():
            if app.get('aid') and f'ADF.{name}' in self.records:
                self.adfs.setdefault(app['aid'].upper(), f'ADF.{name}')
        self.euicc = profile.euicc or {}
        self.cur_df: Dict[int, str] = {0: 'MF'}
        self.cur_ef: Dict[int, Optional[str]] = {0: None}
        self.verified: Dict[int, set] = {}
        self.seen: List[List[int]] = []
        self.accept_credentials = dict(getattr(self, 'accept_credentials', {}) or {})

    @classmethod
    def from_file(cls, path: str) -> 'SimulatedCard':
        try:
            from ..profile_reader import detect_format_and_read
        except (ImportError, ValueError):
            from profile_reader import detect_format_and_read
        profile = detect_format_and_read(path)
        if profile.errors and not profile.files:
            raise TransportError('; '.join(profile.errors))
        return cls(profile, label=os.path.basename(path))

    def transmit(self, apdu: Sequence[int]) -> Tuple[List[int], int, int]:
        apdu = [int(byte) & 0xFF for byte in apdu]
        self.seen.append(apdu)
        cla, ins, p1, p2 = apdu[:4]
        channel = 4 + (cla & 0x0F) if cla & 0x40 else cla & 0x03
        body = apdu[5:5 + apdu[4]] if len(apdu) > 5 else []
        le = apdu[4] if len(apdu) == 5 else 0
        if channel not in self.cur_df and ins != 0x70:
            return [], 0x68, 0x81
        if ins == 0x70:
            return self._manage_channel(p1, p2)
        if ins == 0xA4:
            return self._select(channel, p1, bytes(body))
        if ins == 0xB0:
            return self._read_binary(channel, ((p1 & 0x7F) << 8) | p2, le)
        if ins == 0xB2:
            return self._read_record(channel, p1, le)
        if ins == 0x20:
            return self._verify(channel, p1, p2, body)
        if ins == 0xF2:
            return [], 0x90, 0x00
        if ins == 0xE2:
            return self._store_data(channel, bytes(body))
        return [], 0x6D, 0x00

    def _verify(self, channel: int, p1: int, p2: int, body: List[int]):
        allowed = {0x01, 0x02, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E}
        if p1 != 0x00 or p2 not in allowed:
            return [], 0x6A, 0x86
        # Reader sends Lc=8; PIN nibble packing may only supply 4 bytes on the wire.
        if not body:
            return [], 0x67, 0x00
        expected = self.accept_credentials.get(p2)
        if expected is None:
            # No credential policy on this card: accept VERIFY to unlock reads.
            self.verified.setdefault(channel, set()).add(p2)
            return [], 0x90, 0x00
        presented = (bytes(body) + bytes([0xFF] * 8))[:8]
        if len(expected) == 16 and all(ch in '0123456789abcdefABCDEF' for ch in expected):
            ok = presented.hex().upper() == expected.upper()
        else:
            # PIN nibble packing from card_reader._encode_verify_payload: "1234" → 12 34 FF FF.
            nibbles = ''.join(f'{byte:02X}' for byte in presented)
            digits = ''.join(ch for ch in nibbles if ch != 'F')
            ok = digits == expected
        if not ok:
            return [], 0x63, 0xC2
        self.verified.setdefault(channel, set()).add(p2)
        return [], 0x90, 0x00

    def _manage_channel(self, p1: int, p2: int):
        if p1 == 0x80:
            self.cur_df.pop(p2, None)
            self.cur_ef.pop(p2, None)
            return [], 0x90, 0x00
        for channel in range(1, 4):
            if channel not in self.cur_df:
                self.cur_df[channel] = 'MF'
                self.cur_ef[channel] = None
                return [channel], 0x90, 0x00
        return [], 0x6A, 0x81

    def _select(self, channel: int, p1: int, data: bytes):
        if p1 == 0x04:
            aid = data.hex().upper()
            if self.euicc.get('isd_r_aid') and aid == self.euicc['isd_r_aid']:
                self.cur_df[channel] = 'ISD-R'
                return [0x6F, 0x00], 0x90, 0x00
            for full, key in self.adfs.items():
                if full.startswith(aid) and app_for_aid(full):
                    self.cur_df[channel] = key
                    self.cur_ef[channel] = None
                    return list(build_fcp(self.records[key])), 0x90, 0x00
            return [], 0x6A, 0x82
        if len(data) != 2:
            return [], 0x6A, 0x86
        fid = data.hex().upper()
        if fid == '3F00':
            self.cur_df[channel] = 'MF'
            self.cur_ef[channel] = None
            return list(build_fcp({'file_id': '3F00', 'type': 'MF', 'structure': 'df'})), 0x90, 0x00
        current = self.cur_df.get(channel, 'MF')
        if fid == '7FFF' and current.startswith('ADF.'):
            root = current.split('/')[0]
            self.cur_df[channel] = root
            return list(build_fcp(self.records[root])), 0x90, 0x00
        key = f'{current}/{fid}'
        record = self.records.get(key)
        if record is None:
            return [], 0x6A, 0x82
        if record.get('structure') == 'df' or record.get('type') in ('DF', 'ADF'):
            if p1 == 0x02:
                return [], 0x6A, 0x82
            self.cur_df[channel] = key
            self.cur_ef[channel] = None
        else:
            if p1 == 0x01:
                return [], 0x6A, 0x82
            self.cur_ef[channel] = key
        return list(build_fcp(record)), 0x90, 0x00

    def _content(self, channel: int) -> Tuple[Optional[Dict], Optional[bytes]]:
        key = self.cur_ef.get(channel)
        record = self.records.get(key) if key else None
        if record is None:
            return None, None
        needed = record.get('verify_ref')
        if needed is not None and int(needed) not in self.verified.get(channel, set()):
            return record, None
        if record.get('read_status') == 'access_denied':
            return record, None
        content = record.get('content_hex') or ''.join(record.get('records_hex') or [])
        if not content or content == '[REDACTED]':
            return record, None
        return record, bytes.fromhex(content)

    def _read_binary(self, channel: int, offset: int, le: int):
        record, content = self._content(channel)
        if record is None:
            return [], 0x69, 0x86
        if record.get('structure') in ('linear_fixed', 'cyclic', 'ber_tlv'):
            return [], 0x69, 0x81
        if content is None:
            return [], 0x69, 0x82
        if offset > len(content):
            return [], 0x6B, 0x00
        le = le or 256
        return list(content[offset:offset + le]), 0x90, 0x00

    def _read_record(self, channel: int, number: int, le: int):
        record, content = self._content(channel)
        if record is None:
            return [], 0x69, 0x86
        if record.get('structure') not in ('linear_fixed', 'cyclic'):
            return [], 0x69, 0x81
        if content is None:
            return [], 0x69, 0x82
        size = int(record.get('record_size') or 0) or len(content)
        count = len(content) // size if size else 0
        if number < 1 or number > count:
            return [], 0x6A, 0x83
        chunk = content[(number - 1) * size:number * size]
        if le not in (0, size):
            return [], 0x6C, size
        return list(chunk), 0x90, 0x00

    def _store_data(self, channel: int, payload: bytes):
        if self.cur_df.get(channel) != 'ISD-R':
            return [], 0x69, 0x85
        names = {'BF2000': 'euicc_info1', 'BF2200': 'euicc_info2', 'BF3E035C015A': 'eid',
                 'BF2D00': 'profiles', 'BF3C00': 'addresses'}
        raw = self.euicc.get(f"{names.get(payload.hex().upper(), '')}_raw")
        if not raw:
            return [], 0x6A, 0x88
        return list(bytes.fromhex(raw)), 0x90, 0x00
