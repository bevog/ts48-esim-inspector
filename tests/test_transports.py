"""Reading interfaces (AT modem, T=1 over SPI/I2C), discovery depth and ES10 reads."""

import re

import pytest

from src.card_reader import UiccReader, read_profile_from_card
from src.diff import VERDICT_MATCH, compare
from src.euicc import ALLOWED_STORE_DATA
from src.transports import open_transport
from src.transports.at_modem import AtModemTransport
from src.transports.t1 import T1Transport, crc16_x25, lrc
from tests.synthetic import FAKE_EID, FAKE_SECRET, build_profile, simulated_card

READ_ONLY_INS = {0xA4, 0xB0, 0xB2, 0xC0, 0xF2, 0x70, 0x20, 0xE2}


class FakeModem:
    """A serial port that answers AT+CSIM/CCHO/CGLA/CCHC/CRSM from a simulated card."""

    def __init__(self, card, csim=True):
        self.card = card
        self.csim = csim
        self.lines = []
        self.commands = []

    def write(self, data):
        cmd = data.decode().strip()
        self.commands.append(cmd)
        self.lines += [cmd.encode() + b'\r\n'] + [line.encode() + b'\r\n' for line in self.answer(cmd)]

    def readline(self):
        return self.lines.pop(0) if self.lines else b''

    def close(self):
        pass

    def _apdu(self, hexstr):
        data, sw1, sw2 = self.card.transmit(list(bytes.fromhex(hexstr)))
        return (bytes(data) + bytes([sw1, sw2])).hex().upper()

    def answer(self, cmd):
        if cmd in ('AT', 'ATE0'):
            return ['OK']
        if cmd.startswith('AT+CSIM=?'):
            return ['OK'] if self.csim else ['ERROR']
        if cmd.startswith('AT+CSIM='):
            hexstr = cmd.split('"')[1]
            resp = self._apdu(hexstr)
            return [f'+CSIM: {len(resp)},"{resp}"', 'OK']
        if cmd.startswith('AT+CCHO='):
            aid = cmd.split('"')[1]
            data, sw1, _ = self.card.transmit([0x00, 0x70, 0x00, 0x00, 0x01])
            if sw1 != 0x90:
                return ['+CME ERROR: 3']
            channel = data[0]
            data, sw1, _ = self.card.transmit([channel, 0xA4, 0x04, 0x04, len(aid) // 2, *bytes.fromhex(aid)])
            return [f'+CCHO: {channel}', 'OK'] if sw1 == 0x90 else ['+CME ERROR: 3']
        if cmd.startswith('AT+CGLA='):
            sid = int(cmd.split('=')[1].split(',')[0])
            apdu = bytearray(bytes.fromhex(cmd.split('"')[1]))
            apdu[0] = (apdu[0] & 0xFC) | sid if sid < 4 else apdu[0]
            resp = self._apdu(apdu.hex())
            return [f'+CGLA: {len(resp)},"{resp}"', 'OK']
        if cmd.startswith('AT+CCHC='):
            self.card.transmit([0x00, 0x70, 0x80, int(cmd.split('=')[1]), 0x00])
            return ['OK']
        if cmd.startswith('AT+CRSM='):
            return self.crsm(cmd)
        return ['ERROR']

    def crsm(self, cmd):
        match = re.match(r'AT\+CRSM=(\d+),(\d+),(\d+),(\d+),(\d+)(?:,,"([0-9A-F]*)")?', cmd)
        command, fid, p1, p2, p3, path = match.groups()
        fid = f'{int(fid):04X}'
        self.card.transmit([0x00, 0xA4, 0x00, 0x04, 0x02, 0x3F, 0x00])
        for index in range(4, len(path or ''), 4):
            step = path[index:index + 4]
            if step == '7FFF':
                aid = bytes.fromhex('A0000000871002')
                self.card.transmit([0x00, 0xA4, 0x04, 0x04, len(aid), *aid])
            else:
                self.card.transmit([0x00, 0xA4, 0x00, 0x04, 0x02, *bytes.fromhex(step)])
        if fid == '7FFF':
            aid = bytes.fromhex('A0000000871002')
            data, sw1, sw2 = self.card.transmit([0x00, 0xA4, 0x04, 0x04, len(aid), *aid])
        else:
            data, sw1, sw2 = self.card.transmit([0x00, 0xA4, 0x00, 0x04, 0x02, *bytes.fromhex(fid)])
        if command != '192' and sw1 == 0x90:
            ins = 0xB0 if command == '176' else 0xB2
            data, sw1, sw2 = self.card.transmit([0x00, ins, int(p1), int(p2), int(p3)])
        return [f'+CRSM: {sw1},{sw2},"{bytes(data).hex().upper()}"', 'OK']


class FakeBus:
    """A SPI/I2C bus whose far end speaks T=1 (GP preset) in front of a simulated card."""

    def __init__(self, card, t1_options, ifsd=16):
        self.card = card
        self.codec = T1Transport(self, 'gp', t1_options)
        self.ifsd = ifsd
        self.out = bytearray()
        self.pending = []
        self.response = b''
        self.apdu = b''
        self.writes = 0

    def write(self, frame):
        self.writes += 1
        nad, pcb = frame[0], frame[1]
        length = int.from_bytes(frame[2:4], 'big')
        inf = bytes(frame[4:4 + length])
        assert nad == 0x21
        assert frame[4 + length:] == crc16_x25(bytes(frame[:4 + length])).to_bytes(2, 'little')
        if pcb & 0x80 == 0:
            self.apdu += inf
            if pcb & 0x20:
                self._queue(0x80 | (((pcb >> 6) & 1) ^ 1) << 4, b'')
                return
            data, sw1, sw2 = self.card.transmit(list(self.apdu))
            self.apdu = b''
            self.response = bytes(data) + bytes([sw1, sw2])
            self._send_next(0)
        elif pcb & 0xC0 == 0x80:
            self._send_next((pcb >> 4) & 1)

    def _send_next(self, seq):
        chunk, self.response = self.response[:self.ifsd], self.response[self.ifsd:]
        self._queue((seq << 6) | (0x20 if self.response else 0), chunk)

    def _queue(self, pcb, inf):
        self.out += b'\x00\x00' + self.codec.encode(pcb, inf)

    def read(self, count):
        data, self.out[:] = bytes(self.out[:count]), self.out[count:]
        return data

    def close(self):
        pass


# ---------------------------------------------------------------- discovery depth

def test_full_scan_of_simulated_card_matches_its_source():
    card = simulated_card()
    profile = read_profile_from_card(card, depth='full')
    assert profile.complete
    result = compare(build_profile(), profile)
    assert result.verdict == VERDICT_MATCH
    assert {apdu[1] for apdu in card.seen} <= READ_ONLY_INS


def test_full_scan_finds_a_file_outside_the_catalog():
    source = build_profile()
    source.add_file('6F99', {'key': 'ADF.USIM/6F99', 'application': 'USIM', 'structure': 'transparent',
                             'content_hex': '01', 'length': 1, 'read_status': 'ok'})
    full = read_profile_from_card(simulated_card(source), depth='full')
    catalog = read_profile_from_card(simulated_card(source), depth='catalog')
    assert full.get('ADF.USIM/6F99')['content_hex'] == '01'
    assert catalog.get('ADF.USIM/6F99') is None
    assert not catalog.complete


def test_scan_reads_euicc_information():
    profile = read_profile_from_card(simulated_card(), depth='catalog')
    assert profile.euicc['eid'] == FAKE_EID
    assert profile.euicc['profiles'][0]['state'] == 'enabled'
    assert profile.euicc['euicc_info1']['svn'] == '2.2.0'


def test_scan_can_be_cancelled():
    from src.card_reader import ScanCancelled
    with pytest.raises(ScanCancelled):
        read_profile_from_card(simulated_card(), depth='full', should_stop=lambda: True)


def test_secret_file_content_is_held_only_in_memory_for_comparison():
    from src.card_reader import inventory_rows
    profile = read_profile_from_card(simulated_card(), depth='catalog')
    rows = inventory_rows(profile)
    assert FAKE_SECRET not in str(rows)


# ---------------------------------------------------------------- allow-list

@pytest.mark.parametrize('apdu', [
    [0x00, 0xD6, 0x00, 0x00, 0x01, 0x00],           # UPDATE BINARY
    [0x00, 0xDC, 0x01, 0x04, 0x01, 0x00],           # UPDATE RECORD
    [0x80, 0xE2, 0x91, 0x00, 0x03, 0xBF, 0x31, 0x00],  # ES10 EnableProfile-like STORE DATA
    [0x80, 0xE2, 0x91, 0x00, 0x03, 0xBF, 0x33, 0x00],  # ES10 DeleteProfile-like STORE DATA
    [0x80, 0xE2, 0x11, 0x00, 0x03, 0xBF, 0x20, 0x00],  # allowed payload, wrong P1
    [0x00, 0x24, 0x00, 0x01, 0x10] + [0] * 16,      # CHANGE PIN
    [0x00, 0x2C, 0x00, 0x01, 0x10] + [0] * 16,      # UNBLOCK PIN
    [0x00, 0x20, 0xFF, 0x01, 0x00],                 # VERIFY variant
])
def test_reader_refuses_non_read_commands(apdu):
    card = simulated_card()
    reader = UiccReader(card)
    with pytest.raises(RuntimeError):
        reader.tx(apdu)
    assert card.seen == []


def test_only_read_es10_payloads_are_allowed():
    assert {payload.hex().upper() for payload in ALLOWED_STORE_DATA} == {
        'BF2000', 'BF2200', 'BF3E035C015A', 'BF2D00', 'BF3C00'}


# ---------------------------------------------------------------- AT modem

def test_at_modem_csim_reads_usim_isim_and_euicc():
    card = simulated_card()
    modem = FakeModem(card)
    transport = AtModemTransport(serial_port=modem, mode='csim')
    profile = read_profile_from_card(transport, depth='catalog')
    assert profile.get('ADF.USIM/6FC6')['records_hex'] == ['FF' * 8] * 10
    assert profile.get('ADF.ISIM/6F02') is not None
    assert profile.euicc['eid'] == FAKE_EID
    assert any(cmd.startswith('AT+CCHO=') for cmd in modem.commands)
    assert {apdu[1] for apdu in card.seen} <= READ_ONLY_INS
    assert compare(build_profile(), profile).verdict == VERDICT_MATCH


def test_at_modem_crsm_reads_mf_and_usim_only():
    card = simulated_card()
    modem = FakeModem(card, csim=False)
    transport = AtModemTransport(serial_port=modem, mode='crsm')
    profile = read_profile_from_card(transport, depth='catalog')
    assert profile.get('ADF.USIM/6F3E')['content_hex'] == 'FFFF'
    assert profile.get('ADF.USIM/6FC5')['records_hex'] == ['FF' * 20] * 5
    assert profile.get('MF/2FE2')['content_hex'] == '98001032547698103214'
    assert not profile.applications.get('ISIM', {}).get('selected')
    assert all(cmd.startswith(('AT', 'ATE0')) for cmd in modem.commands)
    assert not any(cmd.startswith(('AT+CSIM=', 'AT+CGLA=')) for cmd in modem.commands)


# ---------------------------------------------------------------- T=1 framing

def test_checksums():
    assert lrc(b'\x00\x40\x00') == b'\x40'
    assert crc16_x25(b'123456789') == 0x906E


def test_t1_over_bus_reads_the_profile_with_chained_responses():
    card = simulated_card()
    bus = FakeBus(card, {})
    transport = T1Transport(bus, 'gp')
    profile = read_profile_from_card(transport, depth='catalog')
    assert profile.get('ADF.USIM/6FC5')['records_hex'] == ['FF' * 20] * 5
    assert profile.euicc['eid'] == FAKE_EID
    assert compare(build_profile(), profile).verdict == VERDICT_MATCH


def test_bus_interfaces_need_a_bridge(tmp_path):
    from src.transports import TransportError
    with pytest.raises(TransportError):
        open_transport('i3c', {})


def test_bus_plugin_requires_opt_in_env(monkeypatch):
    monkeypatch.delenv('INSPECTOR_ALLOW_PLUGINS', raising=False)
    from src.transports import TransportError
    with pytest.raises(TransportError, match='INSPECTOR_ALLOW_PLUGINS'):
        open_transport('i3c', {'plugin': 'fake_bridge:Bridge', 'framing': 'gp'})


def test_bus_plugin_is_loaded_from_module_spec(monkeypatch, tmp_path):
    plugin = tmp_path / 'fake_bridge.py'
    plugin.write_text(
        'from tests.test_transports import FakeBus\n'
        'from tests.synthetic import simulated_card\n'
        'class Bridge(FakeBus):\n'
        '    def __init__(self, options):\n'
        '        super().__init__(simulated_card(), {})\n')
    monkeypatch.setenv('INSPECTOR_ALLOW_PLUGINS', '1')
    monkeypatch.syspath_prepend(str(tmp_path))
    transport = open_transport('i3c', {'plugin': 'fake_bridge:Bridge', 'framing': 'gp'})
    profile = read_profile_from_card(transport, depth='catalog', include_euicc=False)
    assert profile.get('ADF.USIM/6F3F')['content_hex'] == 'FFFF'
