"""SAIP package decoding and text dumps.

The official TS.48 packages are not part of this repository. Tests that need one run
only when ``TS48_PACKAGE`` points at a TS.48 SAIP .der/.zip and pySim can be loaded
(``PYSIM_PATH``); otherwise they are skipped.
"""

import json
import os

import pytest

from src import saip
from src.diff import VERDICT_MATCH, compare
from src.profile_reader import ProfileData, detect_format_and_read, read_text_dump


def test_builtin_decoder_lists_profile_elements_and_variant():
    der = bytes.fromhex('A000' 'B000' 'BF1300' 'A700' 'AA00')
    profile = ProfileData()
    saip._builtin_decode(der, profile)
    assert profile.package['pe_types'] == ['header', 'mf', 'usim', 'rfm', 'end']
    assert profile.package['variant']['ram_rfm'] is True
    assert 'USIM' in profile.applications
    assert not profile.files


def test_variant_names():
    assert saip.detect_variant(['usim', 'rfm'], ber_tlv=True)['name'] == 'BER-TLV-RAM'
    assert saip.detect_variant(['usim'], ber_tlv=False)['name'] == 'NoBER-TLV-NoRAM'


def test_secret_digest_is_keyed_and_stable_within_the_process():
    first = saip.secret_digest(b'\x01\x02')
    assert first == saip.secret_digest(b'\x01\x02')
    assert first != saip.secret_digest(b'\x01\x03')
    assert '0102' not in first


def test_text_dump_reads_transparent_and_record_files(tmp_path):
    dump = tmp_path / 'dump.txt'
    dump.write_text('\n'.join([
        '# comment',
        '3F00/7FFF/6F3E: FFFF',
        'ADF.USIM/6F3F FFFF',
        *['ADF.USIM/6FC5: ' + 'FF' * 20] * 5,
        'not a file line',
    ]))
    profile = read_text_dump(str(dump))
    assert profile.get('ADF.USIM/6F3E')['content_hex'] == 'FFFF'
    assert profile.get('ADF.USIM/6F3F')['content_hex'] == 'FFFF'
    pnn = profile.get('ADF.USIM/6FC5')
    assert pnn['num_records'] == 5 and pnn['record_size'] == 20
    assert profile.warnings


def test_saved_scan_round_trip(tmp_path):
    from tests.synthetic import build_profile
    from src.baseline import serialize_profile
    path = tmp_path / 'scan.json'
    path.write_text(json.dumps(serialize_profile(build_profile())))
    loaded = detect_format_and_read(str(path))
    result = compare(build_profile(), loaded)
    assert result.verdict == VERDICT_MATCH
    assert '5A17C3E9B2D4F608' not in path.read_text()


PACKAGE = os.environ.get('TS48_PACKAGE')
needs_package = pytest.mark.skipif(not PACKAGE or saip.load_pysim() is None,
                                   reason='Set TS48_PACKAGE and PYSIM_PATH to run against an official package')


@needs_package
def test_official_package_decodes_with_applications_and_critical_files():
    profile = saip.read_package(PACKAGE)
    assert not profile.errors
    assert profile.applications['USIM']['aid'].startswith('A0000000871002')
    assert profile.applications['ISIM']['aid'] == 'A0000000871004FF49FF0589'
    for key in ('ADF.USIM/6F3E', 'ADF.USIM/6F3F', 'ADF.USIM/6FC5', 'ADF.USIM/6FC6', 'MF/2F00'):
        assert profile.get(key) is not None, key
    assert profile.secrets and all(len(value) == 64 for value in profile.secrets.values())


@needs_package
def test_official_package_compared_with_itself_has_no_differences():
    result = compare(saip.read_package(PACKAGE), saip.read_package(PACKAGE))
    assert not result.differences()
    assert result.verdict != 'DIFFERS'
    assert {row.status for row in result.rows if row.mark == '■'} == {'secret match'}
