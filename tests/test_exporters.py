"""Report exports: every format is written, differences are marked, secrets never leak."""

import json
import zipfile

import pytest

from src import app_service as svc
from src.diff import compare
from src.exporters import FORMATS, SecretLeakError, check_no_secrets, export, to_markdown
from tests.synthetic import FAKE_SECRET, build_profile


@pytest.fixture
def report():
    profile = build_profile()
    profile.files['ADF.USIM/6F3E']['content_hex'] = '0102'
    profile.files.pop('ADF.USIM/6FC6')
    profile.file_records = [rec for rec in profile.file_records if rec['key'] != 'ADF.USIM/6FC6']
    profile.files['ADF.USIM/6F08']['content_hex'] = '07' + '11' * 16
    return svc.make_report(profile, compare(build_profile(), profile, baseline_label='synthetic'))


def _all_text(path):
    if path.suffix in ('.xlsx', '.docx', '.pptx'):
        with zipfile.ZipFile(path) as archive:
            return ''.join(archive.read(name).decode('utf-8', 'replace') for name in archive.namelist()
                           if name.endswith('.xml'))
    return path.read_text(encoding='utf-8')


@pytest.mark.parametrize('fmt', list(FORMATS))
def test_every_format_is_written_without_secrets(report, tmp_path, fmt):
    written = export(report, str(tmp_path / f'report.{fmt}'), fmt)
    assert written and all(path.exists() and path.stat().st_size > 0 for path in written)
    text = ''.join(_all_text(path) for path in written)
    assert FAKE_SECRET not in text
    assert '11' * 16 not in text
    assert 'DIFFERS' in text
    assert '6FC6' in text


def test_markdown_marks_differences(report):
    text = to_markdown(report)
    assert '| − |' in text or '| −' in text
    assert '≠' in text
    assert 'secret mismatch' in text
    assert '**' in text  # differing bytes are bold
    assert 'Test profile (baseline)' in text
    assert 'Readout profile' in text
    assert 'Differences — test profile vs readout' in text
    assert 'In test profile, missing in readout' in text or 'Differs:' in text
    assert '## Result summary' in text
    assert 'Passed' in text and 'Not fit' in text


def test_json_export_is_machine_readable(report, tmp_path):
    path = export(report, str(tmp_path / 'r.json'), 'json')[0]
    data = json.loads(path.read_text(encoding='utf-8'))
    assert data['comparison']['verdict'] == 'DIFFERS'
    assert data['comparison']['verdict_label'] == 'Not fit'
    assert data['comparison']['summary']
    assert any(item['label'] == 'Not fit' for item in data['comparison']['summary'])
    assert data['sides']['test_profile_label'] == 'Test profile (baseline)'
    assert data['comparison']['sides']['readout_label'] == 'Readout profile'
    assert data['comparison']['difference_rows']
    assert any(row.get('difference') for row in data['comparison']['difference_rows'])
    marks = {row['key']: row['mark'] for row in data['comparison']['rows']}
    assert marks['ADF.USIM/6FC6'] == '−'
    assert marks['ADF.USIM/6F3E'] == '≠'
    assert marks['ADF.USIM/6F08'] == '■'


def test_differences_only_filters_all_files_section(report, tmp_path):
    filtered = svc.make_report(report.profile, report.diff, differences_only=True)
    text = to_markdown(filtered)
    assert '## Differences only' in text
    assert '## All files' not in text
    path = export(filtered, str(tmp_path / 'diffs.json'), 'json')[0]
    data = json.loads(path.read_text(encoding='utf-8'))
    assert data['differences_only'] is True
    assert data['comparison']['counts'].get('=')  # full counts
    assert all(row['mark'] in ('≠', '−', '+', '■') for row in data['comparison']['rows'])
    assert all(row['mark'] != '=' for row in data['comparison']['rows'])
    assert FAKE_SECRET not in path.read_text()


def test_csv_export_writes_summary_and_inventory(report, tmp_path):
    written = export(report, str(tmp_path / 'r.csv'), 'csv')
    names = sorted(path.name for path in written)
    assert names == ['r.csv', 'r_differences.csv', 'r_inventory.csv', 'r_summary.csv']
    diffs = (tmp_path / 'r_differences.csv').read_text(encoding='utf-8-sig')
    assert 'Test profile (baseline)' in diffs
    assert 'Readout profile' in diffs
    assert 'Difference' in diffs
    assert 'ADF.USIM/6FC6' in diffs or '6FC6' in diffs


def test_inventory_only_report(tmp_path):
    report = svc.make_report(build_profile(), None)
    for fmt in FORMATS:
        assert export(report, str(tmp_path / f'inv.{fmt}'), fmt)


def test_leak_check_deletes_a_file_that_contains_a_secret(tmp_path):
    report = svc.make_report(build_profile(), None)
    leaked = tmp_path / 'leak.md'
    spaced = ' '.join(FAKE_SECRET[i:i + 2] for i in range(0, len(FAKE_SECRET), 2))
    leaked.write_text(f'oops {spaced}', encoding='utf-8')
    with pytest.raises(SecretLeakError):
        check_no_secrets(report, [leaked])
    assert not leaked.exists()


def test_export_of_a_profile_with_a_secret_file_passes_the_leak_check(tmp_path):
    report = svc.make_report(build_profile(), compare(build_profile(), build_profile()))
    for fmt in FORMATS:
        text = ''.join(_all_text(path) for path in export(report, str(tmp_path / f'ok.{fmt}'), fmt))
        assert FAKE_SECRET not in text
