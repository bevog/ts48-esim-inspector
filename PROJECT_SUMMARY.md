# Project summary

**TS.48 eSIM Profile Inspector** reads an eSIM/UICC profile through a USB reader, a modem, SPI/I2C/I3C, a dump, or a SAIP package; compares it file by file with GSMA TS.48 v7 or another profile; marks every difference; and exports the result. It is read-only and never exposes secrets.

Version: **2.0.0** · Entry points: `python -m src.gui`, `python -m src.cli`, `start.bat` / `start_web.bat`

---

## Architecture

```
          Desktop GUI (gui.py)   Browser GUI (webapp.py + web/)   CLI (cli.py)
                     \                    |                      /
                      +------------ app_service.py -------------+
                      |                   |                     |
        card_reader.py + euicc.py   profile_reader.py/saip.py   diff.py + comparator.py
        (read-only APDU allow-list) (dumps, SAIP via pySim)     (marks, verdict, TS.48 rules)
                      |                                         |
              transports/                                exporters.py
   pcsc | at_modem | t1 + buses (SPI, I2C, plug-in) |     md json xlsx csv docx pptx
   simulated                                              + secret leak check
```

Shared operations live in `src/app_service.py` (`scan`, `load_file`, `run_compare`, `make_report`, `export_report`, `environment_status`). The three front ends call these helpers; they do not reimplement scan or compare logic.

---

## Key decisions

| Decision | Why it matters |
|---|---|
| **One read path for every interface** | The scanner talks to a `Transport` with `transmit(apdu)`. PC/SC, modem, T=1 buses, and the simulated card all implement it, so the allow-list and scan logic stay shared. |
| **Allow-list, not deny-list** | Only SELECT, READ BINARY, READ RECORD, GET RESPONSE, STATUS, MANAGE CHANNEL open/close, VERIFY (user PIN), and five read-only ES10 STORE DATA payloads can be sent. |
| **Missing is never FF** | A missing file is `−`. All-FF content means present but unassigned. |
| **No false MATCH** | The bundled summary, unread files, unscanned files, structure-only comparisons, and unprovided secrets lead to INCOMPLETE EVIDENCE. |
| **Secrets as digests** | Secret file content becomes a digest in saved scans; secret SAIP elements get an in-memory keyed digest. Exports are scanned for secret content before they are kept. |
| **Official data stays outside the repo** | Complete TS.48 baselines come from the user’s official packages (directly or via `build-reference`). |

---

## Layout (high level)

| Path | Role |
|---|---|
| `src/` | Application (GUI, CLI, web, transports, compare, export) |
| `tests/` | Deterministic suite + synthetic profile |
| `reference_data/` | Bundled TS.48 v7 summary; `ts48_v7/` after `build-reference` |
| `packaging/` | Windows portable zip builder |
| `docs/USER_MANUAL.md` | Full end-user manual |
| `QUICKSTART.md` | First successful run |
| `TESTING.md` | How to run and extend tests |

---

## Interfaces

| Kind | Typical use |
|---|---|
| `pcsc` | USB CCID readers |
| `at` | Cellular modem (`csim` preferred, `crsm` fallback) |
| `spi` / `i2c` | Embedded eUICC via FTDI or Linux `/dev` |
| Plugin | I3C / custom bridges (`module:Class` or `path.py:Class`) |
| Simulated | Dump or package as a virtual card |
| File | JSON/text dump or SAIP (`.der` / `.zip` / folder) |

---

## Status

All features described in the [User Manual](docs/USER_MANUAL.md) are implemented. Default automated tests pass without hardware; optional SAIP decode tests run when `TS48_PACKAGE` and `PYSIM_PATH` are set. See [TESTING.md](TESTING.md).

---

## Related docs

- [README.md](README.md) — overview and install
- [QUICKSTART.md](QUICKSTART.md) — first run
- [docs/USER_MANUAL.md](docs/USER_MANUAL.md) — complete manual
- [TESTING.md](TESTING.md) — test suite
