"""
Built-in virtual eSIM card for offline testing without hardware.

The virtual card answers the same read APDUs as a real UICC (SELECT, READ,
MANAGE CHANNEL, VERIFY, read-only ES10 STORE DATA). Card writes are never
implemented. Test credentials are fixed and documented; they are never logged.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

try:
    from .profile_reader import ProfileData
    from .transports.simulated import SimulatedCard
except ImportError:
    from profile_reader import ProfileData
    from transports.simulated import SimulatedCard

VIRTUAL_LABEL = 'Virtual eSIM card (built-in)'
VIRTUAL_SOURCE_TOKENS = {'', 'virtual', 'builtin', 'built-in', 'demo-card'}

# Documented test credentials (VERIFY only; never written to the card).
VIRTUAL_PIN1 = '1234'
VIRTUAL_PIN2 = '5678'
VIRTUAL_ADM = '0123456789ABCDEF'
VIRTUAL_ADM_REF = 0x0A

USIM_AID = 'A0000000871002FF49FF0589'
ISIM_AID = 'A0000000871004FF49FF0589'
ISD_R_AID = 'A0000005591010FFFFFFFF8900000100'
# Synthetic stand-in for a key file; exporters must never print it.
VIRTUAL_SECRET = '5A17C3E9B2D4F6081A3C5E7092B4D6F8'
VIRTUAL_EID = '89049032123451234512345678901235'


def dir_record(aid: str, label: str) -> str:
    aid_b, label_b = bytes.fromhex(aid), label.encode()
    inner = bytes([0x4F, len(aid_b)]) + aid_b + bytes([0x50, len(label_b)]) + label_b
    record = bytes([0x61, len(inner)]) + inner
    return (record + b'\xFF' * (33 - len(record))).hex().upper()


def _ef(profile: ProfileData, key: str, fid: str, app: str, structure: str,
        content: Optional[str] = None, records=None, record_size=None,
        *, verify_ref: Optional[int] = None, sensitive: bool = False) -> None:
    data: Dict[str, Any] = {
        'key': key, 'file_id': fid, 'application': app, 'structure': structure, 'read_status': 'ok',
    }
    if records is not None:
        data.update(records_hex=records, record_size=record_size, num_records=len(records),
                    length=record_size * len(records), access_type='RECORD')
    else:
        data.update(content_hex=content, length=len(content) // 2, access_type='BINARY')
    if verify_ref is not None:
        data['verify_ref'] = int(verify_ref)
        data['access_denied_until_verify'] = True
    if sensitive:
        data['sensitive'] = True
    profile.add_file(fid, data)


def build_virtual_profile(*, include_isim: bool = True, include_euicc: bool = True) -> ProfileData:
    """TS.48-shaped virtual profile used by the built-in card."""
    profile = ProfileData()
    profile.source_type = 'virtual'
    profile.source_path = VIRTUAL_LABEL
    profile.interface = 'virtual'
    profile.complete = True
    profile.add_file('3F00', {'key': 'MF', 'type': 'MF', 'structure': 'df', 'read_status': 'ok'})
    _ef(profile, 'MF/2FE2', '2FE2', 'MF', 'transparent', '98001032547698103214')
    dir_records = [dir_record(USIM_AID, 'USIM')]
    if include_isim:
        dir_records.append(dir_record(ISIM_AID, 'ISIM'))
    dir_records += ['FF' * 33] * (4 - len(dir_records))
    _ef(profile, 'MF/2F00', '2F00', 'MF', 'linear_fixed', records=dir_records, record_size=33)
    profile.add_file('7F10', {'key': 'MF/7F10', 'type': 'DF', 'structure': 'df', 'read_status': 'ok'})
    _ef(profile, 'MF/7F10/6F3A', '6F3A', 'TELECOM', 'linear_fixed',
        records=['FF' * 30] * 2, record_size=30)

    profile.add_file('7FD0', {
        'key': 'ADF.USIM', 'type': 'ADF', 'structure': 'df', 'aid': USIM_AID,
        'application': 'USIM', 'read_status': 'ok',
    })
    _ef(profile, 'ADF.USIM/6F07', '6F07', 'USIM', 'transparent', '080910101032547698')
    _ef(profile, 'ADF.USIM/6F38', '6F38', 'USIM', 'transparent', '9E6B1D9C67000000')
    _ef(profile, 'ADF.USIM/6F3E', '6F3E', 'USIM', 'transparent', 'FFFF')
    _ef(profile, 'ADF.USIM/6F3F', '6F3F', 'USIM', 'transparent', 'FFFF')
    _ef(profile, 'ADF.USIM/6FC5', '6FC5', 'USIM', 'linear_fixed',
        records=['FF' * 20] * 5, record_size=20)
    _ef(profile, 'ADF.USIM/6FC6', '6FC6', 'USIM', 'linear_fixed',
        records=['FF' * 8] * 10, record_size=8)
    # PIN1-gated secret file (content present on the virtual card, locked until VERIFY).
    _ef(profile, 'ADF.USIM/6F08', '6F08', 'USIM', 'transparent', '07' + VIRTUAL_SECRET,
        verify_ref=0x01, sensitive=True)
    profile.add_application('USIM', {
        'aid': USIM_AID, 'in_ef_dir': True, 'selected': True, 'channel': 0,
    })

    if include_isim:
        profile.add_file('7FB0', {
            'key': 'ADF.ISIM', 'type': 'ADF', 'structure': 'df', 'aid': ISIM_AID,
            'application': 'ISIM', 'read_status': 'ok',
        })
        _ef(profile, 'ADF.ISIM/6F02', '6F02', 'ISIM', 'transparent', '8007' + '696D7069406E6574')
        _ef(profile, 'ADF.ISIM/6F04', '6F04', 'ISIM', 'linear_fixed',
            records=['FF' * 16] * 2, record_size=16)
        _ef(profile, 'ADF.ISIM/6F07', '6F07', 'ISIM', 'transparent', 'FF',
            verify_ref=VIRTUAL_ADM_REF)
        profile.add_application('ISIM', {
            'aid': ISIM_AID, 'in_ef_dir': True, 'selected': True, 'channel': 1,
        })

    if include_euicc:
        eid = bytes.fromhex('5A10' + VIRTUAL_EID)
        eid_resp = bytes([0xBF, 0x3E, len(eid)]) + eid
        info1_body = bytes.fromhex('820302020004')
        info1 = bytes([0xBF, 0x20, len(info1_body)]) + info1_body
        iccid = bytes.fromhex('5A0A98001032547698103214')
        state = bytes.fromhex('9F700101')
        name = b'TS48 virtual'
        entry = iccid + state + bytes([0x92, len(name)]) + name
        e3 = bytes([0xE3, len(entry)]) + entry
        a0 = bytes([0xA0, len(e3)]) + e3
        profiles = bytes([0xBF, 0x2D, len(a0)]) + a0
        profile.euicc = {
            'isd_r_aid': ISD_R_AID,
            'eid_raw': eid_resp.hex().upper(),
            'euicc_info1_raw': info1.hex().upper(),
            'profiles_raw': profiles.hex().upper(),
        }
    profile.warnings.append(
        'Virtual test credentials: PIN1=1234, PIN2=5678, ADM=0123456789ABCDEF (ref 0x0A). '
        'Values are never logged or exported.'
    )
    return profile


def open_virtual_card(**kwargs) -> SimulatedCard:
    """Open the built-in virtual eSIM as a SimulatedCard transport."""
    profile = build_virtual_profile(**kwargs)
    card = SimulatedCard(profile, label=VIRTUAL_LABEL)
    card.description = VIRTUAL_LABEL
    card.accept_credentials = {
        0x01: VIRTUAL_PIN1,
        0x02: VIRTUAL_PIN2,
        VIRTUAL_ADM_REF: VIRTUAL_ADM,
    }
    return card


def is_virtual_source(value: Optional[str]) -> bool:
    text = (value or '').strip().lower()
    return text in VIRTUAL_SOURCE_TOKENS


__all__ = [
    'VIRTUAL_LABEL', 'VIRTUAL_PIN1', 'VIRTUAL_PIN2', 'VIRTUAL_ADM', 'VIRTUAL_ADM_REF',
    'VIRTUAL_SECRET', 'build_virtual_profile', 'open_virtual_card', 'is_virtual_source',
]
