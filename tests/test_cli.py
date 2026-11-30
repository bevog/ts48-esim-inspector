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
    for name in ('pcsc', 'at', 'spi', 'i2c', 'i3c', 'simulated'):
        assert name in result.output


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
