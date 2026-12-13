"""
Raw byte buses for embedded eUICCs: SPI, I2C and I3C.

Built-in drivers:

* Linux ``/dev/i2c-N`` (no extra package) and ``/dev/spidevB.C`` (``pip install spidev``).
* FTDI USB bridges such as FT232H through ``pyftdi`` (``pip install pyftdi``), for Windows,
  macOS and Linux, on SPI or I2C.

I3C has no common host API, so it is reached through a plug-in: a Python class named as
``module:Class`` or ``path/to/file.py:Class`` that accepts the options dict and provides
``write(bytes)``, ``read(n) -> bytes`` and ``close()``. The same plug-in hook works for any
vendor SPI/I2C bridge. Plug-ins execute local code and require ``INSPECTOR_ALLOW_PLUGINS=1``.
"""

import glob
import importlib
import importlib.util
import os
from typing import Any, Dict, List

from . import TransportError


def _int(value, default=0) -> int:
    if value in (None, ''):
        return default
    return int(value, 0) if isinstance(value, str) else int(value)


class LinuxI2CBus:
    I2C_SLAVE = 0x0703

    def __init__(self, bus_number: int, address: int):
        import fcntl
        path = f'/dev/i2c-{bus_number}'
        try:
            self.fd = os.open(path, os.O_RDWR)
            fcntl.ioctl(self.fd, self.I2C_SLAVE, address)
        except OSError as exc:
            raise TransportError(f'Could not open {path} at address {address:#04x}: {exc}') from exc
        self.description = f'I2C {path} @ {address:#04x}'

    def write(self, data: bytes) -> None:
        os.write(self.fd, data)

    def read(self, count: int) -> bytes:
        return os.read(self.fd, count)

    def close(self) -> None:
        os.close(self.fd)


class LinuxSpiBus:
    def __init__(self, bus_number: int, chip_select: int, speed_hz: int, mode: int):
        try:
            import spidev
        except ImportError as exc:
            raise TransportError('Install spidev for /dev/spidev access: pip install spidev') from exc
        self.spi = spidev.SpiDev()
        try:
            self.spi.open(bus_number, chip_select)
        except OSError as exc:
            raise TransportError(f'Could not open /dev/spidev{bus_number}.{chip_select}: {exc}') from exc
        self.spi.max_speed_hz = speed_hz
        self.spi.mode = mode
        self.description = f'SPI /dev/spidev{bus_number}.{chip_select} @ {speed_hz} Hz'

    def write(self, data: bytes) -> None:
        self.spi.xfer2(list(data))

    def read(self, count: int) -> bytes:
        return bytes(self.spi.xfer2([0xFF] * count))

    def close(self) -> None:
        self.spi.close()


class FtdiSpiBus:
    def __init__(self, url: str, chip_select: int, speed_hz: int, mode: int):
        try:
            from pyftdi.spi import SpiController
        except ImportError as exc:
            raise TransportError('Install pyftdi for FTDI bridges: pip install pyftdi') from exc
        self.controller = SpiController()
        try:
            self.controller.configure(url)
        except Exception as exc:
            raise TransportError(f'Could not open FTDI bridge {url}: {exc}') from exc
        self.port = self.controller.get_port(cs=chip_select, freq=speed_hz, mode=mode)
        self.description = f'SPI over FTDI {url}'

    def write(self, data: bytes) -> None:
        self.port.write(data)

    def read(self, count: int) -> bytes:
        return bytes(self.port.read(count))

    def close(self) -> None:
        self.controller.terminate()


class FtdiI2cBus:
    def __init__(self, url: str, address: int, speed_hz: int):
        try:
            from pyftdi.i2c import I2cController
        except ImportError as exc:
            raise TransportError('Install pyftdi for FTDI bridges: pip install pyftdi') from exc
        self.controller = I2cController()
        try:
            self.controller.configure(url, frequency=speed_hz)
        except Exception as exc:
            raise TransportError(f'Could not open FTDI bridge {url}: {exc}') from exc
        self.port = self.controller.get_port(address)
        self.description = f'I2C over FTDI {url} @ {address:#04x}'

    def write(self, data: bytes) -> None:
        self.port.write(data)

    def read(self, count: int) -> bytes:
        return bytes(self.port.read(count))

    def close(self) -> None:
        self.controller.terminate()


def _plugins_allowed() -> bool:
    """Bus plug-ins execute local code; require an explicit opt-in env flag."""
    return os.environ.get('INSPECTOR_ALLOW_PLUGINS', '').strip().lower() in {
        '1', 'true', 'yes', 'on',
    }


def load_plugin(spec: str, options: Dict[str, Any]):
    """Instantiate a bus plug-in named ``module:Class`` or ``file.py:Class``."""
    if not _plugins_allowed():
        raise TransportError(
            'Bus plug-ins are disabled by default (they execute local code). '
            'Set INSPECTOR_ALLOW_PLUGINS=1 only for plug-ins you trust, then retry.')
    if ':' not in spec:
        raise TransportError('A bus plug-in is named module:Class or path/to/file.py:Class.')
    target, class_name = spec.rsplit(':', 1)
    try:
        if target.endswith('.py'):
            module_spec = importlib.util.spec_from_file_location('esim_bus_plugin', target)
            module = importlib.util.module_from_spec(module_spec)
            module_spec.loader.exec_module(module)
        else:
            module = importlib.import_module(target)
        bus = getattr(module, class_name)(options)
    except TransportError:
        raise
    except Exception as exc:
        raise TransportError(f'Could not load bus plug-in {spec}: {exc}') from exc
    for method in ('write', 'read'):
        if not callable(getattr(bus, method, None)):
            raise TransportError(f'Bus plug-in {spec} has no {method}() method.')
    if not getattr(bus, 'description', ''):
        bus.description = f'plug-in {spec}'
    return bus


def open_bus(kind: str, options: Dict[str, Any]):
    plugin = options.get('plugin')
    if plugin:
        return load_plugin(plugin, options)
    driver = options.get('driver') or 'linux'
    if kind == 'i3c':
        raise TransportError(
            'I3C needs a bridge plug-in (module:Class). No vendor-neutral I3C host API exists, '
            'so the app does not ship a built-in I3C driver.')
    speed = _int(options.get('speed_hz'), 1_000_000 if kind == 'spi' else 400_000)
    if kind == 'i2c':
        address = _int(options.get('address'), 0x48)
        if driver == 'ftdi':
            return FtdiI2cBus(options.get('url') or 'ftdi://ftdi:232h/1', address, speed)
        return LinuxI2CBus(_int(options.get('bus'), 1), address)
    if kind == 'spi':
        cs = _int(options.get('cs'), 0)
        mode = _int(options.get('mode'), 0)
        if driver == 'ftdi':
            return FtdiSpiBus(options.get('url') or 'ftdi://ftdi:232h/1', cs, speed, mode)
        return LinuxSpiBus(_int(options.get('bus'), 0), cs, speed, mode)
    raise TransportError(f'Unknown bus: {kind}')


def list_bus_devices(kind: str) -> List[str]:
    pattern = '/dev/i2c-*' if kind == 'i2c' else '/dev/spidev*'
    devices = sorted(glob.glob(pattern))
    try:
        from pyftdi.ftdi import Ftdi
        for descriptor, interfaces in Ftdi.list_devices():
            devices.append(f'ftdi://{descriptor.vid:04x}:{descriptor.pid:04x}/{interfaces}')
    except Exception:
        pass
    return devices
