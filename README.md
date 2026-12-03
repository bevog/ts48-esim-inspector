# TS.48 eSIM Profile Inspector

Read every file of an eSIM/UICC profile (plus eUICC information), compare it with the GSMA TS.48 v7 Generic Test Profile or another package/dump/saved scan, mark each difference, and export Markdown, JSON, Excel, CSV, Word, or PowerPoint.

The app is **read-only**: it never writes to, personalizes, enables, disables, or deletes anything on a card.

**Docs:** [User Manual](docs/USER_MANUAL.md) · [Quick Start](QUICKSTART.md) · [Testing](TESTING.md) · [Project summary](PROJECT_SUMMARY.md)

---

## What it does

- **Reads** via USB smart card reader (PC/SC), cellular modem (`AT+CSIM` / `AT+CRSM`), SPI or I2C (FTDI or Linux `/dev`), I3C/custom bridges through a plug-in, or a simulated card from a dump.
- **Scans** MF, EF_DIR, DF_TELECOM, ADF_USIM / ISIM / CSIM and sub-DFs (known-file catalog or full discovery), plus eUICC info: EID, EUICCInfo1/2, installed profiles, addresses.
- **Opens** JSON and text dumps and SAIP packages (`.der`, `.zip`, or folder; full decoding with pySim).
- **Compares** with TS.48 v7 (chosen variant or automatic best fit), or with another package, dump, or saved scan. Extra checks for GID1, GID2, PNN, OPL, EF_DIR, and ISIM.
- **Marks** each file: `=` same · `≠` differs · `−` missing · `+` extra · `·` outside a partial baseline · `?` not scanned · `🔒` not readable · `■` secret (match / mismatch / not provided only).
- **Verdicts:** MATCH, DIFFERS, or INCOMPLETE EVIDENCE (with reasons).
- **Protects secrets:** Ki/K, OPc, ADM, PIN, PUK, and activation data are never shown, logged, or exported; each export is scanned for leaks before it is kept.

---

## Use cases

| Scenario | Typical setup |
|---|---|
| TS.48 conformance | PC/SC + Full discovery + TS.48 Auto or official zip |
| QA / production sample | CLI `validate` + JSON/Excel |
| Field troubleshooting | PC/SC or AT modem + compare to a known-good scan |
| Package review | `--input profile.der` + official baseline zip |
| Training / demo | Simulated card + PowerPoint export |

---

## Portable Windows package

`TS48-eSIM-Inspector-2.0.0-win64.zip` bundles Python 3.12 and the required libraries. Unzip anywhere, run **Check Setup.bat**, then **Start Desktop GUI.bat** or **Start Browser GUI.bat**.

Build the zip yourself (Windows or Linux, needs network):

```cmd
python packaging/build_windows.py
```

Output goes to `dist/`. On Linux, Tk is extracted with `msiextract` (`msitools`).

---

## Install from source

Python **3.9+**.

```cmd
git clone https://github.com/bevog/ts48-esim-inspector.git
cd ts48-esim-inspector
pip install -r requirements.txt
```

| Dependency | Role |
|---|---|
| `pyscard` | PC/SC readers |
| `pyserial` | AT modem |
| `openpyxl` / `python-docx` / `python-pptx` | Excel / Word / PowerPoint |
| `click` | CLI |
| `pandas` / `jsonschema` | Supporting libs |
| `pytest` | Tests |

Optional:

```cmd
pip install pyftdi
```

For full SAIP decoding, point at a [pySim](https://github.com/osmocom/pysim) checkout (`--pysim-path` or `PYSIM_PATH`) and install that checkout’s requirements. Without pySim, SAIP import lists Profile Elements only.

---

## Run

| What | Windows | Any OS |
|---|---|---|
| Desktop GUI | `start.bat` | `python -m src.gui` |
| Browser GUI (`http://127.0.0.1:48148/`) | `start_web.bat` | `python -m src.cli serve` |
| CLI | | `python -m src.cli --help` |

### CLI examples

```cmd
python -m src.cli validate --reader --depth full -o report.xlsx -o report.md
python -m src.cli validate --interface at --opt port=COM5 -o report.docx
python -m src.cli validate --input profile.der --baseline file --baseline-file TS48_v7.0_SAIP2.3.zip -o diff.md
python -m src.cli compare baseline.json card_scan.json -o diff.pptx
python -m src.cli scan --reader --depth full -o card_scan.json
python -m src.cli build-reference --package TS48_v7.0_SAIP2.3.zip
python -m src.cli edit --input scan.json --key ADF.USIM/6F3E --hex FFFF -o edited.json
python -m src.cli edit-batch --dir ./profiles --patch edits.json --out-dir ./out --recursive
python -m src.cli interfaces
python -m src.cli readers
```

Offline content editing (GUI Files tab or `edit` / `edit-batch`) changes JSON/memory only — never the card. Secrets cannot be edited. Use `--dry-run` to validate patches without writing.

Exit codes for `validate` / `compare`: **0** match · **1** differs · **2** incomplete evidence · **3** error.

No hardware: choose **Simulated card** in the GUI, or pass a dump/package with `--input`.

---

## First read (GUI)

1. Insert the card (enabled profile) or open a dump/package.
2. **1 Source** → interface + reader (or file / simulated). Prefer **Full discovery** for a complete comparison.
3. **2 Compare with** → TS.48 v7 **Auto**, or another package/dump.
4. **Read card and compare** → check verdict, **Comparison** / **Applications** tabs.
5. **3 Export** → Excel, Word, JSON, Markdown, CSV, or PowerPoint.

Step-by-step: [QUICKSTART.md](QUICKSTART.md).

---

## TS.48 reference data

`reference_data/ts48_v7_reference.json` is a **summary** of verified TS.48 v7 checkpoints (GID1/GID2, PNN, OPL, ISIM/USIM AIDs, EF_DIR). Alone it yields at most INCOMPLETE EVIDENCE.

For a full comparison:

1. Use the official `TS48_v7.0_SAIP2.3` zip as **Another package**, or
2. Run `build-reference` once (needs pySim); variants appear under `reference_data/ts48_v7/` and in the GUI variant list.

Official packages are not shipped. Secret values are never copied from them.

---

## Project layout

```
src/
  gui.py            desktop GUI (tkinter)
  webapp.py, web/   browser GUI (local HTTP + SPA)
  cli.py            command line
  app_service.py    shared scan / compare / export helpers
  card_reader.py    read-only scanner (allow-listed APDUs)
  euicc.py          ES10 eUICC information
  transports/       pcsc, at_modem, t1 + buses, simulated
  saip.py           SAIP decoding (pySim when available)
  profile_reader.py dumps and profile model
  diff.py           marks and verdicts
  baseline.py       TS.48 baselines, build-reference
  comparator.py     TS.48 rule checks
  exporters.py      md / json / xlsx / csv / docx / pptx
  security.py       redaction + leak check
reference_data/     bundled summary (+ ts48_v7/ after build-reference)
docs/USER_MANUAL.md
tests/
packaging/          Windows portable build
```

Design notes: [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md).

---

## Programmatic use (advanced)

Front ends call module helpers in `src.app_service` (there is no separate `AppService` class):

```python
from src import app_service

profile = app_service.scan('pcsc', options={}, depth='full')
diff = app_service.run_compare(profile, kind='ts48', variant='auto')
report = app_service.make_report(profile, diff)
app_service.export_report(report, 'report.xlsx')
print(diff.verdict if diff else 'inventory only')
```

Or load a file instead of a live reader:

```python
profile = app_service.load_file('scan.json')
diff = app_service.run_compare(profile, kind='file', path='baseline.json')
```

Prefer the CLI for scripts and CI; it already returns stable exit codes.

---

## Testing

```cmd
python -m pytest
```

Tests use a synthetic profile and fake transports — no hardware or official package required. Optional official-package tests run when `TS48_PACKAGE` and `PYSIM_PATH` are set. Details: [TESTING.md](TESTING.md).

---

## Troubleshooting (short)

| Symptom | First check |
|---|---|
| No PC/SC reader | Driver; Windows Smart Card service; `python -m src.cli readers` |
| SELECT MF failed | Reseat card; UICC orientation |
| Many `🔒` | Re-read with PIN (prefer GUI so PIN is not in shell history) |
| Never MATCH vs TS.48 | Official package or `build-reference`, not only the bundled summary |
| SAIP shows only Profile Elements | Install pySim and set `PYSIM_PATH` |

Full guide: [User Manual §11](docs/USER_MANUAL.md#11-troubleshooting).

---

## License

See [LICENSE](LICENSE).
