"""
Cellular modem access through AT commands (3GPP TS 27.007).

Two modes:

* ``csim`` (default): raw APDUs through ``AT+CSIM``. Other applications (ISIM, ISD-R) are
  reached with ``AT+CCHO`` / ``AT+CGLA`` / ``AT+CCHC``.
* ``crsm``: for modems that block ``AT+CSIM``. ``AT+CRSM`` reaches the MF, DF_TELECOM and the
  USIM only. Other applications are reported as not reachable on this interface.

Only read commands are sent: the AT layer receives the same allow-listed APDUs as every
other interface, and CRSM mode only issues GET RESPONSE (192), READ BINARY (176) and
READ RECORD (178).
"""

import re
import time
from typing import Dict, List, Optional, Sequence, Tuple

from . import Transport, TransportError

try:
    from ..uicc_names import app_for_aid
except (ImportError, ValueError):
    from uicc_names import app_for_aid


def list_serial_ports() -> List[str]:
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    return [f'{port.device} - {port.description}' for port in list_ports.comports()]


_FINAL = re.compile(r'^(OK|ERROR|\+CME ERROR:.*|\+CMS ERROR:.*|NO CARRIER)$')


def _cla_channel(cla: int) -> int:
    if cla & 0x40:
        return 4 + (cla & 0x0F)
    return cla & 0x03


def _unquote(text: str) -> str:
    return text.strip().strip('"').strip()


class AtModemTransport(Transport):
    def __init__(self, port: str = '', baudrate: int = 115200, mode: str = 'csim',
                 timeout: float = 5.0, serial_port=None):
        if mode not in ('csim', 'crsm'):
            raise TransportError(f'Unknown AT mode: {mode}')
        self.mode = mode
        self.timeout = timeout
        self.trace: List[str] = []
        self.notes: List[str] = []
        self._sessions: Dict[int, int] = {}
        self._df_path: List[str] = ['3F00']
        self._ef: Optional[str] = None
        if serial_port is not None:
            self._serial = serial_port
            self.description = 'AT modem (injected port)'
        else:
            if not port:
                raise TransportError('Choose the modem AT port (for example COM5).')
            device = port.split(' - ')[0].strip()
            try:
                import serial
            except ImportError as exc:
                raise TransportError('pyserial is not installed. Install it with: pip install pyserial') from exc
            try:
                self._serial = serial.Serial(device, baudrate=baudrate, timeout=0.2)
            except Exception as exc:
                raise TransportError(f'Could not open {device}: {exc}') from exc
            self.description = f'AT modem on {device} ({mode.upper()})'
        self.native_channels = mode == 'csim'
        self._command('AT')
        self._command('ATE0')
        if mode == 'csim':
            lines = self._command('AT+CSIM=?', check=False)
            if any('ERROR' in line for line in lines):
                self.notes.append('The modem rejected AT+CSIM=?. If reads fail, use CRSM mode.')

    # ---- AT plumbing -------------------------------------------------
    def _command(self, cmd: str, check: bool = True) -> List[str]:
        self.trace.append(f'> {cmd}')
        self._serial.write((cmd + '\r').encode('ascii'))
        deadline = time.monotonic() + self.timeout
        lines: List[str] = []
        buffer = b''
        while time.monotonic() < deadline:
            chunk = self._serial.readline()
            if not chunk:
                continue
            buffer += chunk
            if not buffer.endswith(b'\n'):
                continue
            line = buffer.decode('ascii', errors='replace').strip()
            buffer = b''
            if not line or line == cmd:
                continue
            lines.append(line)
            self.trace.append(f'< {line}')
            if _FINAL.match(line):
                if check and line != 'OK':
                    raise TransportError(f'{cmd.split("=")[0]} failed: {line}')
                return lines
        raise TransportError(f'No response from the modem to {cmd.split("=")[0]}')

    @staticmethod
    def _payload(lines: List[str], prefix: str) -> Optional[str]:
        for line in lines:
            if line.startswith(prefix):
                return line[len(prefix):].strip()
        return None

    # ---- Transport ---------------------------------------------------
    def transmit(self, apdu: Sequence[int]) -> Tuple[List[int], int, int]:
        apdu = [int(byte) & 0xFF for byte in apdu]
        if self.mode == 'crsm':
            return self._crsm_apdu(apdu)
        hexstr = bytes(apdu).hex().upper()
        channel = _cla_channel(apdu[0])
        if channel == 0:
            lines = self._command(f'AT+CSIM={len(hexstr)},"{hexstr}"', check=False)
            payload = self._payload(lines, '+CSIM:')
        else:
            sid = self._sessions.get(channel)
            if sid is None:
                return [], 0x68, 0x81
            lines = self._command(f'AT+CGLA={sid},{len(hexstr)},"{hexstr}"', check=False)
            payload = self._payload(lines, '+CGLA:')
        if payload is None:
            return [], 0x6F, 0x00
        parts = payload.split(',', 1)
        response = bytes.fromhex(_unquote(parts[-1]))
        if len(response) < 2:
            return [], 0x6F, 0x00
        return list(response[:-2]), response[-2], response[-1]

    def open_logical_channel(self, aid: bytes) -> Optional[int]:
        if self.mode != 'csim':
            return None
        lines = self._command(f'AT+CCHO="{aid.hex().upper()}"', check=False)
        if not lines or lines[-1] != 'OK':
            self.notes.append(f'AT+CCHO for {aid.hex().upper()} failed: {lines[-1] if lines else "no answer"}')
            return None
        raw = self._payload(lines, '+CCHO:')
        if raw is None:
            raw = next((line for line in lines if line.strip().isdigit()), None)
        if raw is None:
            return None
        sid = int(_unquote(raw))
        channel = sid if 1 <= sid <= 19 else next(n for n in range(1, 20) if n not in self._sessions)
        self._sessions[channel] = sid
        return channel

    def close_logical_channel(self, channel: int) -> None:
        sid = self._sessions.pop(channel, None)
        if sid is not None:
            self._command(f'AT+CCHC={sid}', check=False)

    def close(self) -> None:
        for channel in list(self._sessions):
            self.close_logical_channel(channel)
        try:
            self._serial.close()
        except Exception:
            pass

    # ---- CRSM emulation ----------------------------------------------
    def _crsm(self, command: int, fid: str, p1: int = 0, p2: int = 0, p3: int = 0,
              path: str = '') -> Tuple[List[int], int, int]:
        cmd = f'AT+CRSM={command},{int(fid, 16)},{p1},{p2},{p3}'
        if path:
            cmd += f',,"{path}"'
        lines = self._command(cmd, check=False)
        payload = self._payload(lines, '+CRSM:')
        if payload is None:
            return [], 0x6F, 0x00
        fields = [field.strip() for field in payload.split(',')]
        sw1, sw2 = int(fields[0]), int(fields[1])
        data = bytes.fromhex(_unquote(fields[2])) if len(fields) > 2 and _unquote(fields[2]) else b''
        return list(data), sw1, sw2

    def _crsm_apdu(self, apdu: List[int]) -> Tuple[List[int], int, int]:
        if _cla_channel(apdu[0]) != 0:
            return [], 0x68, 0x81
        ins, p1, p2 = apdu[1], apdu[2], apdu[3]
        body = apdu[5:5 + apdu[4]] if len(apdu) > 5 else []
        le = apdu[-1] if len(apdu) == 5 else 0
        path = ''.join(self._df_path)
        if ins == 0xA4:
            if p1 == 0x04:
                if app_for_aid(bytes(body).hex().upper()) != 'USIM':
                    self.notes.append('CRSM mode reaches only the USIM; other applications were not selected.')
                    return [], 0x6A, 0x82
                data, sw1, sw2 = self._crsm(192, '7FFF', path='3F00')
                if sw1 in (0x90, 0x91):
                    self._df_path, self._ef = ['3F00', '7FFF'], None
                return data, sw1, sw2
            if len(body) != 2:
                return [], 0x6A, 0x86
            fid = bytes(body).hex().upper()
            if fid == '3F00':
                data, sw1, sw2 = self._crsm(192, '3F00')
                if sw1 in (0x90, 0x91):
                    self._df_path, self._ef = ['3F00'], None
                return data, sw1, sw2
            data, sw1, sw2 = self._crsm(192, fid, path=path)
            if sw1 in (0x90, 0x91):
                if _fcp_is_df(bytes(data)):
                    self._df_path.append(fid)
                    self._ef = None
                else:
                    self._ef = fid
            return data, sw1, sw2
        if ins == 0xB0 and self._ef:
            return self._crsm(176, self._ef, p1, p2, le, path)
        if ins == 0xB2 and self._ef:
            return self._crsm(178, self._ef, p1, p2, le, path)
        if ins == 0xB0 or ins == 0xB2:
            return [], 0x69, 0x86
        return [], 0x6D, 0x00


def _fcp_is_df(data: bytes) -> bool:
    index = 2
    while index + 1 < len(data):
        tag, length = data[index], data[index + 1]
        if tag == 0x82 and length >= 1:
            return data[index + 2] & 0x3F == 0x38
        index += 2 + length
    return False
