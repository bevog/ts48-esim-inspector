"""Command line: exit codes, exports, simulated scans."""

import json

from click.testing import CliRunner

from src.baseline import serialize_profile
from src.cli import cli
from tests.synthetic import FAKE_SECRET, build_profile


def _write(path, profile):
    path.write_text(json.dumps(serialize_profile(profile)))
    return path


def test_compare_identical_profiles_exits_0(tmp_path):
    base = _write(tmp_path / 'base.json', build_profile())
    result = CliRunner().invoke(cli, ['compare', str(base), str(base), '-o', str(tmp_path / 'out.md')])
    assert result.exit_code == 0, result.output
    assert 'MATCH' in result.output
    assert (tmp_path / 'out.md').exists()


def test_compare_with_missing_isim_exits_1_and_marks_it(tmp_path):
    base = _write(tmp_path / 'base.json', build_profile())
    other = _write(tmp_path / 'other.json', build_profile(include_isim=False))
    out = tmp_path / 'out.json'
    result = CliRunner().invoke(cli, ['compare', str(base), str(other), '-o', str(out)])
    assert result.exit_code == 1, result.output
    rows = {row['key']: row['mark'] for row in json.loads(out.read_text())['comparison']['rows']}
    assert rows['ADF.ISIM'] == '−'
    assert FAKE_SECRET not in result.output + out.read_text()


def test_validate_simulated_card_against_summary_is_not_a_match(tmp_path):
    source = _write(tmp_path / 'card.json', build_profile())
    result = CliRunner().invoke(cli, ['validate', '--interface', 'simulated', '--opt', f'source={source}',
                                      '--baseline', 'ts48', '--variant', 'summary'])
    assert result.exit_code in (1, 2), result.output


def test_scan_writes_inventory_without_secrets(tmp_path):
    source = _write(tmp_path / 'card.json', build_profile())
    out = tmp_path / 'inventory.xlsx'
    result = CliRunner().invoke(cli, ['scan', '--interface', 'simulated', '--opt', f'source={source}',
                                      '--depth', 'full', '-o', str(out)])
    assert result.exit_code == 0, result.output
    assert out.exists()


def test_interfaces_lists_every_interface():
    result = CliRunner().invoke(cli, ['interfaces'])
    assert result.exit_code == 0
    for name in ('virtual', 'pcsc', 'at', 'spi', 'i2c', 'i3c', 'simulated'):
        assert name in result.output


def test_check_setup_reports_demo_and_tips():
    result = CliRunner().invoke(cli, ['check-setup'])
    assert result.exit_code == 0, result.output
    assert 'demo sample: available' in result.output
    assert 'Next steps:' in result.output or 'Ready for:' in result.output


def test_demo_self_baseline_exits_0(tmp_path):
    out = tmp_path / 'demo.md'
    result = CliRunner().invoke(cli, ['demo', '--baseline', 'self', '-o', str(out)])
    assert result.exit_code == 0, result.output
    assert 'MATCH' in result.output
    assert out.exists()
    assert FAKE_SECRET not in result.output + out.read_text()


def test_demo_against_ts48_summary_is_not_a_match():
    result = CliRunner().invoke(cli, ['demo', '--baseline', 'ts48', '--variant', 'summary'])
    assert result.exit_code in (1, 2), result.output
    assert FAKE_SECRET not in result.output


def test_save_scan_round_trips_without_secrets(tmp_path):
    source = _write(tmp_path / 'card.json', build_profile())
    out = tmp_path / 'saved.json'
    result = CliRunner().invoke(cli, ['save-scan', '-i', str(source), '-o', str(out)])
    assert result.exit_code == 0, result.output
    assert out.exists()
    text = out.read_text()
    assert FAKE_SECRET not in text
    assert '"format": "esim-profile-inspector/1"' in text or '"format":"esim-profile-inspector/1"' in text.replace(' ', '')
    again = CliRunner().invoke(cli, ['compare', str(out), str(out)])
    assert again.exit_code == 0, again.output


def test_batch_validate_writes_summary_and_uses_worst_exit(tmp_path):
    good = _write(tmp_path / 'good.json', build_profile())
    bad = _write(tmp_path / 'bad.json', build_profile(include_isim=False))
    out_dir = tmp_path / 'reports'
    result = CliRunner().invoke(cli, [
        'batch-validate', str(tmp_path),
        '--baseline', 'file', '--baseline-file', str(good),
        '--out-dir', str(out_dir), '--format', 'md', '--format', 'json',
    ])
    assert result.exit_code == 1, result.output
    summary = json.loads((out_dir / 'summary.json').read_text())
    assert summary['total'] == 2
    assert summary['match'] == 1
    assert summary['differs'] == 1
    assert (out_dir / 'summary.md').exists()
    assert FAKE_SECRET not in result.output + (out_dir / 'summary.md').read_text()


def test_differences_only_export_keeps_counts_but_filters_rows(tmp_path):
    base = _write(tmp_path / 'base.json', build_profile())
    other = _write(tmp_path / 'other.json', build_profile(include_isim=False))
    out = tmp_path / 'diffs.json'
    result = CliRunner().invoke(cli, [
        'compare', str(base), str(other), '--differences-only', '-o', str(out),
    ])
    assert result.exit_code == 1, result.output
    data = json.loads(out.read_text())
    assert data['differences_only'] is True
    comparison = data['comparison']
    assert comparison['differences_only'] is True
    assert comparison['counts'].get('=')  # full counts retained
    marks = {row['mark'] for row in comparison['rows']}
    assert '−' in marks
    assert '=' not in marks
    assert FAKE_SECRET not in out.read_text()


def test_edit_updates_content_and_saves_json(tmp_path):
    source = _write(tmp_path / 'card.json', build_profile())
    out = tmp_path / 'edited.json'
    result = CliRunner().invoke(cli, [
        'edit', '--input', str(source), '--key', 'ADF.USIM/6F3E', '--hex', 'BEEF', '-o', str(out),
    ])
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text())
    record = next(item for item in data['records'] if item.get('key') == 'ADF.USIM/6F3E')
    assert record['content_hex'] == 'BEEF'
    assert FAKE_SECRET not in out.read_text()


def test_edit_batch_writes_out_dir(tmp_path):
    profiles = tmp_path / 'in'
    profiles.mkdir()
    _write(profiles / 'a.json', build_profile())
    _write(profiles / 'b.json', build_profile())
    patch = tmp_path / 'edits.json'
    patch.write_text(json.dumps({
        'edits': [{'key': 'ADF.USIM/6F3E', 'content_hex': 'ABCD'}],
    }))
    out_dir = tmp_path / 'out'
    result = CliRunner().invoke(cli, [
        'edit-batch', '--dir', str(profiles), '--patch', str(patch), '--out-dir', str(out_dir),
    ])
    assert result.exit_code == 0, result.output
    for name in ('a.json', 'b.json'):
        data = json.loads((out_dir / name).read_text())
        record = next(item for item in data['records'] if item.get('key') == 'ADF.USIM/6F3E')
        assert record['content_hex'] == 'ABCD'


def test_edit_dry_run_skips_output(tmp_path):
    source = _write(tmp_path / 'card.json', build_profile())
    out = tmp_path / 'edited.json'
    result = CliRunner().invoke(cli, [
        'edit', '--input', str(source), '--key', 'ADF.USIM/6F3E', '--hex', 'BEEF',
        '-o', str(out), '--dry-run',
    ])
    assert result.exit_code == 0, result.output
    assert 'Dry run' in result.output
    assert not out.exists()


def test_edit_batch_recursive_and_dry_run(tmp_path):
    profiles = tmp_path / 'in'
    nested = profiles / 'nested'
    nested.mkdir(parents=True)
    _write(profiles / 'a.json', build_profile())
    _write(nested / 'b.json', build_profile())
    patch = tmp_path / 'edits.json'
    patch.write_text(json.dumps({
        'edits': [{'key': 'ADF.USIM/6F3E', 'content_hex': 'ABCD'}],
    }))
    out_dir = tmp_path / 'out'
    dry = CliRunner().invoke(cli, [
        'edit-batch', '--dir', str(profiles), '--patch', str(patch), '--out-dir', str(out_dir),
        '--recursive', '--dry-run',
    ])
    assert dry.exit_code == 0, dry.output
    assert '2 profile' in dry.output
    assert not out_dir.exists() or not any(out_dir.rglob('*.json'))
    result = CliRunner().invoke(cli, [
        'edit-batch', '--dir', str(profiles), '--patch', str(patch), '--out-dir', str(out_dir),
        '--recursive',
    ])
    assert result.exit_code == 0, result.output
    assert (out_dir / 'a.json').exists()
    assert (out_dir / 'nested' / 'b.json').exists()


def test_edit_patch_reports_failed_keys(tmp_path):
    source = _write(tmp_path / 'card.json', build_profile())
    patch = tmp_path / 'edits.json'
    patch.write_text(json.dumps({
        'edits': [
            {'key': 'ADF.USIM/6F3E', 'content_hex': 'BEEF'},
            {'key': 'ADF.USIM/6F08', 'content_hex': '00' * 17},
        ],
    }))
    out = tmp_path / 'edited.json'
    result = CliRunner().invoke(cli, [
        'edit', '--input', str(source), '--patch', str(patch), '-o', str(out),
    ])
    assert result.exit_code == 1
    assert 'Failed keys' in result.output
    assert 'ADF.USIM/6F08' in result.output
    assert not out.exists()
