"""
Card interfaces. Every interface exposes the same ``transmit(apdu)`` call, so the
read-only scanner runs unchanged over PC/SC, a modem AT port, SPI, I2C, I3C or a
simulated card.
"""

from typing import Any, Dict, List, Optional, Sequence, Tuple

INTERFACES = {
    'virtual': 'Virtual eSIM card (built-in, no hardware)',
    'pcsc': 'USB smart card reader (PC/SC)',
    'at': 'Cellular modem (AT commands)',
    'spi': 'SPI (eUICC through a bus bridge)',
    'i2c': 'I2C (eUICC through a bus bridge)',
    'i3c': 'I3C (eUICC through a bridge plug-in)',
    'simulated': 'Simulated card (from a dump or package)',
}


class TransportError(Exception):
    """Raised when an interface cannot be opened or a command cannot be delivered."""


class Transport:
    """Base class. Subclasses implement ``transmit``."""

    description = ''
    # True when the interface opens logical channels itself (for example AT+CCHO),
    # instead of the scanner sending MANAGE CHANNEL.
    native_channels = False

    def transmit(self, apdu: Sequence[int]) -> Tuple[List[int], int, int]:
        raise NotImplementedError

    def open_logical_channel(self, aid: bytes) -> Optional[int]:
        """Open a channel and select ``aid`` on it. Return the channel number, or None."""
        return None

    def close_logical_channel(self, channel: int) -> None:
        return None

    def close(self) -> None:
        return None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def open_transport(kind: str, options: Optional[Dict[str, Any]] = None) -> Transport:
    """Open an interface by kind. ``options`` holds the interface-specific settings."""
    options = dict(options or {})
    if kind == 'pcsc':
        from .pcsc import PcscTransport
        return PcscTransport(reader_name=options.get('reader') or None)
    if kind == 'at':
        from .at_modem import AtModemTransport
        return AtModemTransport(
            port=options.get('port') or '',
            baudrate=int(options.get('baudrate') or 115200),
            mode=options.get('at_mode') or 'csim',
            timeout=float(options.get('timeout') or 5.0),
        )
    if kind in ('spi', 'i2c', 'i3c'):
        from .buses import open_bus
        from .t1 import T1Transport
        bus = open_bus(kind, options)
        return T1Transport(bus, profile=options.get('framing') or 'gp', options=options)
    if kind == 'virtual':
        try:
            from ..virtual_card import open_virtual_card
        except (ImportError, ValueError):
            from virtual_card import open_virtual_card
        return open_virtual_card()
    if kind == 'simulated':
        from .simulated import SimulatedCard
        source = (options.get('source') or '').strip()
        try:
            from ..virtual_card import is_virtual_source, open_virtual_card
        except (ImportError, ValueError):
            from virtual_card import is_virtual_source, open_virtual_card
        if is_virtual_source(source):
            return open_virtual_card()
        if not source:
            raise TransportError(
                'The simulated card needs a dump/package file, or source=virtual for the built-in card.')
        return SimulatedCard.from_file(source)
    raise TransportError(f'Unknown interface: {kind}')


def list_devices(kind: str) -> List[str]:
    """Devices visible for an interface kind. Empty when none or when the driver is missing."""
    try:
        if kind == 'pcsc':
            from .pcsc import list_readers
            return list_readers()
        if kind == 'at':
            from .at_modem import list_serial_ports
            return list_serial_ports()
        if kind in ('spi', 'i2c'):
            from .buses import list_bus_devices
            return list_bus_devices(kind)
    except Exception:
        return []
    return []
