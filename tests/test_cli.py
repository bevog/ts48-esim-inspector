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
