"""
A small, fully synthetic TS.48-shaped profile for deterministic tests.

It carries the verified TS.48 v7 points (GID1/GID2 FFFF, PNN 5x20 FF, OPL 10x8 FF,
ISIM AID in EF_DIR) and one secret file whose content is a made-up test value, not a
value from any official workbook.
"""

from src.profile_reader import ProfileData
from src.transports.simulated import SimulatedCard

USIM_AID = 'A0000000871002FF49FF0589'
ISIM_AID = 'A0000000871004FF49FF0589'
ISD_R_AID = 'A0000005591010FFFFFFFF8900000100'
# Synthetic stand-in for a key file; the exporters must never print it.
FAKE_SECRET = '5A17C3E9B2D4F6081A3C5E7092B4D6F8'
FAKE_EID = '89049032123451234512345678901235'


def dir_record(aid: str, label: str) -> str:
    aid_b, label_b = bytes.fromhex(aid), label.encode()
    inner = bytes([0x4F, len(aid_b)]) + aid_b + bytes([0x50, len(label_b)]) + label_b
    record = bytes([0x61, len(inner)]) + inner
    return (record + b'\xFF' * (33 - len(record))).hex().upper()


def _ef(profile, key, fid, app, structure, content=None, records=None, record_size=None):
    data = {'key': key, 'file_id': fid, 'application': app, 'structure': structure, 'read_status': 'ok'}
    if records is not None:
        data.update(records_hex=records, record_size=record_size, num_records=len(records),
                    length=record_size * len(records), access_type='RECORD')
    else:
        data.update(content_hex=content, length=len(content) // 2, access_type='BINARY')
    profile.add_file(fid, data)


def build_profile(include_isim: bool = True) -> ProfileData:
    p = ProfileData()
    p.source_type = 'synthetic'
    p.complete = True
    p.add_file('3F00', {'key': 'MF', 'type': 'MF', 'structure': 'df', 'read_status': 'ok'})
    _ef(p, 'MF/2FE2', '2FE2', 'MF', 'transparent', '98001032547698103214')
    dir_records = [dir_record(USIM_AID, 'USIM')]
    if include_isim:
        dir_records.append(dir_record(ISIM_AID, 'ISIM'))
    dir_records += ['FF' * 33] * (4 - len(dir_records))
    _ef(p, 'MF/2F00', '2F00', 'MF', 'linear_fixed', records=dir_records, record_size=33)
    p.add_file('7F10', {'key': 'MF/7F10', 'type': 'DF', 'structure': 'df', 'read_status': 'ok'})
    _ef(p, 'MF/7F10/6F3A', '6F3A', 'TELECOM', 'linear_fixed', records=['FF' * 30] * 2, record_size=30)

    p.add_file('7FD0', {'key': 'ADF.USIM', 'type': 'ADF', 'structure': 'df', 'aid': USIM_AID,
                        'application': 'USIM', 'read_status': 'ok'})
    _ef(p, 'ADF.USIM/6F07', '6F07', 'USIM', 'transparent', '080910101032547698')
    _ef(p, 'ADF.USIM/6F38', '6F38', 'USIM', 'transparent', '9E6B1D9C67000000')
    _ef(p, 'ADF.USIM/6F3E', '6F3E', 'USIM', 'transparent', 'FFFF')
    _ef(p, 'ADF.USIM/6F3F', '6F3F', 'USIM', 'transparent', 'FFFF')
    _ef(p, 'ADF.USIM/6FC5', '6FC5', 'USIM', 'linear_fixed', records=['FF' * 20] * 5, record_size=20)
    _ef(p, 'ADF.USIM/6FC6', '6FC6', 'USIM', 'linear_fixed', records=['FF' * 8] * 10, record_size=8)
    _ef(p, 'ADF.USIM/6F08', '6F08', 'USIM', 'transparent', '07' + FAKE_SECRET)
    p.add_application('USIM', {'aid': USIM_AID, 'in_ef_dir': True, 'selected': True, 'channel': 0})

    if include_isim:
        p.add_file('7FB0', {'key': 'ADF.ISIM', 'type': 'ADF', 'structure': 'df', 'aid': ISIM_AID,
                            'application': 'ISIM', 'read_status': 'ok'})
        _ef(p, 'ADF.ISIM/6F02', '6F02', 'ISIM', 'transparent', '8007' + '696D7069406E6574')
        _ef(p, 'ADF.ISIM/6F04', '6F04', 'ISIM', 'linear_fixed', records=['FF' * 16] * 2, record_size=16)
        p.add_application('ISIM', {'aid': ISIM_AID, 'in_ef_dir': True, 'selected': True, 'channel': 1})
    return p


def euicc_raw() -> dict:
    eid = bytes.fromhex('5A10' + FAKE_EID)
    eid_resp = bytes([0xBF, 0x3E, len(eid)]) + eid
    info1_body = bytes.fromhex('820302020004')
    info1 = bytes([0xBF, 0x20, len(info1_body)]) + info1_body
    iccid = bytes.fromhex('5A0A98001032547698103214')
    state = bytes.fromhex('9F700101')
    name = b'TS48 test'
    entry = iccid + state + bytes([0x92, len(name)]) + name
    e3 = bytes([0xE3, len(entry)]) + entry
    a0 = bytes([0xA0, len(e3)]) + e3
    profiles = bytes([0xBF, 0x2D, len(a0)]) + a0
    return {'isd_r_aid': ISD_R_AID, 'eid_raw': eid_resp.hex().upper(),
            'euicc_info1_raw': info1.hex().upper(), 'profiles_raw': profiles.hex().upper()}


def simulated_card(profile: ProfileData = None, euicc: bool = True) -> SimulatedCard:
    profile = profile or build_profile()
    if euicc:
        profile.euicc = euicc_raw()
    return SimulatedCard(profile, label='synthetic')
