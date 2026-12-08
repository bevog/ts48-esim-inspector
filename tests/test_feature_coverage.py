"""
Feature coverage for the shipped comparison / usability / PIN-ADM line.

Each test maps to a user-facing capability that must keep working as the project
goes out. Failures here mean a shipped feature regressed or lost its surface.
"""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from src import app_service as svc
from src.baseline import serialize_profile
from src.card_reader import UiccReader, parse_adm_ref, read_profile_from_card
from src.cli import cli
from src.diff import VERDICT_INCOMPLETE, compare
from src.reference_loader import load_reference
from tests.synthetic import FAKE_SECRET, build_profile
from tests.test_card_reader import FakeCard
from tests.test_webapp import post, request, saved_scan, wait_job


def _write(path: Path, profile) -> Path:
    path.write_text(json.dumps(serialize_profile(profile)))
    return path


# ---- Usability ------------------------------------------------------------------

def test_feature_check_setup_and_demo_are_first_class():
    runner = CliRunner()
    setup = runner.invoke(cli, ['check-setup'])
    assert setup.exit_code == 0, setup.output
    assert 'demo sample: available' in setup.output

    demo = runner.invoke(cli, ['demo', '--baseline', 'self'])
    assert demo.exit_code == 0, demo.output
    assert 'MATCH' in demo.output
    assert FAKE_SECRET not in demo.output


# ---- PIN1 / PIN2 / ADM protected reads ------------------------------------------

def test_feature_cli_exposes_pin_pin2_adm_options():
    help_text = CliRunner().invoke(cli, ['validate', '--help']).output
    for flag in ('--pin', '--pin2', '--adm', '--adm-ref'):
        assert flag in help_text
    scan_help = CliRunner().invoke(cli, ['save-scan', '--help']).output
    assert '--pin2' in scan_help and '--adm' in scan_help


def test_feature_cli_validate_accepts_pin2_and_adm_without_leaking(tmp_path):
    source = _write(tmp_path / 'card.json', build_profile())
    out = tmp_path / 'out.json'
    result = CliRunner().invoke(cli, [
        'validate', '--interface', 'simulated', '--opt', f'source={source}',
        '--pin', '1234', '--pin2', '5678', '--adm', '0123456789ABCDEF', '--adm-ref', '0x0A',
        '--baseline', 'file', '--baseline-file', str(source),
        '-o', str(out),
    ])
    # Simulated dumps may leave secret files as "not provided" (exit 2); credentials must still be accepted.
    assert result.exit_code in (0, 2), result.output
    blob = result.output + out.read_text()
    assert '1234' not in blob and '5678' not in blob
    assert '0123456789ABCDEF' not in blob
    assert FAKE_SECRET not in blob


def test_feature_card_auth_unlocks_and_failed_verify_stays_locked():
    unlocked = read_profile_from_card(
        FakeCard(), reference=load_reference(),
        pin='1234', pin2='5678', adm='0123456789ABCDEF', adm_ref='0x0A')
    assert unlocked.get_file('6F08', parent='7FD0')['read_status'] == 'ok'
    assert unlocked.get_file('6F07', parent='7FB0')['read_status'] == 'ok'
    log = '\n'.join(unlocked.raw_data['command_log'])
    assert 'data hidden' in log
    assert '1234' not in log and '5678' not in log and '0123456789ABCDEF' not in log

    locked = read_profile_from_card(FakeCard(accept_wrong=True), reference=load_reference(), pin='1234')
    assert locked.get_file('6F08', parent='7FD0')['read_status'] == 'access_denied'
    assert any('tries remaining' in note for note in locked.warnings)


def test_feature_reader_refuses_non_read_verify_variants():
    reader = UiccReader(FakeCard())
    with pytest.raises(RuntimeError, match='VERIFY'):
        reader.tx([0x00, 0x20, 0xFF, 0x01, 0x08] + [0x12, 0x34, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
    with pytest.raises(RuntimeError, match='VERIFY'):
        reader.tx([0x00, 0x20, 0x00, 0x03, 0x08] + [0] * 8)  # P2 not allow-listed
    with pytest.raises(ValueError):
        parse_adm_ref('0x01')


def test_feature_access_denied_is_incomplete_not_differs():
    base = build_profile()
    profile = build_profile()
    # Non-secret file: lock mark. Secret files use ■ when content is not provided.
    profile.files['ADF.USIM/6F07'].update(read_status='access_denied', content_hex=None, sw='6982')
    diff = compare(base, profile)
    row = next(r for r in diff.rows if r.key == 'ADF.USIM/6F07')
    assert row.mark == '🔒'
    assert diff.verdict == VERDICT_INCOMPLETE
    assert FAKE_SECRET not in json.dumps(diff.to_dict())


# ---- Comparison workflow --------------------------------------------------------

def test_feature_save_scan_batch_validate_and_differences_only(tmp_path):
    good = _write(tmp_path / 'good.json', build_profile())
    bad = _write(tmp_path / 'bad.json', build_profile(include_isim=False))
    saved = tmp_path / 'golden.json'
    runner = CliRunner()

    save = runner.invoke(cli, ['save-scan', '-i', str(good), '-o', str(saved)])
    assert save.exit_code == 0, save.output
    assert FAKE_SECRET not in saved.read_text()

    out_dir = tmp_path / 'batch'
    batch = runner.invoke(cli, [
        'batch-validate', str(good), str(bad),
        '--baseline', 'file', '--baseline-file', str(saved),
        '--out-dir', str(out_dir), '--format', 'json', '--differences-only',
    ])
    assert batch.exit_code == 1, batch.output
    summary = json.loads((out_dir / 'summary.json').read_text())
    assert summary['match'] == 1 and summary['differs'] == 1
    assert summary['passed'] == 1 and summary['not_fit'] == 1
    md = (out_dir / 'summary.md').read_text()
    assert 'Passed (MATCH)' in md and 'Not fit (DIFFERS)' in md

    diff_reports = list(out_dir.glob('*.json'))
    assert any(path.name != 'summary.json' for path in diff_reports)
    for path in diff_reports:
        if path.name == 'summary.json':
            continue
        data = json.loads(path.read_text())
        if data.get('comparison'):
            assert data.get('differences_only') is True
            assert all(row['mark'] != '=' for row in data['comparison']['rows'])
        assert FAKE_SECRET not in path.read_text()


def test_feature_app_service_batch_discovery_and_save_scan(tmp_path):
    a = _write(tmp_path / 'a.json', build_profile())
    (tmp_path / 'notes.txt').write_text('ignore')
    found = svc.discover_batch_inputs([str(tmp_path)])
    assert a.resolve() in [p.resolve() for p in found]
    assert all(p.suffix.lower() in svc.BATCH_INPUT_SUFFIXES for p in found)

    out = tmp_path / 'scan.json'
    written = svc.save_scan(build_profile(), str(out))
    assert written.exists()
    assert FAKE_SECRET not in written.read_text()


# ---- Offline profile editing ----------------------------------------------------

def test_feature_offline_edit_and_compare_again(tmp_path):
    source = _write(tmp_path / 'card.json', build_profile())
    edited = tmp_path / 'edited.json'
    runner = CliRunner()
    result = runner.invoke(cli, [
        'edit', '--input', str(source), '--key', 'ADF.USIM/6F3E', '--hex', 'BEEF', '-o', str(edited),
    ])
    assert result.exit_code == 0, result.output
    data = json.loads(edited.read_text())
    record = next(item for item in data['records'] if item.get('key') == 'ADF.USIM/6F3E')
    assert record['content_hex'] == 'BEEF'
    assert FAKE_SECRET not in edited.read_text()

    compare_result = runner.invoke(cli, ['compare', str(source), str(edited)])
    assert compare_result.exit_code == 1, compare_result.output
    assert 'DIFFERS' in compare_result.output or '≠' in compare_result.output

    dry = runner.invoke(cli, [
        'edit', '--input', str(source), '--key', 'ADF.USIM/6F08', '--hex', '00' * 17, '-o', str(tmp_path / 'nope.json'),
    ])
    assert dry.exit_code != 0


def test_feature_web_edit_api_and_ui_controls(server, tmp_path):
    status, html, _ = request(server, 'GET', '/')
    assert status == 200
    page = html.decode('utf-8', errors='replace')
    assert 'Editable only' in page and 'id="editable-only"' in page
    assert 'files-edit-banner' in page

    source = saved_scan(tmp_path)
    status, data, _ = post(server, '/api/upload', source.read_bytes(), headers={'X-Filename': 'scan.json'})
    token = json.loads(data)['upload']
    post(server, '/api/scan', {
        'kind': 'simulated', 'upload': token, 'depth': 'catalog', 'include_euicc': False,
        'baseline': {'kind': 'none'}})
    wait_job(server)
    status, data, _ = post(server, '/api/file/validate', {'key': 'ADF.USIM/6F3E', 'content_hex': 'BEEF'})
    assert status == 200 and json.loads(data)['ok'] is True
    status, data, _ = post(server, '/api/file/edit', {'key': 'ADF.USIM/6F3E', 'content_hex': 'BEEF'})
    assert status == 200
    payload = json.loads(data)
    assert payload['edited'] is True
    assert 'ADF.USIM/6F3E' in (payload.get('edited_keys') or [])
    detail = json.loads(request(server, 'GET', '/api/file?key=ADF.USIM/6F3E')[1])
    assert detail['content_hex'] == 'BEEF'
    assert detail['edit']['editable'] is True


# ---- Browser GUI surfaces -------------------------------------------------------

def test_feature_web_ui_exposes_pin_adm_and_comparison_controls(server):
    status, data, _ = request(server, 'GET', '/')
    assert status == 200
    html = data.decode('utf-8', errors='replace')
    for needle in (
        'PIN1 (optional)', 'PIN2 (optional)', 'ADM (optional)', 'ADM key ref',
        'id="pin2"', 'id="adm"', 'id="adm-ref"',
        'Differences only in export', 'id="export-diffs-only"',
        'Save scan JSON', 'id="save-scan"',
        'Try sample profile', 'Differences only',
    ):
        assert needle in html, needle
    meta = json.loads(request(server, 'GET', '/api/meta')[1])
    assert 'virtual' in meta['interfaces']
    assert meta['interfaces']['virtual'].lower().startswith('virtual')


def test_feature_web_virtual_card_scan(server):
    status, _, _ = post(server, '/api/scan', {
        'kind': 'virtual', 'depth': 'catalog', 'include_euicc': True,
        'pin': '1234', 'pin2': '5678', 'adm': '0123456789ABCDEF',
        'baseline': {'kind': 'ts48', 'variant': 'summary'},
    })
    assert status == 200
    job = wait_job(server)
    assert job['state'] == 'done', job
    profile = json.loads(request(server, 'GET', '/api/profile')[1])
    assert profile.get('source')
    assert any('6F3E' in str(row.get('Path') or '') for row in profile.get('files') or [])
    assert FAKE_SECRET not in json.dumps(profile) + json.dumps(job)


def test_feature_web_scan_with_pin2_adm_and_differences_only_export(server, tmp_path):
    source = saved_scan(tmp_path)
    status, data, _ = post(server, '/api/upload', source.read_bytes(), headers={'X-Filename': 'scan.json'})
    token = json.loads(data)['upload']
    status, _, _ = post(server, '/api/scan', {
        'kind': 'simulated', 'upload': token, 'depth': 'full', 'include_euicc': False,
        'pin': '1234', 'pin2': '5678', 'adm': '0123456789ABCDEF', 'adm_ref': '0x0A',
        'baseline': {'kind': 'file', 'path': str(source)},
    })
    assert status == 200
    job = wait_job(server)
    assert job['state'] == 'done', job
    job_text = json.dumps(job)
    assert '1234' not in job_text and '5678' not in job_text
    assert '0123456789ABCDEF' not in job_text

    result = json.loads(request(server, 'GET', '/api/result')[1])
    assert result['verdict'] == 'MATCH'

    status, data, _ = post(server, '/api/export', {'format': 'json', 'differences_only': True})
    assert status == 200
    url = json.loads(data)['url']
    status, payload, _ = request(server, 'GET', url)
    assert status == 200
    exported = json.loads(payload)
    assert exported.get('differences_only') is True
    assert FAKE_SECRET.encode() not in payload

    status, data, _ = post(server, '/api/save-scan', {})
    assert status == 200
    scan_url = json.loads(data)['url']
    status, body, _ = request(server, 'GET', scan_url)
    assert status == 200
    assert FAKE_SECRET.encode() not in body
    assert json.loads(body).get('format') == 'esim-profile-inspector/1'
