# Testing

```cmd
python -m pytest
```

All tests are deterministic. They need no card, reader, modem, bus bridge or official package: they use a synthetic TS.48-shaped profile (`tests/synthetic.py`, with a made-up secret value) served by the simulated card and by fake transports.

| File | Covers |
|---|---|
| `test_feature_coverage.py` | **Shipped feature gate:** check-setup + demo; CLI `--pin`/`--pin2`/`--adm`/`--adm-ref`; card VERIFY unlock / failed tries / refuse non-read VERIFY; `🔒` → INCOMPLETE; save-scan + batch-validate + `--differences-only`; offline `edit` + compare-again; browser UI (PIN/ADM, Save scan, Differences only, Editable only); web edit/validate APIs |
| `test_profile_edit.py` | Offline hex/record edits; refuse secrets/dirs; patch apply; serialize round-trip |
| `test_diff.py` | Self-comparison gives MATCH; missing PNN, OPL, GID1, GID2 and ISIM are `−` (never an FF match); byte and record offsets of `≠`; `+` vs `·` against complete and partial baselines; `🔒`; secret match / mismatch / not provided without values; the bundled summary never gives MATCH; best-fit selection |
| `test_transports.py` | Full discovery vs catalog; eUICC (EID, EUICCInfo1, profile list); cancel; refusal of UPDATE, PIN change/unblock and non-read STORE DATA before anything reaches the card; AT modem in CSIM mode (logical channels) and CRSM mode; T=1 framing with chained responses and CRC; I3C plug-in loading |
| `test_exporters.py` | All six formats written; marks present; no secret content; CSV companion files; inventory-only reports; differences-only filter; the leak check deletes a leaking file |
| `test_webapp.py` | Browser API: foreign Host and missing header refused, path traversal refused, upload → simulated scan → compare → export round trip, PIN not echoed, demo, save-scan download, secrets not served |
| `test_saip_and_dumps.py` | Built-in Profile Element listing and variant naming, keyed secret digests, text dumps, saved-scan round trip |
| `test_cli.py` | Exit codes, report files, simulated scans, check-setup, demo, save-scan, batch-validate, `--differences-only` |
| `test_comparator.py`, `test_reference.py`, `test_card_reader.py`, `test_security.py` | TS.48 rule checks, the bundled summary, the read-only reader (PIN1/PIN2/ADM VERIFY), redaction |

## Optional: official package tests

Two tests decode an official TS.48 package with pySim. They are skipped unless both are set:

```cmd
set TS48_PACKAGE=C:\path\to\TS48v5_SAIP2.3_NoBERTLV.der
set PYSIM_PATH=D:\pysim-master\pysim-master
python -m pytest tests/test_saip_and_dumps.py
```

## Manual checks with hardware

1. `python -m src.cli interfaces` lists the interfaces, the devices found and the optional components.
2. Read a known TS.48 test card with **Full discovery**, export JSON, then compare it with itself: `python -m src.cli compare scan.json scan.json` must exit 0.
3. Read the same card through a second interface (for example the modem in CSIM mode) and compare the two saved scans.
