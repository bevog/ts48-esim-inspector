"""
Read-only scan of a UICC / eUICC over any interface in ``transports``.

Commands sent to the card are limited to SELECT, READ BINARY, READ RECORD, GET RESPONSE,
STATUS, MANAGE CHANNEL (open/close), VERIFY (only when the user typed PIN1/PIN2/ADM, to
unlock reading) and STORE DATA with the exact ES10 read payloads listed in ``euicc.py``.
Nothing here updates, deletes, enables, disables or personalizes anything.
"""

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple, Union

try:
    from .euicc import ALLOWED_STORE_DATA, read_euicc
    from .profile_reader import ProfileData
    from .reference_loader import load_reference
    from .security import redact_file_for_display
    from .transports import TransportError, list_devices, open_transport
    from .uicc_names import APP_AID_PREFIXES, app_for_aid, canonical_key, file_name_for, known_children
except ImportError:
    from euicc import ALLOWED_STORE_DATA, read_euicc
    from profile_reader import ProfileData
    from reference_loader import load_reference
    from security import redact_file_for_display
    from transports import TransportError, list_devices, open_transport
    from uicc_names import APP_AID_PREFIXES, app_for_aid, canonical_key, file_name_for, known_children

_ALLOWED_INS = {
    0xA4,  # SELECT
    0xB0,  # READ BINARY
    0xB2,  # READ RECORD
    0xC0,  # GET RESPONSE
    0xF2,  # STATUS
    0x70,  # MANAGE CHANNEL
    0x20,  # VERIFY (read unlock only)
    0xE2,  # STORE DATA, only the ES10 read payloads in ALLOWED_STORE_DATA
}

# Read-unlock VERIFY key references (ETSI TS 102 221 / common UICC practice).
ALLOWED_VERIFY_P2 = {0x01, 0x02, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E}
PIN1_REF, PIN2_REF = 0x01, 0x02
DEFAULT_ADM_REF = 0x0A


@dataclass
class CardAuth:
    """Optional credentials for read-only VERIFY. Values are never logged or exported."""

    pin: Optional[str] = None
    pin2: Optional[str] = None
    adm: Optional[str] = None
    adm_ref: int = DEFAULT_ADM_REF

    def any(self) -> bool:
        return bool(self.pin or self.pin2 or self.adm)


def parse_adm_ref(value: Optional[Union[str, int]]) -> int:
    if value is None or value == '':
        return DEFAULT_ADM_REF
    if isinstance(value, int):
        ref = value
    else:
        text = str(value).strip().lower()
        ref = int(text, 16) if text.startswith('0x') else int(text, 16)
    if ref not in ALLOWED_VERIFY_P2 or ref in (PIN1_REF, PIN2_REF):
        raise ValueError(f'ADM key ref must be one of 0x0A..0x0E (got 0x{ref:02X})')
    return ref


def normalize_auth(pin: Optional[str] = None, pin2: Optional[str] = None,
                   adm: Optional[str] = None, adm_ref: Optional[Union[str, int]] = None,
                   auth: Optional[CardAuth] = None) -> CardAuth:
    if auth is not None:
        return CardAuth(pin=auth.pin or None, pin2=auth.pin2 or None, adm=auth.adm or None,
                        adm_ref=parse_adm_ref(auth.adm_ref))
    return CardAuth(pin=pin or None, pin2=pin2 or None, adm=adm or None,
                    adm_ref=parse_adm_ref(adm_ref))


def _encode_verify_payload(value: str, *, kind: str) -> List[int]:
    """Build the 8-byte VERIFY body. PIN kinds use digit nibbles; ADM may be hex."""
    text = (value or '').strip().replace(' ', '')
    if kind == 'adm' and len(text) == 16 and all(ch in '0123456789abcdefABCDEF' for ch in text):
        return [int(text[index:index + 2], 16) for index in range(0, 16, 2)]
    if not text.isdigit() or not 4 <= len(text) <= 8:
        raise ValueError(f'{kind.upper()} must be 4 to 8 digits'
                         + (' or a 16-digit hex ADM key' if kind == 'adm' else ''))
    padded = (text + 'F' * 8)[:8]
    return [int(padded[index:index + 2], 16) for index in range(0, 8, 2)]

SCAN_DEPTHS = {
    'catalog': 'Known files (TS.48 reference plus the 3GPP/ETSI file catalog)',
    'full': 'Full discovery (probe every file ID in each DF)',
}

# Probe ranges for full discovery, by DF level. Reserved IDs are skipped.
_RESERVED = {'3F00', '7FFF', '3FFF', 'FFFF'}

ProgressFn = Optional[Callable[[str], None]]
StopFn = Optional[Callable[[], bool]]


class ScanCancelled(Exception):
    pass


def list_pcsc_readers() -> List[str]:
    return list_devices('pcsc')


def read_from_interface(kind: str, options: Optional[Dict[str, Any]] = None, pin: Optional[str] = None,
                        progress: ProgressFn = None, depth: str = 'catalog', include_euicc: bool = True,
                        should_stop: StopFn = None, reference=None, pin2: Optional[str] = None,
                        adm: Optional[str] = None, adm_ref: Optional[Union[str, int]] = None,
                        auth: Optional[CardAuth] = None) -> ProfileData:
    """Open an interface, scan the card read-only, and close the interface."""
    try:
        transport = open_transport(kind, options or {})
    except TransportError as exc:
        profile = ProfileData()
        profile.source_type = kind
        profile.errors.append(str(exc))
        return profile
    try:
        _progress(progress, f'Interface: {transport.description}')
        profile = read_profile_from_card(
            transport, reference=reference, pin=pin, pin2=pin2, adm=adm, adm_ref=adm_ref, auth=auth,
            progress=progress, depth=depth, include_euicc=include_euicc, should_stop=should_stop)
        profile.source_type = kind
        profile.source_path = transport.description
        profile.interface = transport.description
        for note in getattr(transport, 'notes', []):
            profile.warnings.append(note)
        return profile
    except ScanCancelled:
        profile = ProfileData()
        profile.errors.append('Scan cancelled.')
        return profile
    except (TransportError, OSError) as exc:
        profile = ProfileData()
        profile.source_type = kind
        profile.errors.append(f'Interface error: {exc}')
        return profile
    finally:
        transport.close()


def read_from_pcsc(reader_name: Optional[str] = None, pin: Optional[str] = None,
                   progress: ProgressFn = None, **kwargs) -> ProfileData:
    return read_from_interface('pcsc', {'reader': reader_name}, pin=pin, progress=progress, **kwargs)


def read_profile_from_card(transport, reference=None, pin: Optional[str] = None,
                           progress: ProgressFn = None, depth: str = 'catalog',
                           include_euicc: bool = True, should_stop: StopFn = None,
                           pin2: Optional[str] = None, adm: Optional[str] = None,
                           adm_ref: Optional[Union[str, int]] = None,
                           auth: Optional[CardAuth] = None) -> ProfileData:
    """
    Scan the card behind ``transport`` (anything with ``transmit(apdu)``).

    Optional PIN1 / PIN2 / ADM are used only for VERIFY read-unlock and are never logged.
    """
    if reference is None:
        reference = load_reference()
    credentials = normalize_auth(pin=pin, pin2=pin2, adm=adm, adm_ref=adm_ref, auth=auth)
    reader = UiccReader(transport, progress=progress, should_stop=should_stop)
    scanner = _Scanner(reader, reference, depth, credentials)
    profile = scanner.profile
    profile.source_type = 'card'
    profile.warnings.append(
        'Read-only card session. The tool does not update, enable, delete, or personalize the profile.')

    if not reader.select_mf():
        profile.errors.append(
            f'SELECT MF failed (SW={reader.last_sw}). The card did not present a UICC file system.')
        profile.warnings.extend(reader.notes)
        profile.raw_data = {'command_log': reader.command_log}
        return profile

    scanner.add_dir_record('MF', '3F00', 'MF', 'MF', 'MF', 0)
    scanner.apply_auth(channel=0)
    scanner.scan_df(_Location(None, []), 'MF', 'MF', channel=0)

    discovered = []
    dir_file = profile.get('MF/2F00')
    if dir_file and dir_file.get('records_hex'):
        discovered = _parse_dir_applications(dir_file['records_hex'])
    elif dir_file and dir_file.get('content_hex'):
        discovered = _parse_dir_applications([dir_file['content_hex']])

    for app_name in ('USIM', 'ISIM', 'CSIM'):
        scanner.scan_application(app_name, discovered)

    known_apps = {app.get('aid') for app in profile.applications.values() if app.get('aid')}
    for aid, label in discovered:
        if aid not in known_apps:
            _progress(progress, f"EF_DIR also lists {label or 'an application'} AID {aid}")
            profile.add_application(label or aid, {'aid': aid, 'label': label, 'source': 'EF_DIR',
                                                   'in_ef_dir': True, 'selected': False})

    reader.close_channels()
    if include_euicc:
        try:
            profile.euicc = read_euicc(reader, progress=progress)
        except ScanCancelled:
            raise
        except Exception as exc:
            profile.euicc = {'status': 'error', 'detail': str(exc)}
        reader.close_channels()
    else:
        profile.euicc = {'status': 'not requested'}

    profile.complete = depth == 'full'
    profile.coverage = {
        'depth': depth,
        'depth_label': SCAN_DEPTHS.get(depth, depth),
        'selects_sent': reader.select_count,
        'dfs_scanned': scanner.dfs_scanned,
        'applications_not_scanned': [name for name, app in profile.applications.items() if not app.get('selected')],
    }
    profile.warnings.extend(reader.notes)
    profile.raw_data = {'command_log': reader.command_log,
                        'note': 'PIN1/PIN2/ADM values are never written to this log.'}
    return profile


class _Location:
    """Where a DF sits: an application AID (or None for MF) and the DF path below it."""

    def __init__(self, aid: Optional[bytes], fids: List[int]):
        self.aid = aid
        self.fids = fids

    def child(self, fid: int) -> '_Location':
        return _Location(self.aid, self.fids + [fid])


class _Scanner:
    def __init__(self, reader: 'UiccReader', reference, depth: str, auth: Optional[CardAuth]):
        self.reader = reader
        self.reference = reference
        self.depth = depth if depth in SCAN_DEPTHS else 'catalog'
        self.auth = auth or CardAuth()
        self.profile = ProfileData()
        self.dfs_scanned: List[str] = []
        self.reference_by_key = _reference_catalog(reference)

    def apply_auth(self, channel: int) -> None:
        """VERIFY any supplied PIN1 / PIN2 / ADM on ``channel`` (read unlock only)."""
        if not self.auth.any():
            return
        self.reader.verify_auth(self.auth, channel)

    # ---- records -----------------------------------------------------
    def add_dir_record(self, key: str, fid: str, name: str, app: str, kind: str, channel: int,
                       aid: str = '') -> None:
        parent = key.rsplit('/', 1)[0] if '/' in key else ('MF' if kind == 'ADF' else '')
        record = {'key': key, 'file_id': fid, 'name': name, 'parent': parent, 'application': app,
                  'type': kind, 'structure': 'df', 'read_status': 'ok', 'sw': self.reader.last_sw,
                  'channel': channel}
        if aid:
            record['aid'] = aid
        self.profile.add_file(fid, record)

    # ---- walking -----------------------------------------------------
    def candidates(self, key: str) -> Tuple[List[str], List[str]]:
        if self.depth == 'full':
            own = key.split('/')[-1]
            if key == 'MF':
                ef_prefix, df_prefixes = '2F', ['7F']
            elif '/' not in key:
                ef_prefix, df_prefixes = '6F', ['5F', '7F']
            elif own.startswith('7F'):
                ef_prefix, df_prefixes = '6F', ['5F']
            else:
                ef_prefix, df_prefixes = '4F', []
            efs = [f'{ef_prefix}{n:02X}' for n in range(256)]
            dfs = [f'{prefix}{n:02X}' for prefix in df_prefixes for n in range(256)]
            return ([fid for fid in efs if fid not in _RESERVED],
                    [fid for fid in dfs if fid not in _RESERVED and not _is_adf_id(key, fid)])
        efs, dfs = known_children(key)
        for ref_key in self.reference_by_key:
            parent, _, fid = ref_key.rpartition('/')
            if parent != key:
                continue
            if fid[:2] in ('7F', '5F'):
                if fid not in dfs and not _is_adf_id(key, fid):
                    dfs.append(fid)
            elif fid not in efs:
                efs.append(fid)
        return efs, dfs

    def scan_df(self, location: _Location, key: str, app: str, channel: int) -> None:
        self.dfs_scanned.append(key)
        efs, dfs = self.candidates(key)
        for fid in efs:
            self.reader.check_stop()
            record = self.reader.read_ef(fid, key, app, channel, spec=self.reference_by_key.get(f'{key}/{fid}'))
            if record.get('read_status') == 'missing':
                if self.depth == 'catalog':
                    self.profile.add_file(fid, record)
                continue
            if record.get('structure') == 'df':
                self.reselect(location, channel)
                continue
            self.profile.add_file(fid, record)
        for fid in dfs:
            self.reader.check_stop()
            child_key = f'{key}/{fid}'
            ok = self.reader.select_df(int(fid, 16), channel, quiet=self.depth == 'full')
            if not ok:
                if self.reader.last_sw[:2] in ('90', '91'):
                    self.reselect(location, channel)
                if self.depth == 'catalog' and child_key in self.reference_by_key:
                    self.profile.add_file(fid, {'key': child_key, 'file_id': fid, 'parent': key,
                                                'application': app, 'type': 'DF', 'read_status': 'missing',
                                                'sw': self.reader.last_sw})
                continue
            child_app = 'TELECOM' if child_key == 'MF/7F10' else app
            self.add_dir_record(child_key, fid, file_name_for(child_key) or f'DF_{fid}', child_app, 'DF', channel)
            _progress(self.reader.progress, f'Scanning {file_name_for(child_key) or child_key}')
            self.scan_df(location.child(int(fid, 16)), child_key, child_app, channel)
            self.reselect(location, channel)

    def reselect(self, location: _Location, channel: int) -> None:
        if location.aid is not None:
            self.reader.select_aid(location.aid, channel)
        else:
            self.reader.select_mf(channel)
        for fid in location.fids:
            self.reader.select_df(fid, channel, quiet=True)

    # ---- applications ------------------------------------------------
    def scan_application(self, app_name: str, discovered: List[Tuple[str, str]]) -> None:
        reader = self.reader
        prefix = APP_AID_PREFIXES[app_name]
        listed = [aid for aid, _label in discovered if aid.startswith(prefix)]
        spec = self.reference.get_application_spec(app_name) or {}
        aid_hex = listed[0] if listed else (spec.get('aid') or '').upper()
        partial = False
        if not aid_hex:
            if app_name != 'USIM':
                return
            aid_hex, partial = prefix, True
        aid = bytes.fromhex(aid_hex)
        _progress(reader.progress, f'Selecting {app_name} AID {aid_hex}')

        reader.select_mf()
        data, sw1, _sw2 = reader.select_aid(aid, 0)
        basic_sw = reader.last_sw
        channel = 0
        logical_ok = None
        logical_sw = ''
        if not _ok(sw1):
            _progress(reader.progress, f'{app_name} on the basic channel returned SW={basic_sw}')
            opened = reader.open_channel_for(aid)
            logical_ok = opened is not None
            logical_sw = reader.last_sw
            if opened is not None:
                channel = opened
                data = reader.last_select_data
                _progress(reader.progress, f'{app_name} selected on logical channel {channel}')
        selected = _ok(sw1) or bool(logical_ok)
        if not selected and not listed and basic_sw == '6A82' and logical_sw in ('', '6A82'):
            _progress(reader.progress, f'{app_name} is not on the card')
            self.profile.warnings.append(f'{app_name} is not listed in EF_DIR and its AID was not found.')
            return
        fcp = parse_fcp(bytes(data or b'')) if selected else {}
        full_aid = fcp.get('aid') or aid_hex
        record = {
            'aid': full_aid, 'file_id': fcp.get('file_id') or spec.get('file_id') or '',
            'in_ef_dir': any(item == full_aid for item, _label in discovered),
            'channel': channel if selected else None, 'basic_channel_sw': basic_sw,
            'logical_channel_ok': logical_ok, 'selected': selected, 'source': 'card',
        }
        if partial:
            record['note'] = 'Selected by partial AID because EF_DIR did not list it'
        self.profile.add_application(app_name, record)
        if not selected:
            self.profile.warnings.append(
                f"{app_name} could not be selected (basic SW={basic_sw}, logical channel "
                f"{'failed' if logical_ok is False else 'not used'}).")
            return
        key = f'ADF.{app_name}'
        self.add_dir_record(key, record['file_id'] or '7FFF', f'ADF_{app_name}', app_name, 'ADF', channel, full_aid)
        self.apply_auth(channel)
        self.scan_df(_Location(bytes.fromhex(full_aid), []), key, app_name, channel)
        if channel:
            reader.close_channel(channel)


def _is_adf_id(key: str, fid: str) -> bool:
    return key == 'MF' and fid in ('7FD0', '7FB0', '7FC0', '7FFF')


def _reference_catalog(reference) -> Dict[str, Dict[str, Any]]:
    catalog: Dict[str, Dict[str, Any]] = {}
    for name, spec in reference.files.items():
        fid = str(spec.get('file_id') or '').upper()
        if not fid or spec.get('type') in ('ADF', 'MF'):
            continue
        key = spec.get('key') or canonical_key({'file_id': fid, 'parent': spec.get('parent') or '',
                                                'type': spec.get('type') or 'EF'})
        catalog[key] = dict(spec, name=name)
    return catalog


def inventory_rows(profile: ProfileData) -> List[Dict[str, Any]]:
    """Rows for the file table and exports. Secret bodies are redacted."""
    rows = []
    for record in sorted(profile.file_records, key=lambda item: _sort_key(item.get('key', ''))):
        safe = redact_file_for_display(record)
        length = safe.get('length')
        if safe.get('structure') in ('linear_fixed', 'cyclic'):
            size = f"{safe.get('num_records') or '?'} x {safe.get('record_size') or '?'} B"
        elif length not in (None, ''):
            size = f'{length} B'
        else:
            size = ''
        content = safe.get('content_hex') or ''
        preview = content[:64] + '...' if isinstance(content, str) and len(content) > 64 and content != '[REDACTED]' else content
        rows.append({
            'Path': safe.get('key') or '',
            'Name': safe.get('name') or '',
            'File_ID': safe.get('file_id') or '',
            'Application': safe.get('application') or '',
            'Structure': safe.get('structure') or safe.get('type') or '',
            'Size': size,
            'Access': safe.get('access_type') or '',
            'Channel': safe.get('channel', ''),
            'Status': safe.get('read_status') or '',
            'SW': safe.get('sw') or '',
            'Content': preview,
        })
    return rows


def _sort_key(key: str):
    order = {'MF': 0, 'ADF.USIM': 1, 'ADF.ISIM': 2, 'ADF.CSIM': 3}
    root = key.split('/')[0]
    return (order.get(root, 4), key)


class UiccReader:
    """Issues only the allow-listed read APDUs."""

    def __init__(self, transport, progress: ProgressFn = None, should_stop: StopFn = None):
        self.transport = transport
        self.progress = progress
        self.should_stop = should_stop
        self.command_log: List[str] = []
        self.notes: List[str] = []
        self.last_sw = ''
        self.last_select_data: List[int] = []
        self.select_count = 0
        self._channels: List[int] = []
        self._verified: Dict[int, Set[int]] = {}
        self._p1_ef = 0x02

    def check_stop(self) -> None:
        if self.should_stop and self.should_stop():
            raise ScanCancelled()

    def tx(self, apdu: Sequence[int], secret: bool = False) -> Tuple[List[int], int, int]:
        apdu = [int(byte) & 0xFF for byte in apdu]
        if len(apdu) < 4:
            raise RuntimeError('Refusing to send a short APDU')
        ins, p1, p2 = apdu[1], apdu[2], apdu[3]
        if ins not in _ALLOWED_INS:
            raise RuntimeError(f'Refusing non-read instruction INS={ins:02X}')
        if ins == 0x20 and (p1 != 0x00 or p2 not in ALLOWED_VERIFY_P2):
            raise RuntimeError('Refusing VERIFY variant that is not a read-access check')
        if ins == 0x70 and p1 not in (0x00, 0x80):
            raise RuntimeError('Refusing MANAGE CHANNEL variant other than open or close')
        if ins == 0xE2:
            payload = bytes(apdu[5:5 + apdu[4]]) if len(apdu) > 5 else b''
            if p1 != 0x91 or p2 != 0x00 or payload not in ALLOWED_STORE_DATA or not apdu[0] & 0x80:
                raise RuntimeError('Refusing STORE DATA that is not an allow-listed ES10 read')
        if ins == 0xA4:
            self.select_count += 1

        self.command_log.append(
            f'{apdu[0]:02X} {ins:02X} {p1:02X} {p2:02X} (data hidden)' if secret
            else ' '.join(f'{byte:02X}' for byte in apdu))
        data, sw1, sw2 = self.transport.transmit(apdu)
        data = list(data or [])
        self.last_sw = f'{sw1:02X}{sw2:02X}'

        if sw1 == 0x6C and ins in (0xB0, 0xB2, 0xF2):
            retry = list(apdu[:4]) + [sw2] if len(apdu) <= 5 else list(apdu[:-1]) + [sw2]
            self.command_log.append(' '.join(f'{byte:02X}' for byte in retry))
            data, sw1, sw2 = self.transport.transmit(retry)
            data = list(data or [])
            self.last_sw = f'{sw1:02X}{sw2:02X}'

        guard = 0
        while sw1 == 0x61 and guard < 64:
            guard += 1
            cla = apdu[0] & 0x4F if apdu[0] & 0x40 else apdu[0] & 0x03
            get_response = [cla, 0xC0, 0x00, 0x00, sw2]
            self.command_log.append(' '.join(f'{byte:02X}' for byte in get_response))
            more, sw1, sw2 = self.transport.transmit(get_response)
            data.extend(more or [])
            self.last_sw = f'{sw1:02X}{sw2:02X}'

        if sw1 == 0x91:
            self.notes.append(f'Card returned SW={self.last_sw} (proactive SIM). FETCH was not sent.')
        return data, sw1, sw2

    # ---- selection ---------------------------------------------------
    def select_mf(self, channel: int = 0) -> bool:
        cla = _cla(channel)
        data, sw1, _ = self.tx([cla, 0xA4, 0x00, 0x04, 0x02, 0x3F, 0x00])
        if _ok(sw1):
            return True
        data, sw1, _ = self.tx([cla, 0xA4, 0x00, 0x0C, 0x02, 0x3F, 0x00])
        return _ok(sw1)

    def select_df(self, fid: int, channel: int = 0, quiet: bool = False) -> bool:
        cla = _cla(channel)
        hi, lo = (fid >> 8) & 0xFF, fid & 0xFF
        data, sw1, sw2 = self.tx([cla, 0xA4, 0x00, 0x04, 0x02, hi, lo])
        if _ok(sw1):
            info = parse_fcp(bytes(data))
            if info.get('file_id') and info['file_id'] != f'{fid:04X}':
                return False
            return info.get('structure', 'df') == 'df'
        if sw1 == 0x6A and sw2 == 0x82:
            return False
        data, sw1, _ = self.tx([cla, 0xA4, 0x00, 0x0C, 0x02, hi, lo])
        return _ok(sw1)

    def select_aid(self, aid: bytes, channel: int = 0, p2: int = 0x04) -> Tuple[List[int], int, int]:
        data, sw1, sw2 = self.tx([_cla(channel), 0xA4, 0x04, p2, len(aid), *list(aid)])
        self.last_select_data = data
        return data, sw1, sw2

    def open_channel_for(self, aid: bytes, p2: int = 0x04) -> Optional[int]:
        """Open a logical channel and select ``aid`` on it. Returns the channel or None."""
        if getattr(self.transport, 'native_channels', False):
            channel = self.transport.open_logical_channel(aid)
            if channel is None:
                self.notes.append(f'The interface could not open a channel to {aid.hex().upper()}')
                return None
            self._channels.append(channel)
            data, sw1, _ = self.select_aid(aid, channel, p2)
            if not _ok(sw1):
                self.last_select_data = []
            return channel
        data, sw1, _ = self.tx([0x00, 0x70, 0x00, 0x00, 0x01])
        if not _ok(sw1) or not data:
            self.notes.append(f'MANAGE CHANNEL open failed (SW={self.last_sw})')
            return None
        channel = data[0]
        if channel and channel not in self._channels:
            self._channels.append(channel)
        _progress(self.progress, f'Opened logical channel {channel}')
        data, sw1, _ = self.select_aid(aid, channel, p2)
        if _ok(sw1):
            return channel
        sw = self.last_sw
        self.close_channel(channel)
        self.last_sw = sw
        return None

    def close_channel(self, channel: int) -> None:
        if channel not in self._channels:
            return
        self._channels.remove(channel)
        self._verified.pop(channel, None)
        if getattr(self.transport, 'native_channels', False):
            self.transport.close_logical_channel(channel)
        else:
            self.tx([0x00, 0x70, 0x80, channel, 0x00])

    def close_channels(self) -> None:
        for channel in list(self._channels):
            self.close_channel(channel)

    def verify_pin(self, pin: str, channel: int) -> bool:
        """Backward-compatible PIN1 VERIFY."""
        return self.verify_key(PIN1_REF, pin, channel, kind='pin')

    def verify_auth(self, auth: CardAuth, channel: int) -> None:
        if auth.pin:
            self.verify_key(PIN1_REF, auth.pin, channel, kind='pin')
        if auth.pin2:
            self.verify_key(PIN2_REF, auth.pin2, channel, kind='pin2')
        if auth.adm:
            self.verify_key(auth.adm_ref, auth.adm, channel, kind='adm')

    def verify_key(self, key_ref: int, value: str, channel: int, *, kind: str) -> bool:
        done = self._verified.setdefault(channel, set())
        if key_ref in done:
            return True
        if key_ref not in ALLOWED_VERIFY_P2:
            self.notes.append(f'Refused VERIFY with unsupported key ref 0x{key_ref:02X}.')
            return False
        try:
            body = _encode_verify_payload(value, kind=kind)
        except ValueError as exc:
            self.notes.append(str(exc))
            return False
        label = {'pin': 'PIN1', 'pin2': 'PIN2', 'adm': f'ADM(0x{key_ref:02X})'}.get(kind, kind.upper())
        _progress(self.progress, f'VERIFY {label} on channel {channel} (value not logged)')
        _data, sw1, sw2 = self.tx([_cla(channel), 0x20, 0x00, key_ref, 0x08, *body], secret=True)
        if _ok(sw1):
            done.add(key_ref)
            return True
        if sw1 == 0x63 and (sw2 & 0xF0) == 0xC0:
            self.notes.append(
                f'{label} VERIFY failed (SW={self.last_sw}); {sw2 & 0x0F} tries remaining. '
                'Protected files stay unread.')
        else:
            self.notes.append(f'{label} VERIFY did not succeed (SW={self.last_sw}). Protected files stay unread.')
        return False

    def store_data(self, payload: bytes, channel: int) -> Tuple[List[int], str]:
        cla = 0x80 | _cla(channel)
        data, _sw1, _sw2 = self.tx([cla, 0xE2, 0x91, 0x00, len(payload), *payload, 0x00])
        return data, self.last_sw

    # ---- reading -----------------------------------------------------
    def read_ef(self, fid_text: str, parent_key: str, app: str, channel: int,
                spec: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        spec = spec or {}
        key = f'{parent_key}/{fid_text}'
        name = file_name_for(key) or spec.get('name') or f'EF_{fid_text}'
        fid = int(fid_text, 16)
        select_data, sw1, sw2 = self._select_ef(fid, channel)
        record: Dict[str, Any] = {
            'key': key, 'file_id': fid_text, 'name': name, 'parent': parent_key, 'application': app,
            'type': 'EF', 'channel': channel, 'sw': self.last_sw,
        }
        if sw1 == 0x6A and sw2 == 0x82:
            record['read_status'] = 'missing'
            return record
        if not _ok(sw1):
            record['read_status'] = 'missing' if sw1 in (0x6A, 0x6B) else 'error'
            record['notes'] = f'SELECT failed SW={self.last_sw}'
            return record
        fcp = parse_fcp(bytes(select_data))
        if fcp.get('file_id') and fcp['file_id'] != fid_text:
            record['read_status'] = 'missing'
            record['notes'] = f'Card answered with {fcp["file_id"]}'
            return record
        structure = fcp.get('structure') or spec.get('structure') or 'transparent'
        record['structure'] = structure
        for field in ('length', 'record_size', 'num_records', 'sfi'):
            if fcp.get(field) is not None:
                record[field] = fcp[field]
        record['fcp_hex'] = bytes(select_data).hex().upper() if select_data else ''
        if structure == 'df':
            record['type'] = 'DF'
            record['read_status'] = 'ok'
            return record
        _progress(self.progress, f'Reading {name} ({key})')
        if structure == 'ber_tlv':
            record['read_status'] = 'ok'
            record['content_note'] = 'BER-TLV EF: structure and size read, content not retrieved'
            return record
        if structure in ('linear_fixed', 'cyclic'):
            record['access_type'] = 'RECORD'
            content, status, records = self._read_records(
                channel, record.get('record_size') or spec.get('record_size') or 0,
                record.get('num_records') or spec.get('num_records') or 0)
        else:
            record['access_type'] = 'BINARY'
            content, status = self._read_binary(channel, int(record.get('length') or spec.get('length') or 0))
            records = []
        record['read_status'] = status
        record['sw'] = self.last_sw
        if content:
            record['content_hex'] = content.hex().upper()
            if structure == 'transparent':
                record['length'] = len(content)
        if records:
            record['records_hex'] = [item.hex().upper() for item in records]
            record['num_records'] = len(records)
            record['record_size'] = len(records[0])
        if status == 'access_denied':
            _progress(self.progress, f'  {name} exists, READ refused (protected)')
        elif status == 'ok':
            shown = redact_file_for_display(record).get('content_hex', '')
            _progress(self.progress, f'  {name}: {structure} {shown[:40]}')
        return record

    def _select_ef(self, fid: int, channel: int) -> Tuple[List[int], int, int]:
        cla = _cla(channel)
        hi, lo = (fid >> 8) & 0xFF, fid & 0xFF
        data, sw1, sw2 = self.tx([cla, 0xA4, self._p1_ef, 0x04, 0x02, hi, lo])
        if _ok(sw1) or (sw1 == 0x6A and sw2 == 0x82) or self._p1_ef == 0x00:
            return data, sw1, sw2
        # The card does not support "EF under current DF"; use plain select by file ID from now on.
        self._p1_ef = 0x00
        return self.tx([cla, 0xA4, 0x00, 0x04, 0x02, hi, lo])

    def _read_binary(self, channel: int, length: int) -> Tuple[bytes, str]:
        cla = _cla(channel)
        buf = bytearray()
        offset = 0
        cap = length if length > 0 else 4096
        while offset < cap:
            chunk = min(0xFF, cap - offset) if length else 0xFF
            data, sw1, sw2 = self.tx([cla, 0xB0, (offset >> 8) & 0x7F, offset & 0xFF, chunk])
            if sw1 == 0x69 and sw2 == 0x82:
                return bytes(buf), 'access_denied'
            if not _ok(sw1) or not data:
                break
            buf.extend(data)
            offset += len(data)
            if not length and len(data) < chunk:
                break
        if buf or length == 0:
            return bytes(buf), 'ok'
        return bytes(buf), 'error'

    def _read_records(self, channel: int, record_size: int, num_records: int):
        cla = _cla(channel)
        records: List[bytes] = []
        limit = num_records if num_records > 0 else 254
        le = record_size if 0 < record_size <= 255 else 0
        for number in range(1, limit + 1):
            data, sw1, sw2 = self.tx([cla, 0xB2, number, 0x04, le])
            if sw1 == 0x69 and sw2 == 0x82:
                return b''.join(records), 'access_denied', records
            if sw1 == 0x6A and sw2 == 0x83:
                break
            if not _ok(sw1) or not data:
                if records:
                    break
                return b'', 'error', records
            records.append(bytes(data))
        return b''.join(records), 'ok' if records else 'error', records


def parse_fcp(data: bytes) -> Dict[str, Any]:
    """Parse an ETSI TS 102 221 FCP template (tag 62)."""
    info: Dict[str, Any] = {}
    if not data or data[0] != 0x62:
        return info
    for tag, value in _iter_tlvs(_tlv_value(data)):
        if tag == 0x82 and value:
            info.update(_decode_file_descriptor(value))
        elif tag == 0x80 and value:
            info['length'] = int.from_bytes(value, 'big')
        elif tag == 0x81 and value and 'length' not in info:
            info['total_size'] = int.from_bytes(value, 'big')
        elif tag == 0x83 and len(value) == 2:
            info['file_id'] = value.hex().upper()
        elif tag == 0x84 and value:
            info['aid'] = value.hex().upper()
        elif tag == 0x88:
            info['sfi'] = (value[0] >> 3) if value else None
    return info


def _decode_file_descriptor(value: bytes) -> Dict[str, Any]:
    first = value[0]
    out: Dict[str, Any] = {'type': 'EF'}
    if first & 0x3F == 0x38:
        return {'structure': 'df', 'type': 'DF'}
    if first & 0x3F == 0x39:
        out['structure'] = 'ber_tlv'
        return out
    out['structure'] = {0x01: 'transparent', 0x02: 'linear_fixed', 0x06: 'cyclic'}.get(first & 0x07, 'transparent')
    if out['structure'] in ('linear_fixed', 'cyclic') and len(value) >= 5:
        out['record_size'] = int.from_bytes(value[2:4], 'big')
        out['num_records'] = value[4]
    return out


def _parse_dir_applications(records) -> List[Tuple[str, str]]:
    """(AID, label) pairs from EF_DIR record hex strings."""
    found: List[Tuple[str, str]] = []
    if not records:
        return found
    if isinstance(records, str):
        records = [records]
    for record_hex in records:
        if not record_hex or not isinstance(record_hex, str):
            continue
        try:
            raw = bytes.fromhex(record_hex.replace(' ', ''))
        except ValueError:
            continue
        body = _tlv_value(raw) if raw and raw[0] == 0x61 else raw
        aid = label = ''
        for tag, value in _iter_tlvs(body):
            if tag == 0x4F:
                aid = value.hex().upper()
            elif tag == 0x50:
                label = value.decode('ascii', errors='replace').strip()
        if aid:
            found.append((aid, label))
    return found


def _cla(channel: int) -> int:
    """ISO 7816-4 class byte for logical channels 0-19, no secure messaging."""
    if 0 <= channel <= 3:
        return channel
    if 4 <= channel <= 19:
        return 0x40 | (channel - 4)
    raise RuntimeError(f'Unsupported logical channel {channel}')


def _ok(sw1: int) -> bool:
    return sw1 in (0x90, 0x91)


def _progress(progress: ProgressFn, message: str) -> None:
    if progress:
        progress(message)


def _tlv_value(data: bytes) -> bytes:
    if len(data) < 2:
        return b''
    length = data[1]
    start = 2
    if length & 0x80:
        count = length & 0x7F
        if count == 0 or len(data) < 2 + count:
            return b''
        length = int.from_bytes(data[2:2 + count], 'big')
        start = 2 + count
    return data[start:start + length]


def _iter_tlvs(data: bytes):
    index = 0
    while index + 1 < len(data):
        tag = data[index]
        if tag in (0xFF, 0x00):
            break
        length = data[index + 1]
        start = index + 2
        if length & 0x80:
            count = length & 0x7F
            if count == 0 or index + 2 + count > len(data):
                break
            length = int.from_bytes(data[index + 2:index + 2 + count], 'big')
            start = index + 2 + count
        value = data[start:start + length]
        if len(value) < length:
            break
        yield tag, value
        index = start + length
