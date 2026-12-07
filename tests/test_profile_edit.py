"""Tests for offline profile content editing."""

import json
from pathlib import Path

import pytest

from src.baseline import serialize_profile
from src.profile_reader import detect_format_and_read
from src.profile_edit import (
    ProfileEditError,
    apply_patch,
    describe_edit_target,
    is_editable,
    load_patch,
    set_file_content,
    summarize_patch_results,
    validate_file_content,
)
from tests.synthetic import build_profile


def test_set_transparent_content():
    profile = build_profile()
    set_file_content(profile, 'ADF.USIM/6F3E', content_hex='a1b2')
    record = profile.files['ADF.USIM/6F3E']
    assert record['content_hex'] == 'A1B2'
    assert record['length'] == 2
    assert getattr(profile, 'edited', False) is True


def test_set_record_content():
    profile = build_profile()
    records = ['11' * 20, '22' * 20, '33' * 20, '44' * 20, '55' * 20]
    set_file_content(profile, 'ADF.USIM/6FC5', records_hex=records)
    record = profile.files['ADF.USIM/6FC5']
    assert record['records_hex'] == [item.upper() for item in records]
    assert record['num_records'] == 5
    assert record['length'] == 100


def test_split_content_hex_into_records_when_record_size_known():
    profile = build_profile()
    set_file_content(profile, 'ADF.USIM/6FC6', content_hex=('AA' * 8) * 10)
    record = profile.files['ADF.USIM/6FC6']
    assert record['num_records'] == 10
    assert all(len(item) == 16 for item in record['records_hex'])


def test_refuse_unknown_key():
    profile = build_profile()
    with pytest.raises(ProfileEditError, match='not found'):
        set_file_content(profile, 'ADF.USIM/6F99', content_hex='FFFF')


def test_refuse_sensitive_key():
    profile = build_profile()
    with pytest.raises(ProfileEditError, match='[Ss]ecret|[Ss]ensitive'):
        set_file_content(profile, 'ADF.USIM/6F08', content_hex='00' * 17)


def test_refuse_invalid_hex():
    profile = build_profile()
    with pytest.raises(ProfileEditError, match='hex'):
        set_file_content(profile, 'ADF.USIM/6F3E', content_hex='GG')


def test_refuse_df():
    profile = build_profile()
    with pytest.raises(ProfileEditError):
        set_file_content(profile, 'ADF.USIM', content_hex='FFFF')


def test_apply_patch_partial_failure():
    profile = build_profile()
    patch = {
        'format': 'esim-profile-inspector/edits/1',
        'edits': [
            {'key': 'ADF.USIM/6F3E', 'content_hex': 'BEEF'},
            {'key': 'ADF.USIM/6F08', 'content_hex': '00' * 17},
            {'key': 'MISSING', 'content_hex': 'FFFF'},
        ],
    }
    results = apply_patch(profile, patch)
    assert results[0]['ok'] is True
    assert results[1]['ok'] is False
    assert results[2]['ok'] is False
    assert profile.files['ADF.USIM/6F3E']['content_hex'] == 'BEEF'


def test_round_trip_serialize_load(tmp_path: Path):
    profile = build_profile()
    set_file_content(profile, 'ADF.USIM/6F3E', content_hex='CAFE')
    path = tmp_path / 'edited.json'
    path.write_text(json.dumps(serialize_profile(profile), indent=2), encoding='utf-8')
    loaded = detect_format_and_read(str(path))
    assert loaded.files['ADF.USIM/6F3E']['content_hex'] == 'CAFE'


def test_load_patch(tmp_path: Path):
    path = tmp_path / 'edits.json'
    path.write_text(json.dumps({
        'edits': [{'key': 'ADF.USIM/6F3E', 'content_hex': 'FFFF'}],
    }), encoding='utf-8')
    patch = load_patch(str(path))
    assert patch['edits'][0]['key'] == 'ADF.USIM/6F3E'


def test_is_editable_and_describe():
    profile = build_profile()
    assert is_editable(profile, 'ADF.USIM/6F3E') is True
    assert is_editable(profile, 'ADF.USIM/6F08') is False
    assert is_editable(profile, 'ADF.USIM') is False
    info = describe_edit_target(profile, 'ADF.USIM/6FC5')
    assert info['editable'] is True
    assert info['mode'] == 'records'
    assert info['record_size'] == 20


def test_validate_file_content_without_mutating():
    profile = build_profile()
    before = profile.files['ADF.USIM/6F3E']['content_hex']
    ok, message = validate_file_content(profile, 'ADF.USIM/6F3E', content_hex='ZZ')
    assert ok is False
    assert 'hex' in message.lower()
    assert profile.files['ADF.USIM/6F3E']['content_hex'] == before
    ok, message = validate_file_content(profile, 'ADF.USIM/6F3E', content_hex='BEEF')
    assert ok is True
    assert '2 bytes' in message


def test_summarize_patch_results_and_edited_keys():
    profile = build_profile()
    results = apply_patch(profile, {
        'edits': [
            {'key': 'ADF.USIM/6F3E', 'content_hex': 'BEEF'},
            {'key': 'ADF.USIM/6F08', 'content_hex': '00' * 17},
        ],
    })
    summary = summarize_patch_results(results)
    assert summary['ok'] == 1
    assert summary['failed'] == 1
    assert 'ADF.USIM/6F08' in summary['failed_keys']
    assert 'ADF.USIM/6F3E' in getattr(profile, 'edited_keys', set())
