"""Built-in virtual eSIM card: offline scan, PIN/ADM unlock, no secret leaks."""

from click.testing import CliRunner

from src.card_reader import read_profile_from_card
from src.cli import cli
from src.security import redact_file_for_display
from src.transports import open_transport
from src.virtual_card import (
    VIRTUAL_ADM, VIRTUAL_PIN1, VIRTUAL_PIN2, VIRTUAL_SECRET, open_virtual_card,
)


def test_open_transport_virtual_scans_without_hardware():
    card = open_transport('virtual', {})
    profile = read_profile_from_card(card, depth='catalog', include_euicc=True,
                                     pin=VIRTUAL_PIN1, pin2=VIRTUAL_PIN2, adm=VIRTUAL_ADM)
    assert profile.errors == []
    assert profile.get_file('6F3E', parent='7FD0')['read_status'] == 'ok'
    assert profile.get_file('6F08', parent='7FD0')['read_status'] == 'ok'
    assert profile.get_file('6F07', parent='7FB0')['read_status'] == 'ok'
    assert profile.euicc.get('eid_raw') or profile.euicc.get('eid')
    log = '\n'.join(profile.raw_data.get('command_log') or [])
    assert VIRTUAL_PIN1 not in log and VIRTUAL_ADM not in log
    assert VIRTUAL_SECRET not in log


def test_virtual_card_keeps_protected_files_locked_without_pin():
    profile = read_profile_from_card(open_virtual_card(), depth='catalog', include_euicc=False)
    locked = profile.get_file('6F08', parent='7FD0')
    assert locked['read_status'] == 'access_denied'
    safe = redact_file_for_display(locked)
    assert VIRTUAL_SECRET not in str(safe)
    assert safe.get('content_hex') in (None, '', '[REDACTED]')


def test_simulated_blank_source_uses_virtual_card():
    card = open_transport('simulated', {})
    assert 'Virtual' in card.description
    profile = read_profile_from_card(card, depth='catalog', include_euicc=False, pin=VIRTUAL_PIN1)
    assert profile.get_file('6F3E', parent='7FD0')['read_status'] == 'ok'


def test_cli_validate_virtual_interface(tmp_path):
    out = tmp_path / 'virtual.md'
    result = CliRunner().invoke(cli, [
        'scan', '--interface', 'virtual', '--depth', 'catalog',
        '--pin', VIRTUAL_PIN1, '--pin2', VIRTUAL_PIN2, '--adm', VIRTUAL_ADM,
        '-o', str(out.with_suffix('.json')),
    ])
    assert result.exit_code == 0, result.output
    text = out.with_suffix('.json').read_text(encoding='utf-8')
    assert 'virtual' in text.lower() or '6F3E' in text.upper()
    assert VIRTUAL_SECRET not in text
    # Credentials themselves must not appear as PIN/ADM values (EID may contain digit runs).
    assert f'"{VIRTUAL_PIN1}"' not in text
    assert VIRTUAL_ADM not in text
