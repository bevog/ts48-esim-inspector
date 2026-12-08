"""Difference marks and verdicts of the file-by-file comparison."""

import json

import pytest

from src import app_service as svc
from src.diff import (SUMMARY_LABELS, VERDICT_DIFFERS, VERDICT_INCOMPLETE, VERDICT_MATCH,
                      VERDICT_SUMMARY_LABELS, compare)
from tests.synthetic import FAKE_SECRET, build_profile


def rows_by_key(result):
    return {row.key: row for row in result.rows}


def test_reference_compared_with_itself_matches():
    result = compare(build_profile(), build_profile(), baseline_label='synthetic')
    assert result.verdict == VERDICT_MATCH
    marks = {row.mark for row in result.rows}
    assert marks <= {'=', '■'}
    assert rows_by_key(result)['ADF.USIM/6F08'].status == 'secret match'
    assert not result.differences()


@pytest.mark.parametrize('key', ['ADF.USIM/6FC5', 'ADF.USIM/6FC6', 'ADF.USIM/6F3E', 'ADF.USIM/6F3F'])
def test_missing_critical_file_is_missing_not_an_ff_match(key):
    profile = build_profile()
    profile.files.pop(key)
    profile.file_records = [rec for rec in profile.file_records if rec['key'] != key]
    result = compare(build_profile(), profile)
    row = rows_by_key(result)[key]
    assert row.mark == '−'
    assert row.status == 'missing'
    assert row.critical
    assert result.verdict == VERDICT_DIFFERS


def test_file_reported_missing_by_card_is_missing():
    profile = build_profile()
    profile.files['ADF.USIM/6FC6'].update(read_status='missing', records_hex=None, sw='6A82')
    result = compare(build_profile(), profile)
    assert rows_by_key(result)['ADF.USIM/6FC6'].mark == '−'


def test_missing_isim_is_reported_missing():
    result = compare(build_profile(), build_profile(include_isim=False))
    by_key = rows_by_key(result)
    assert by_key['ADF.ISIM'].mark == '−'
    assert by_key['ADF.ISIM/6F02'].mark == '−'
    isim = next(app for app in result.applications if app['application'] == 'ISIM')
    assert isim['mark'] == '−'
    assert by_key['MF/2F00'].mark == '≠'
    assert result.verdict == VERDICT_DIFFERS


def test_changed_byte_is_marked_with_its_offset():
    profile = build_profile()
    records = list(profile.files['ADF.USIM/6FC5']['records_hex'])
    records[2] = '00' + records[2][2:]
    profile.files['ADF.USIM/6FC5']['records_hex'] = records
    row = rows_by_key(compare(build_profile(), profile))['ADF.USIM/6FC5']
    assert row.mark == '≠'
    assert row.diff_bytes == [40]
    assert row.diff_records == [3]


def test_structure_difference_is_marked():
    profile = build_profile()
    profile.files['ADF.USIM/6F3E'].update(content_hex='FFFFFF', length=3)
    row = rows_by_key(compare(build_profile(), profile))['ADF.USIM/6F3E']
    assert row.mark == '≠'


def test_extra_file_against_complete_and_partial_baseline():
    profile = build_profile()
    profile.add_file('6F99', {'key': 'ADF.USIM/6F99', 'application': 'USIM', 'structure': 'transparent',
                              'content_hex': '00', 'length': 1, 'read_status': 'ok'})
    assert rows_by_key(compare(build_profile(), profile))['ADF.USIM/6F99'].mark == '+'
    partial = build_profile()
    partial.complete = False
    result = compare(partial, profile)
    assert rows_by_key(result)['ADF.USIM/6F99'].mark == '·'


def test_unreadable_file_is_locked_not_missing():
    profile = build_profile()
    profile.files['ADF.USIM/6F07'].update(read_status='access_denied', content_hex=None, sw='6982')
    row = rows_by_key(compare(build_profile(), profile))['ADF.USIM/6F07']
    assert row.mark == '🔒'


def test_secret_mismatch_never_exposes_values():
    profile = build_profile()
    profile.files['ADF.USIM/6F08']['content_hex'] = '07' + '00' * 16
    result = compare(build_profile(), profile)
    row = rows_by_key(result)['ADF.USIM/6F08']
    assert row.mark == '■'
    assert row.status == 'secret mismatch'
    assert result.verdict == VERDICT_DIFFERS
    text = json.dumps(result.to_dict())
    assert FAKE_SECRET not in text
    assert '00' * 16 not in text


def test_secret_not_provided():
    profile = build_profile()
    profile.files['ADF.USIM/6F08'].update(content_hex=None, read_status='access_denied')
    row = rows_by_key(compare(build_profile(), profile))['ADF.USIM/6F08']
    assert row.mark == '■'
    assert 'not provided' in row.status


def test_summary_baseline_never_claims_a_full_match():
    result = svc.run_compare(build_profile(), 'ts48', variant='summary')
    assert result.verdict != VERDICT_MATCH
    assert result.verdict in (VERDICT_INCOMPLETE, VERDICT_DIFFERS)


def test_result_summary_uses_passed_and_not_fit_labels():
    profile = build_profile()
    profile.files['ADF.USIM/6F3E']['content_hex'] = '0000'
    result = compare(build_profile(), profile)
    assert result.verdict == VERDICT_DIFFERS
    labels = {item['label']: item['count'] for item in result.summary()}
    assert labels.get('Not fit', 0) >= 1
    assert labels.get('Passed', 0) >= 1
    assert 'Passed' in SUMMARY_LABELS.values() and 'Not fit' in SUMMARY_LABELS.values()
    payload = result.to_dict()
    assert payload['verdict_label'] == VERDICT_SUMMARY_LABELS[VERDICT_DIFFERS]
    assert payload['summary_text'].startswith('Not fit')
    assert any(item['label'] == 'Not fit' for item in payload['summary'])


def test_variant_fit_picks_the_closest_baseline():
    close = build_profile()
    far = build_profile(include_isim=False)
    from src.diff import fit_variants
    result = fit_variants([('far', far), ('close', close)], build_profile())
    assert result.baseline_label == 'close'
    assert result.variant_fit[0]['best'] and result.variant_fit[0]['baseline'] == 'close'
    assert 'Best fit' in result.variant_fit[0]['fit_label']
    assert any(item.get('fit_label') == 'Not fit' for item in result.variant_fit[1:])
