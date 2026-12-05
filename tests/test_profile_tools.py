"""inspect / find / self-test tools."""

import json

from click.testing import CliRunner

from src.baseline import serialize_profile
from src.cli import cli
from src.profile_tools import find_files, inspect_profile, run_self_tests
from tests.synthetic import build_profile


def test_inspect_profile_summary():
    summary = inspect_profile(build_profile())
    assert summary['file_count'] > 5
    assert summary['status_counts'].get('ok', 0) > 0
    assert any(item['name'] == 'EF_GID1' for item in summary['critical'])
    assert any(app['name'] == 'USIM' for app in summary['applications'])


def test_find_files_by_id_and_name():
    profile = build_profile()
    hits = find_files(profile, '6f3e')
    assert hits
    assert any('6F3E' in str(hit.get('Path') or '') for hit in hits)
    assert find_files(profile, 'GID1')


def test_self_tests_pass_offline():
    report = run_self_tests()
    assert report['ok'], report
    assert report['passed'] == report['total']


def test_cli_inspect_find_self_test(tmp_path):
    source = tmp_path / 'scan.json'
    source.write_text(json.dumps(serialize_profile(build_profile())))
    runner = CliRunner()

    result = runner.invoke(cli, ['inspect', '-i', str(source)])
    assert result.exit_code == 0, result.output
    assert 'EF_GID1' in result.output

    result = runner.invoke(cli, ['inspect', '-i', str(source), '--json'])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload['file_count'] > 0

    result = runner.invoke(cli, ['find', '-i', str(source), 'PNN'])
    assert result.exit_code == 0, result.output
    assert '6FC5' in result.output

    result = runner.invoke(cli, ['self-test'])
    assert result.exit_code == 0, result.output
    assert 'passed' in result.output.lower() or '✓' in result.output
