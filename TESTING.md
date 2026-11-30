# Testing

How to run and extend the automated tests for the TS.48 eSIM Profile Inspector.

---

## Quick run

```cmd
pip install -r requirements.txt
python -m pytest
```

All default tests are deterministic. They need **no** card, reader, modem, bus bridge, or official GSMA package. They use a synthetic TS.48-shaped profile (`tests/synthetic.py`) served by the simulated card and by fake transports.

Optional coverage report:

```cmd
pip install pytest-cov
python -m pytest --cov=src --cov-report=term-missing
```

---

## What the suite covers

| File | Focus |
|---|---|
| `test_diff.py` | Self-comparison → MATCH; missing PNN/OPL/GID1/GID2/ISIM as `−` (never an FF match); byte/record offsets for `≠`; `+` vs `·` for complete vs partial baselines; `🔒`; secret match/mismatch/not provided without values; bundled summary never MATCH; best-fit selection |
| `test_transports.py` | Full discovery vs catalog; eUICC (EID, EUICCInfo1, profile list); cancel; refusal of UPDATE, PIN change/unblock, and non-read STORE DATA before anything reaches the card; AT modem CSIM (logical channels) and CRSM; T=1 chaining and CRC; I3C plug-in loading |
| `test_exporters.py` | All six export formats; marks present; no secret content; CSV companions; inventory-only reports; leak check deletes a leaking file |
| `test_webapp.py` | Browser API: foreign Host and missing header refused; path traversal refused; upload → simulated scan → compare → export round trip; PIN not echoed; secrets not served |
| `test_saip_and_dumps.py` | Profile Element listing and variant naming; keyed secret digests; text dumps; saved-scan round trip |
| `test_cli.py` | Exit codes; report files; simulated scans |
| `test_comparator.py` | TS.48 rule checks (critical files, ISIM/EF_DIR) |
| `test_reference.py` | Bundled summary integrity |
| `test_card_reader.py` | Read-only scanner behaviour |
| `test_security.py` | Redaction rules |

Rough size of the default suite: on the order of **100+** tests (exact count: `python -m pytest --collect-only -q`).

---

## Project conventions that matter for tests

- **Missing is never FF.** A file that does not exist is `−`, even if the baseline content is all `FF`.
- **Allow-list, not deny-list.** Only SELECT, READ BINARY, READ RECORD, GET RESPONSE, STATUS, MANAGE CHANNEL, VERIFY (user PIN), and five read-only ES10 STORE DATA payloads may leave the scanner.
- **Secrets as digests.** Exporters must never emit Ki/OPc/ADM/PIN/PUK/activation material; the suite asserts that.
- **No false MATCH.** Partial baselines, unread files, and unprovided secrets lead to INCOMPLETE EVIDENCE.

---

## Useful pytest invocations

```cmd
python -m pytest -v
python -m pytest tests/test_diff.py
python -m pytest -k "isim or gid"
python -m pytest --lf
python -m pytest --tb=short
```

---

## Optional: official package tests

Two tests decode a real TS.48 package with pySim. They are **skipped** unless both environment variables are set:

```cmd
REM Windows
set TS48_PACKAGE=C:\path\to\TS48v5_SAIP2.3_NoBERTLV.der
set PYSIM_PATH=D:\pysim-master\pysim-master
python -m pytest tests/test_saip_and_dumps.py -v
```

```bash
# Linux / macOS
export TS48_PACKAGE=/path/to/TS48_v7.0_SAIP2.3.zip
export PYSIM_PATH=/path/to/pysim
python -m pytest tests/test_saip_and_dumps.py -v
```

pySim is not on PyPI. Install that checkout’s own `requirements.txt` before running these tests.

---

## Manual checks with hardware

Use these after automated tests pass, when validating a real reader or modem.

1. **Environment**
   ```cmd
   python -m src.cli interfaces
   python -m src.cli readers
   ```
   Confirm PC/SC (or modem port) and optional components (pyscard, pyserial, pyftdi, pySim).

2. **Self-compare**
   ```cmd
   python -m src.cli scan --reader --depth full -o scan.json
   python -m src.cli compare scan.json scan.json
   ```
   Exit code must be **0** (MATCH).

3. **Cross-interface**
   Read the same enabled profile through a second interface (for example AT modem in CSIM mode), then:
   ```cmd
   python -m src.cli compare scan_pcsc.json scan_modem.json -o cross.md
   ```
   Expect MATCH or only transport-related gaps (CRSM cannot see ISIM/eUICC).

4. **Export leak check**
   Export Excel/Word/Markdown from a live read and confirm secret files show only match/mismatch/not provided — never raw bytes.

5. **Portable package (Windows)**
   Run **Check Setup.bat**, then **Start Desktop GUI.bat**, and repeat a Full discovery against a known TS.48 test card.

---

## Adding a test

1. Prefer synthetic data in `tests/synthetic.py` or fixtures under `tests/fixtures/`.
2. Do not commit real profiles, dumps with IMSI/Ki, or official GSMA packages.
3. For transport behaviour, extend the fake buses in `test_transports.py` rather than requiring hardware.
4. For new export formats, assert both content and the secret leak scan.
5. Keep tests deterministic: no wall-clock sleeps, no random IDs without seeds.

Example skeleton:

```python
from tests.synthetic import build_profile


def test_new_behaviour():
    profile = build_profile(include_isim=True)
    assert any(key.endswith('/6F3E') or key == '6F3E' for key in profile.files)
```

Copy patterns from neighbouring tests (`test_diff.py`, `test_cli.py`) rather than inventing new helpers.

---

## Continuous integration notes

Suggested CI job (no secrets, no hardware):

```yaml
- name: Install
  run: pip install -r requirements.txt
- name: Test
  run: python -m pytest -q
```

Do **not** set `TS48_PACKAGE` in public CI unless the package is licensed for that environment.

Exit codes from the product CLI (separate from pytest):

| Code | `validate` / `compare` |
|---|---|
| 0 | MATCH |
| 1 | DIFFERS |
| 2 | INCOMPLETE EVIDENCE |
| 3 | Error |

---

## Related docs

- [User Manual](docs/USER_MANUAL.md) — end-user behaviour and security rules
- [QUICKSTART.md](QUICKSTART.md) — first successful run
- [PROJECT_SUMMARY.md](PROJECT_SUMMARY.md) — architecture and design decisions
