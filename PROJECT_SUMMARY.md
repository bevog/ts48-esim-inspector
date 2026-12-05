# Project summary

**TS.48 eSIM Profile Inspector** reads an eSIM/UICC profile through a USB reader, a modem, SPI/I2C/I3C or a dump, compares it file by file with GSMA TS.48 v7 or another profile, marks every difference, and exports the result. It is read-only and never exposes secrets.

## Architecture

```
          Desktop GUI (gui.py)   Browser GUI (webapp.py + web/)   CLI (cli.py)
     Using/Help/Tools + F1     Using/Tools ▾ + /manual     inspect/find/self-test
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

## Key decisions

- **One read path for every interface.** The scanner talks to a `Transport` with `transmit(apdu)`; PC/SC, modem, T=1 buses and the simulated card all implement it, so the allow-list and the scan logic are shared.
- **Allow-list, not deny-list.** Only SELECT, READ BINARY, READ RECORD, GET RESPONSE, STATUS, MANAGE CHANNEL open/close, VERIFY (user PIN) and five read-only ES10 STORE DATA payloads can be sent.
- **Missing is never FF.** A missing file is `−`. All-FF content means present but unassigned.
- **No false MATCH.** The bundled summary, unread files, unscanned files, structure-only comparisons and unprovided secrets lead to INCOMPLETE EVIDENCE.
- **Secrets as digests.** Secret file content becomes a digest in saved scans; secret SAIP elements get an in-memory keyed digest. Exports are scanned for secret content before they are kept.
- **Official data stays outside the repository.** Complete TS.48 baselines come from the user's official packages (directly or through `build-reference`).

## Status

All features in the [User Manual](docs/USER_MANUAL.md) are implemented. Packaging is via `pyproject.toml` (`pip install -e ".[dev]"`); GitHub Actions runs pytest on Python 3.9–3.12. Offline automated tests pass (optional official-package cases skip without `TS48_PACKAGE` / `PYSIM_PATH`).
