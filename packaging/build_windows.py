"""
Build the portable Windows package: one zip with its own Python, every dependency and
double-click launchers. Nothing is installed on the target PC.

Runs on Windows, Linux or macOS (it downloads Windows wheels, it does not compile):

    python packaging/build_windows.py

Needs internet access to python.org and PyPI. On Linux/macOS, ``msiextract`` (msitools)
is used to unpack Tk for the desktop GUI; without it the bundle still has the browser GUI.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY_VERSION = '3.12.8'
APP_NAME = 'TS48-eSIM-Inspector'
APP_VERSION = '2.0.0'
APP_ITEMS = ['src', 'reference_data', 'docs', 'README.md', 'QUICKSTART.md', 'LICENSE', 'requirements.txt']
SKIP_NAMES = {'__pycache__', '.pytest_cache', 'reporter.py'}
TK_DLLS = ['_tkinter.pyd', 'tcl86t.dll', 'tk86t.dll', 'zlib1.dll']

LAUNCHERS = {
    'Start App.bat': r'''@echo off
title TS.48 eSIM Profile Inspector
cd /d "%~dp0"
chcp 65001 >nul
echo Starting the TS.48 eSIM Profile Inspector in your browser...
echo Keep this window open while you use the app. Close it to stop the app.
echo.
"%~dp0python\python.exe" -m src.cli serve %*
if errorlevel 1 pause
''',
    'Start Browser GUI.bat': r'''@echo off
REM Compatibility alias for Start App.bat
cd /d "%~dp0"
call "%~dp0Start App.bat" %*
''',
    'Start Desktop GUI.bat': r'''@echo off
cd /d "%~dp0"
set "TCL_LIBRARY=%~dp0python\tcl\tcl8.6"
set "TK_LIBRARY=%~dp0python\tcl\tk8.6"
start "" "%~dp0python\pythonw.exe" -m src.gui
''',
    'Check Setup.bat': r'''@echo off
chcp 65001 >nul
cd /d "%~dp0"
"%~dp0python\python.exe" -m src.cli check-setup
echo.
pause
''',
    'Command Prompt Here.bat': r'''@echo off
cd /d "%~dp0"
chcp 65001 >nul
set "PATH=%~dp0python;%PATH%"
set "PYTHONIOENCODING=utf-8"
echo Bundled Python is on PATH. Examples:
echo   python -m src.cli validate --reader --depth full -o report.xlsx -o report.md
echo   python -m src.cli scan --reader --depth full -o card_scan.json
echo   python -m src.cli --help
cmd /k
''',
    'Install pySim Support.bat': r'''@echo off
cd /d "%~dp0"
set "PYSIM=%~1"
if "%PYSIM%"=="" set "PYSIM=D:\pysim-master\pysim-master"
if not exist "%PYSIM%\pySim" (
    echo pySim was not found in %PYSIM%
    echo Usage: "Install pySim Support.bat" "C:\path\to\pysim"
    pause
    exit /b 1
)
echo Installing pySim's requirements into the bundled Python (needs internet)...
"%~dp0python\python.exe" -m pip install --no-warn-script-location -r "%PYSIM%\requirements.txt"
echo.
echo Done. Start the app; it finds pySim in %PYSIM% automatically
echo (other folders: set PYSIM_PATH, or use --pysim-path on the command line).
pause
''',
}

README_FIRST = f'''TS.48 eSIM Profile Inspector {APP_VERSION} - portable Windows package
=====================================================================

Nothing to install: this folder contains its own Python and every library.
Unzip it anywhere (for example C:\\TS48-Inspector) and double-click:

  Start App.bat           Opens the one app in your browser (http://127.0.0.1:48148/).
                          Keep the black window open while you work.
  Start Browser GUI.bat   Same as Start App.bat (compatibility alias).
  Start Desktop GUI.bat   Optional desktop window for the same app.
  Check Setup.bat         Lists the card readers, modem ports and optional parts found.
  Command Prompt Here.bat Command line (python -m src.cli --help).
  Install pySim Support.bat
                          Optional, for decoding SAIP packages with your pySim copy
                          (default D:\\pysim-master\\pysim-master). Needs internet.

Testing with a real eSIM card (USB reader, for example Identiv uTrust 4701 F)
1. Plug in the reader and insert the card. Windows installs the reader driver
   automatically; the "Smart Card" service must be running (it is by default).
2. Run "Check Setup.bat": your reader must appear under "PC/SC readers".
3. Start the app, keep "Read a card", interface "USB smart card reader (PC/SC)",
   pick the reader, choose "Full discovery", then "Read card and compare".
4. Export the result (Markdown, JSON, Excel, CSV, Word, PowerPoint).

The app only reads. It never writes to, enables, disables or deletes anything on
the card. Enter a PIN only if files are PIN-protected: each wrong PIN uses an attempt.

Full manual: docs\\USER_MANUAL.md
If Windows SmartScreen warns about the .bat files, choose "More info" > "Run anyway".
'''


def log(message: str) -> None:
    print(f'[build] {message}', flush=True)


def download(url: str, target: Path) -> Path:
    if target.exists():
        return target
    log(f'download {url}')
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + '.part')
    with urllib.request.urlopen(url, timeout=120) as response, open(tmp, 'wb') as handle:
        shutil.copyfileobj(response, handle)
    tmp.rename(target)
    return target


def install_python(cache: Path, py_dir: Path) -> None:
    embed = download(f'https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip',
                     cache / f'python-{PY_VERSION}-embed-amd64.zip')
    with zipfile.ZipFile(embed) as archive:
        archive.extractall(py_dir)
    short = ''.join(PY_VERSION.split('.')[:2])
    (py_dir / f'python{short}._pth').write_text(
        f'python{short}.zip\n.\nLib\nLib\\site-packages\n..\nimport site\n', encoding='ascii')


def install_tk(cache: Path, py_dir: Path) -> bool:
    msi = download(f'https://www.python.org/ftp/python/{PY_VERSION}/amd64/tcltk.msi', cache / f'tcltk-{PY_VERSION}.msi')
    with tempfile.TemporaryDirectory() as tmp:
        if os.name == 'nt':
            command = ['msiexec', '/a', str(msi), '/qn', f'TARGETDIR={tmp}']
        elif shutil.which('msiextract'):
            command = ['msiextract', '-C', tmp, str(msi)]
        else:
            log('msiextract not found: the desktop GUI will be missing (install msitools)')
            return False
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
        source = Path(tmp)
        for name in TK_DLLS:
            shutil.copy2(source / 'DLLs' / name, py_dir / name)
        shutil.copytree(source / 'Lib' / 'tkinter', py_dir / 'Lib' / 'tkinter',
                        ignore=shutil.ignore_patterns('test', '__pycache__'))
        shutil.copytree(source / 'tcl', py_dir / 'tcl',
                        ignore=shutil.ignore_patterns('*.lib', '*.sh', 'nmake', 'tix*', 'demos'))
    return True


def install_packages(py_dir: Path) -> None:
    short = '.'.join(PY_VERSION.split('.')[:2])
    target = py_dir / 'Lib' / 'site-packages'
    log('install Windows wheels')
    subprocess.run([
        sys.executable, '-m', 'pip', 'install', '--quiet', '--disable-pip-version-check',
        '--only-binary=:all:', '--platform', 'win_amd64', '--python-version', short,
        '--implementation', 'cp', '--target', str(target), '--no-compile',
        '-r', str(ROOT / 'packaging' / 'requirements-windows.txt'),
    ], check=True)
    for folder in target.glob('*'):
        if folder.name in ('bin', 'Scripts'):
            shutil.rmtree(folder)


def copy_app(stage: Path) -> None:
    def ignore(_dir, names):
        return [name for name in names if name in SKIP_NAMES]

    for item in APP_ITEMS:
        source = ROOT / item
        if source.is_dir():
            shutil.copytree(source, stage / item, ignore=ignore)
        elif source.exists():
            shutil.copy2(source, stage / item)


def build(out_dir: Path, cache: Path) -> Path:
    name = f'{APP_NAME}-{APP_VERSION}-win64'
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp) / name
        py_dir = stage / 'python'
        py_dir.mkdir(parents=True)
        install_python(cache, py_dir)
        has_tk = install_tk(cache, py_dir)
        install_packages(py_dir)
        copy_app(stage)
        for filename, text in LAUNCHERS.items():
            if filename == 'Start Desktop GUI.bat' and not has_tk:
                continue
            (stage / filename).write_text(text.replace('\n', '\r\n'), encoding='ascii', newline='')
        (stage / 'README-FIRST.txt').write_text(README_FIRST.replace('\n', '\r\n'), encoding='utf-8', newline='')
        out_dir.mkdir(parents=True, exist_ok=True)
        archive = out_dir / f'{name}.zip'
        archive.unlink(missing_ok=True)
        log(f'write {archive}')
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as handle:
            for path in sorted(stage.rglob('*')):
                if path.is_file():
                    handle.write(path, path.relative_to(stage.parent).as_posix())
    log(f'done: {archive} ({archive.stat().st_size / 1e6:.1f} MB)')
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', default=str(ROOT / 'dist'), help='Output folder (default dist/)')
    parser.add_argument('--cache', default=str(ROOT / 'packaging' / '.cache'), help='Download cache')
    args = parser.parse_args()
    build(Path(args.out), Path(args.cache))


if __name__ == '__main__':
    main()
