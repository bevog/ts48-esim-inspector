"""
ISO/IEC 7816-3 T=1 block framing for an eUICC on SPI, I2C or I3C.

Embedded secure elements on serial buses carry APDUs in T=1 style blocks
(NAD, PCB, LEN, INF, EDC). Vendors differ on NAD values, the LEN width and the
checksum, so every parameter is configurable. The presets are starting points; confirm
them against the eUICC or bridge datasheet before relying on a result.
"""

import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import Transport, TransportError

PRESETS: Dict[str, Dict[str, Any]] = {
    # Classic T=1: 1-byte LEN, LRC.
    'iso': {'nad': 0x00, 'len_bytes': 1, 'edc': 'lrc', 'ifsc': 254},
    # GlobalPlatform-style APDU transport: 2-byte LEN, CRC-16.
    'gp': {'nad': 0x21, 'len_bytes': 2, 'edc': 'crc', 'ifsc': 254},
}

IDLE_BYTES = (0x00, 0xFF)


def lrc(data: bytes) -> bytes:
    value = 0
    for byte in data:
        value ^= byte
    return bytes([value])


def crc16_x25(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


class T1Transport(Transport):
    def __init__(self, bus, profile: str = 'gp', options: Optional[Dict[str, Any]] = None):
        if profile not in PRESETS:
            raise TransportError(f'Unknown framing preset: {profile}')
        settings = dict(PRESETS[profile])
        for key in ('nad', 'len_bytes', 'edc', 'ifsc', 'crc_order', 'poll_timeout', 'resync'):
            value = (options or {}).get(key)
            if value not in (None, ''):
                settings[key] = int(value, 0) if isinstance(value, str) and key in ('nad', 'len_bytes', 'ifsc') else value
        self.bus = bus
        self.nad = int(settings['nad'])
        self.len_bytes = int(settings['len_bytes'])
        self.edc = settings['edc']
        self.ifsc = int(settings['ifsc'])
        self.crc_order = settings.get('crc_order', 'le')
        self.poll_timeout = float(settings.get('poll_timeout', 2.0))
        self.ns = 0
        self.nr = 0
        self.description = f'{getattr(bus, "description", "bus")} with T=1 framing ({profile})'
        if settings.get('resync'):
            self._exchange_s_block(0x00, b'')

    # ---- framing -----------------------------------------------------
    def _edc(self, data: bytes) -> bytes:
        if self.edc == 'lrc':
            return lrc(data)
        crc = crc16_x25(data)
        return crc.to_bytes(2, 'little' if self.crc_order == 'le' else 'big')

    def encode(self, pcb: int, inf: bytes) -> bytes:
        header = bytes([self.nad, pcb]) + len(inf).to_bytes(self.len_bytes, 'big')
        frame = header + inf
        return frame + self._edc(frame)

    def _read_block(self) -> Tuple[int, bytes]:
        deadline = time.monotonic() + self.poll_timeout
        while True:
            first = self.bus.read(1)
            if first and first[0] not in IDLE_BYTES:
                break
            if time.monotonic() > deadline:
                raise TransportError('The eUICC did not answer on the bus (timeout).')
            time.sleep(0.001)
        rest = self.bus.read(1 + self.len_bytes)
        header = first + rest
        length = int.from_bytes(header[2:2 + self.len_bytes], 'big')
        edc_len = 1 if self.edc == 'lrc' else 2
        tail = self.bus.read(length + edc_len)
        frame = header + tail[:length]
        if self._edc(frame) != tail[length:length + edc_len]:
            raise _ChecksumError()
        return header[1], tail[:length]

    def _send(self, pcb: int, inf: bytes) -> None:
        self.bus.write(self.encode(pcb, inf))

    def _receive(self) -> Tuple[int, bytes]:
        for _ in range(3):
            try:
                return self._read_block()
            except _ChecksumError:
                self._send(0x80 | (self.nr << 4) | 0x01, b'')
        raise TransportError('Repeated checksum errors on the bus. Check the framing settings.')

    def _exchange_s_block(self, kind: int, inf: bytes) -> bytes:
        self._send(0xC0 | kind, inf)
        pcb, data = self._receive()
        if pcb != (0xE0 | kind):
            raise TransportError(f'Unexpected answer to S-block {kind:#x}: PCB {pcb:#04x}')
        self.ns = self.nr = 0
        return data

    # ---- Transport ---------------------------------------------------
    def transmit(self, apdu: Sequence[int]) -> Tuple[List[int], int, int]:
        payload = bytes(apdu)
        chunks = [payload[i:i + self.ifsc] for i in range(0, len(payload), self.ifsc)] or [b'']
        for index, chunk in enumerate(chunks):
            more = index < len(chunks) - 1
            self._send((self.ns << 6) | (0x20 if more else 0), chunk)
            self.ns ^= 1
            if more:
                pcb, _ = self._wait_ack()
                if (pcb & 0xC0) != 0x80:
                    raise TransportError(f'Expected an R-block during chaining, got PCB {pcb:#04x}')
        response = b''
        while True:
            pcb, data = self._wait_ack()
            if pcb & 0x80:
                raise TransportError(f'Unexpected block PCB {pcb:#04x} while waiting for the response')
            response += data
            self.nr = ((pcb >> 6) & 1) ^ 1
            if pcb & 0x20:
                self._send(0x80 | (self.nr << 4), b'')
                continue
            break
        if len(response) < 2:
            raise TransportError('Response shorter than a status word.')
        return list(response[:-2]), response[-2], response[-1]

    def _wait_ack(self) -> Tuple[int, bytes]:
        while True:
            pcb, data = self._receive()
            if (pcb & 0xE0) == 0xC0 and (pcb & 0x1F) == 0x03:
                self._send(0xE3, data)
                continue
            return pcb, data

    def close(self) -> None:
        close = getattr(self.bus, 'close', None)
        if close:
            close()


class _ChecksumError(Exception):
    pass
