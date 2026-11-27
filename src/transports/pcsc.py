"""USB smart card readers through the operating system's PC/SC service (pyscard)."""

from typing import List, Optional, Sequence, Tuple

from . import Transport, TransportError


def list_readers() -> List[str]:
    try:
        from smartcard.System import readers
    except ImportError:
        return []
    try:
        return [str(reader) for reader in readers()]
    except Exception:
        return []


class PcscTransport(Transport):
    def __init__(self, reader_name: Optional[str] = None):
        try:
            from smartcard.System import readers
        except ImportError as exc:
            raise TransportError('pyscard is not installed. Install it with: pip install pyscard') from exc
        try:
            available = list(readers())
        except Exception as exc:
            raise TransportError(f'PC/SC reader enumeration failed: {exc}') from exc
        if not available:
            raise TransportError('No PC/SC readers found. Connect a reader and insert the card.')
        if reader_name:
            reader = next((item for item in available if reader_name in str(item)), None)
            if reader is None:
                names = ', '.join(str(item) for item in available)
                raise TransportError(f"Reader '{reader_name}' not found. Available: {names}")
        else:
            reader = available[0]
        self.description = str(reader)
        try:
            self._connection = reader.createConnection()
            self._connection.connect()
        except Exception as exc:
            raise TransportError(f'Could not connect to the card in {reader}: {exc}') from exc

    def transmit(self, apdu: Sequence[int]) -> Tuple[List[int], int, int]:
        data, sw1, sw2 = self._connection.transmit(list(apdu))
        return list(data), int(sw1), int(sw2)

    def close(self) -> None:
        try:
            self._connection.disconnect()
        except Exception:
            pass
