# TS.48 eSIM Profile Inspector

Reads every file of an eSIM/UICC profile, plus the eUICC information, and compares it with the GSMA TS.48 v7 Generic Test Profile (Annex A) or with another profile package, dump or saved scan. Every file gets a difference mark, and the result exports to Markdown, JSON, Excel, CSV, Word or PowerPoint.

The app is read-only: it never writes to, personalizes, enables, disables or deletes anything on a card.

Full documentation: **[User Manual](docs/USER_MANUAL.md)**.

## What it does

- **Reads** through a USB smart card reader (PC/SC), a cellular modem (`AT+CSIM`/`AT+CCHO`/`AT+CGLA` or `AT+CRSM`), SPI or I2C (FTDI bridge or Linux devices, T=1 framing), I3C or any other bridge through a plug-in, or a simulated card built from a dump.
- **Scans** the MF, EF_DIR, DF_TELECOM, ADF_USIM, ADF_ISIM, ADF_CSIM and their sub-DFs, either from the known-file catalog or by full discovery of every file ID. It also reads the eUICC information: EID, EUICCInfo1/2, installed profiles and addresses.
- **Opens** JSON and text dumps and SAIP packages (.der, .zip or folder; full decoding with pySim).
- **Compares** with TS.48 v7 (choose a package variant or let it pick the best fit), or with another package, dump or saved scan. GID1, GID2, PNN, OPL, EF_DIR and ISIM get extra checks.
- **Marks** each file: `=` same, `≠` differs (differing bytes highlighted), `−` missing, `+` extra, `·` outside a partial baseline, `?` not scanned, `🔒` not readable, `■` secret (match / mismatch / not provided only).
- **Verdict**: MATCH, DIFFERS or INCOMPLETE EVIDENCE, with the reasons.
- **Protects secrets**: Ki/K, OPc, ADM, PIN, PUK and activation data are never shown, logged or exported, and each export is checked for leaks before it is kept.

## Portable Windows package (no installation)

`TS48-eSIM-Inspector-2.0.0-win64.zip` contains its own Python 3.12, Tk and every library (pyscard, pyserial, pyftdi, openpyxl, python-docx, python-pptx, click). Unzip it anywhere and double-click **Start Browser GUI.bat** or **Start Desktop GUI.bat**. **Check Setup.bat** lists the card readers it finds. `README-FIRST.txt` in the zip explains how to test a real card.

To build the zip yourself (on Windows or Linux, with internet access):

```cmd
python packaging/build_windows.py
```

The zip is written to `dist/`. On Linux the Tk files are extracted with `msiextract` (package `msitools`).

## Install from source

Python 3.9 or later.

```cmd
pip install -r requirements.txt
```

Optional: `pip install pyftdi` for FTDI SPI/I2C bridges, and a pySim checkout for SAIP package decoding (for example `D:\pysim-master\pysim-master`; set it with `--pysim-path` or `PYSIM_PATH`). Neither is required.

## Run

| What | Windows | Any OS |
|---|---|---|
| Desktop GUI | `start.bat` | `python -m src.gui` |
| Browser GUI (http://127.0.0.1:48148/) | `start_web.bat` | `python -m src.cli serve` |
| Command line | | `python -m src.cli --help` |

Command-line examples:

```cmd
python -m src.cli validate --reader --depth full -o report.xlsx -o report.md
python -m src.cli validate --interface at --opt port=COM5 -o report.docx
python -m src.cli validate --input profile.der --baseline file --baseline-file TS48_v7.0_SAIP2.3.zip -o diff.md
python -m src.cli compare baseline.json card_scan.json -o diff.pptx
python -m src.cli scan --reader --depth full -o card_scan.json
python -m src.cli build-reference --package TS48_v7.0_SAIP2.3.zip
```

Exit codes: 0 match, 1 differs, 2 incomplete evidence, 3 error.

To try the app without hardware, choose **Simulated card** as the interface and pick any dump, saved scan or package.

## TS.48 reference data

`reference_data/ts48_v7_reference.json` is a bundled **summary** of the verified TS.48 v7 points (GID1/GID2, PNN, OPL, ISIM and USIM AIDs, EF_DIR). It is not a complete file list, so on its own it can give at most INCOMPLETE EVIDENCE. For a full comparison, use the official TS.48 v7 SAIP packages as the baseline, or build per-variant baselines once with `build-reference` (needs pySim). The official packages are not included, and no secret values are copied from them.

## Project layout

```
src/
  gui.py            desktop GUI (tkinter)
  webapp.py, web/   browser GUI (local HTTP server + single-page front end)
  cli.py            command line
  app_service.py    shared operations used by all three front ends
  card_reader.py    read-only scanner (allow-listed APDUs, catalog / full discovery)
  euicc.py          ES10 eUICC information reads
  transports/       pcsc, at_modem, t1 + buses (SPI/I2C/plug-ins), simulated card
  saip.py           SAIP package decoding (pySim when available)
  profile_reader.py dumps (JSON, text) and the profile data model
  diff.py           file-by-file comparison, marks and verdicts
  baseline.py       TS.48 baselines, saved scans, build-reference
  comparator.py     TS.48 rule checks (critical files, ISIM/EF_DIR)
  exporters.py      Markdown, JSON, Excel, CSV, Word, PowerPoint
  security.py       redaction
reference_data/     bundled TS.48 v7 summary (and ts48_v7/ after build-reference)
docs/USER_MANUAL.md
tests/
```

## Tests

```cmd
python -m pytest
```

The tests are deterministic and use a synthetic TS.48-shaped profile and fake transports (modem, T=1 bus, plug-in), so no hardware or official package is needed. Two extra tests run against an official package when `TS48_PACKAGE` and `PYSIM_PATH` are set. See [TESTING.md](TESTING.md).

## License

See [LICENSE](LICENSE).
