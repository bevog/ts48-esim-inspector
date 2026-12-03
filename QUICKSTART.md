# Quick Start

Get a first successful read and comparison in a few minutes. For full detail, see the [User Manual](docs/USER_MANUAL.md).

---

## Choose your path

| Path | When to use | Start at |
|---|---|---|
| **Portable Windows package** | Testing a real card without installing Python | [A](#a-portable-windows-package) |
| **From source** | Developers, Linux/macOS, or customization | [B](#b-from-source) |
| **No hardware** | Training, demos, offline package review | [C](#c-no-hardware-simulated-or-file) |

---

## A. Portable Windows package

1. Unzip `TS48-eSIM-Inspector-2.0.0-win64.zip` to any folder (for example `C:\TS48-Inspector`).
2. Plug in a USB smart card reader and insert the card. The profile under test must be the **enabled** one.
3. Double-click **Check Setup.bat**. Confirm the reader appears under PC/SC readers.
4. Double-click **Start Desktop GUI.bat** or **Start Browser GUI.bat** (keep the black window open for the browser GUI).
5. Continue at [step 3 below](#3-configure-source).

If Windows SmartScreen warns about a `.bat` file: **More info** → **Run anyway**.

---

## B. From source

Requirements: Python 3.9+ (tick “Add python.exe to PATH” on Windows).

```cmd
cd <app folder>
pip install -r requirements.txt
```

Start one of:

| Interface | Windows | Any OS |
|---|---|---|
| Desktop GUI | `start.bat` | `python -m src.gui` |
| Browser GUI | `start_web.bat` | `python -m src.cli serve` |
| CLI help | | `python -m src.cli --help` |

Browser GUI opens at `http://127.0.0.1:48148/`.

---

## C. No hardware (simulated or file)

1. Start the desktop or browser GUI.
2. In **1 Source**, choose **Simulated card** and pick a dump/package, **or** choose **Open a file**.
3. Continue at [step 4](#4-choose-baseline).

Useful for training and for reviewing a SAIP package without a reader.

---

## 3. Configure source

In **1 Source**:

1. Keep **Read a card** (unless using path C).
2. Interface: **USB smart card reader (PC/SC)** for a normal USB reader.
3. Select the reader (↻ refreshes the list). Empty = first reader with a card.
4. Scan depth:
   - **Known files** — fast (~30 s). Good first pass.
   - **Full discovery** — slower (~1–3 min). Needed for a complete comparison and fewer `?` marks.
5. PIN: leave blank unless files are PIN-protected. Each wrong PIN costs an attempt; the app never stores the PIN.

---

## 4. Choose baseline

In **2 Compare with**:

| Goal | Setting |
|---|---|
| Typical TS.48 check | **TS.48 v7 Generic Test Profile**, variant **Auto** |
| Full MATCH against official packages | **Another package…** → official `TS48_v7.0_SAIP2.3` zip (needs [pySim](docs/USER_MANUAL.md#21-option-b-run-from-source)) |
| Inventory only | **No comparison** |

> The bundled TS.48 summary alone never yields **MATCH**. At best you get **INCOMPLETE EVIDENCE**. For MATCH, use official packages as the baseline or run `build-reference` once (see below).

---

## 5. Read and review

1. Click **Read card and compare** (or **Open file and compare**).
2. Watch progress; use the **Log** tab for detail. **Cancel** is safe (read-only).
3. Read the verdict banner:

| Verdict | Meaning |
|---|---|
| **MATCH** | Baseline complete and every checked file identical |
| **DIFFERS** | At least one real difference (`≠`, `−`, `+`, app/secret mismatch) |
| **INCOMPLETE EVIDENCE** | No hard difference found, but something blocks MATCH |

4. **Comparison** tab: enable **Differences only**, click a row for expected vs actual bytes.
5. **Applications** tab: confirm USIM/ISIM status (especially ISIM on a logical channel).
6. **3 Export**: Excel (analysis), Word (formal report), JSON (re-import as baseline), Markdown, CSV, or PowerPoint.

---

## Marks at a glance

| Mark | Meaning |
|---|---|
| `=` | Same as baseline |
| `≠` | Present but structure, size, or content differs |
| `−` | In baseline, missing in profile |
| `+` | In profile, not in baseline (complete baselines only) |
| `·` | In profile, outside a partial baseline |
| `?` | In baseline, not scanned — use Full discovery |
| `🔒` | Present but not readable (PIN) |
| `■` | Secret: match / mismatch / not provided only |

---

## Useful CLI one-liners

```cmd
python -m src.cli validate --reader -o report.xlsx
python -m src.cli validate --reader --depth full -o report.xlsx -o report.md
python -m src.cli validate --input profile.der --baseline file --baseline-file TS48_v7.0_SAIP2.3.zip -o diff.xlsx
python -m src.cli scan --reader --depth full -o inventory.json
python -m src.cli edit --input scan.json --key ADF.USIM/6F3E --hex FFFF -o edited.json
python -m src.cli edit-batch --dir ./profiles --patch edits.json --out-dir ./out --recursive
python -m src.cli interfaces
python -m src.cli readers
```

Offline content editing (GUI Files tab or CLI above) changes memory/JSON only — it never writes to the card. Secrets cannot be edited. Add `--dry-run` to validate without writing.

Exit codes for `validate` / `compare`: **0** match · **1** differs · **2** incomplete evidence · **3** error.

Build complete TS.48 variant baselines once (requires pySim and the official zip):

```cmd
python -m src.cli build-reference --package TS48_v7.0_SAIP2.3.zip --pysim-path D:\pysim-master\pysim-master
```

---

## If something fails

| Symptom | First check |
|---|---|
| No PC/SC reader | Driver installed; Windows **Smart Card** service running; ↻ |
| SELECT MF failed | Reseat card; correct orientation; card is a UICC |
| Many `🔒` | Re-read with the correct PIN |
| Never MATCH vs TS.48 | Use official package or `build-reference`, not only the bundled summary |
| Many `?` | Switch to Full discovery |

Full troubleshooting: [User Manual §11](docs/USER_MANUAL.md#11-troubleshooting).
