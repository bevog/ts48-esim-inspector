# TS.48 eSIM Profile Inspector — User Manual

Version 2.0 · For field application engineers (FAEs) and test engineers

---

## 1. What the app is for

The app reads every file and its content from an eSIM/UICC profile, together with the eUICC information, and compares the result with a baseline. The main baseline is the GSMA TS.48 v7 Generic Test Profile (Annex A). Another SAIP package, a dump or a saved scan can be the baseline instead. The app gives a verdict, lists every file with a difference mark, and exports the result.

Typical questions it answers:

- Was this profile built as TS.48 v7 describes, and which package variant does it resemble most?
- Are EF_GID1, EF_GID2, EF_PNN and EF_OPL present, with the expected structure and content?
- Is the ISIM application present in EF_DIR, and can it be selected (on the basic channel or on a logical channel)?
- Which files are missing, which are extra, which have the wrong structure or size, and which bytes differ?
- What does the eUICC report: EID, EUICCInfo1/2, installed profiles and their state?

The app is read-only. It never writes to, personalizes, enables, disables or deletes anything on a card or a profile.

### 1.1 Feature status

Every feature in this manual is available.

| Area | Feature |
|---|---|
| GUI | Desktop GUI (tkinter) and browser GUI (served on this computer only) |
| Reading interface | USB smart card reader (PC/SC, for example Identiv uTrust 4701 F) |
| Reading interface | Cellular modem AT commands: `AT+CSIM` with `AT+CCHO`/`AT+CGLA`/`AT+CCHC`, or `AT+CRSM` |
| Reading interface | SPI and I2C through an FTDI bridge or Linux `/dev/spidev` / `/dev/i2c-N`; I3C and other bridges through a plug-in |
| Reading interface | Simulated card from a dump or package (training, testing, offline review) |
| Import | JSON dump (pySim-shell style or the app's own saved scan), text dump, SAIP package (.der, .zip or folder) |
| Scan | MF, EF_DIR, DF_TELECOM and sub-DFs, ADF_USIM, ADF_ISIM, ADF_CSIM, and any other AID in EF_DIR (listed) |
| Scan | eUICC information: EID, EUICCInfo1, EUICCInfo2, profile list, configured addresses |
| Scan | Two depths: the known-file catalog, or full discovery that probes every file ID in each DF |
| Compare | TS.48 v7, with a chosen package variant or automatic best fit |
| Compare | Another SAIP package (best fit across every package in a zip), a dump or a saved scan |
| Compare | Difference marks on every file, application and secret (section 7.5) |
| Export | Markdown, JSON, Excel (.xlsx), CSV, Word (.docx), PowerPoint (.pptx) |

### 1.2 Reference data

The app ships `reference_data/ts48_v7_reference.json`, a **summary** written from the verified TS.48 v7 points in section 7.3. The summary does not list every TS.48 file, so a comparison against it can never return MATCH; at best it returns INCOMPLETE EVIDENCE.

For a complete TS.48 comparison, use the official TS.48 v7 SAIP packages in one of two ways:

- Choose **Another package** as the baseline and pick the official `TS48_v7.0_SAIP2.3` zip. The app decodes every package in the zip and reports the best fit.
- Or build per-variant baselines once with `build-reference` (section 10). They are saved in `reference_data/ts48_v7/` and then appear in the **TS.48 package variant** list.

Both ways need pySim for decoding (section 2.2). The app does not ship the official packages, and it never copies secret values from them: secret file content is kept only as a digest, and secret profile elements are not extracted at all.

---

## 2. Installation

### 2.0 Portable Windows package (recommended for testing a real card)

The portable package `TS48-eSIM-Inspector-2.0.0-win64.zip` needs no Python and no installation:

1. Unzip it to any folder, for example `C:\TS48-Inspector`.
2. Plug in the USB reader (for example Identiv uTrust 4701 F) and insert the card.
3. Double-click **Check Setup.bat**. The reader must appear under "PC/SC readers". If it does not, check the reader driver and that the Windows **Smart Card** service is running.
4. Double-click **Start Browser GUI.bat** (keep its black window open) or **Start Desktop GUI.bat**, then follow section 3.

| Launcher | Purpose |
|---|---|
| Start Browser GUI.bat | Browser GUI at `http://127.0.0.1:48148/` |
| Start Desktop GUI.bat | Desktop GUI |
| Check Setup.bat | Lists interfaces, readers, modem ports and optional components |
| Command Prompt Here.bat | Command prompt with the bundled Python on PATH, for `python -m src.cli ...` |
| Install pySim Support.bat | Optional: installs your pySim checkout's requirements into the bundled Python (default `D:\pysim-master\pysim-master`, or pass the folder). Needs internet. |

If Windows SmartScreen warns about a `.bat` file, choose **More info** > **Run anyway**. The package is built with `python packaging/build_windows.py`.

Sections 2.1 to 2.3 describe running from source instead.

### 2.1 Requirements

- Windows 10 or 11 (Linux and macOS also work)
- Python 3.9 or later, with "Add python.exe to PATH" ticked during installation
- For a USB reader: the reader driver, and on Windows the **Smart Card** service running
- For a modem: the modem's AT port (a COM port on Windows)
- For SPI/I2C: an FTDI FT232H/FT2232H bridge (with `pip install pyftdi`), or a Linux host with `/dev/spidev*` or `/dev/i2c-*`

### 2.2 Install

```cmd
cd <app folder>
pip install -r requirements.txt
```

This installs `pyscard` (PC/SC), `pyserial` (AT modem), `openpyxl`, `python-docx` and `python-pptx` (exports), and `click` (command line).

Optional:

- `pip install pyftdi` for FTDI SPI/I2C bridges.
- **pySim** for decoding SAIP packages. pySim is not on PyPI. If you have a pySim checkout, for example `D:\pysim-master\pysim-master`, install its requirements once (`pip install -r D:\pysim-master\pysim-master\requirements.txt`). The app looks for pySim on the Python path, in the folder given with `--pysim-path` or `PYSIM_PATH`, and in `D:\pysim-master\pysim-master`. Without pySim, a SAIP package import lists only its Profile Elements.

### 2.3 Start

| What | How |
|---|---|
| Desktop GUI | Double-click `start.bat`, or run `python -m src.gui` |
| Browser GUI | Double-click `start_web.bat`, or run `python -m src.cli serve`. The browser opens `http://127.0.0.1:48148/`. |
| Command line | `python -m src.cli --help` |

The desktop GUI can also start the browser GUI with **Open the browser GUI**.

---

## 3. Quick start: read a card and compare

1. Insert the eSIM or UICC in the reader. The profile to inspect must be the **enabled** one.
2. Start the app (desktop or browser GUI).
3. **1 Source**: keep **Read a card**. Pick the interface, for example **USB smart card reader (PC/SC)**, and the reader (↻ refreshes the list).
4. Choose the **Scan depth**. **Known files** is quick. **Full discovery** also finds files outside the catalog and is needed for a complete comparison.
5. Optional: type the PIN (section 4.6).
6. **2 Compare with**: keep **TS.48 v7 Generic Test Profile** and the variant **Auto**, or choose **Another package, dump or saved scan**.
7. Click **Read card and compare**. The progress line and the **Log** tab show each step.
8. Read the verdict at the top, then the **Comparison** tab. Filter by mark, or tick **Differences only**. Select a row to see the expected and actual bytes, with the differing bytes highlighted.
9. **3 Export**: choose Markdown, JSON, Excel, CSV, Word or PowerPoint.

To inspect a file instead of a card, choose **Open a file** in step 3 and pick the dump or package.

---

## 4. Reading interfaces

Every interface carries the same read-only APDU sequence (section 4.5). Only the transport differs.

### 4.1 USB smart card reader (PC/SC)

Any CCID reader works through the operating system's PC/SC service. The Identiv uTrust 4701 F is a typical choice. Pick the reader by name; leaving it empty uses the first reader with a card.

### 4.2 Cellular modem (AT commands)

For an eSIM soldered into a cellular module where only the AT port is reachable.

| Setting | Meaning |
|---|---|
| AT port | Serial port, for example `COM5` or `/dev/ttyUSB2` |
| Baud rate | Default 115200 |
| Command set | `csim` or `crsm` |

- **csim** (preferred): each APDU goes through `AT+CSIM`. ISIM, CSIM and the ISD-R are reached on logical channels opened with `AT+CCHO`, used with `AT+CGLA` and closed with `AT+CCHC`. This mode reads everything a USB reader reads.
- **crsm**: for modems that block `AT+CSIM`. The app translates SELECT, READ BINARY and READ RECORD into `AT+CRSM` (GET RESPONSE 192, READ BINARY 176, READ RECORD 178) with a path. `AT+CRSM` reaches only the MF and the USIM (`3F00/7FFF`), so ISIM, CSIM and the eUICC information are reported as not selectable. A comparison from a CRSM read is therefore incomplete for those parts.

Modem support for these commands varies by vendor. Refused commands appear in the log and in the report warnings.

### 4.3 SPI and I2C

For embedded eUICCs (MFF2 and similar) on a host bus. A PC needs a USB bridge.

| Setting | Meaning |
|---|---|
| Bridge | `ftdi` (FT232H/FT2232H through pyftdi) or `linux` (`/dev/spidevB.C`, `/dev/i2c-N`) |
| FTDI URL | For example `ftdi://ftdi:232h/1` |
| Linux bus number, Chip select | SPI `/dev/spidev<bus>.<cs>`; I2C `/dev/i2c-<bus>` |
| 7-bit address | I2C only, for example `0x48` |
| Clock (Hz), SPI mode | Bus speed and SPI mode 0–3 |
| Framing preset | `gp` (NAD 0x21, 2-byte LEN, CRC-16) or `iso` (NAD 0x00, 1-byte LEN, LRC) |
| NAD, LEN field bytes, Checksum | Override the preset |
| Bridge plug-in | Use your own bridge driver instead (section 4.4) |

APDUs travel in ISO/IEC 7816-3 T=1 style blocks (NAD, PCB, LEN, INF, EDC) with chaining, R-block acknowledgement, retransmission on a checksum error and WTX handling. eUICC vendors differ on NAD, LEN width and checksum, so confirm the framing against the eUICC or bridge datasheet. A wrong setting shows up as timeouts or repeated checksum errors in the log, not as wrong data.

### 4.4 I3C and other bridges (plug-in)

There is no vendor-neutral I3C host API, so I3C (and any bridge the app does not know) is used through a small Python plug-in. Enter it as `module:Class` or `path\to\file.py:Class`. The class is created with the interface settings as a dictionary and needs these methods:

```python
class MyBridge:
    def __init__(self, options): ...      # open the bridge
    def write(self, data: bytes): ...     # send one T=1 block
    def read(self, count: int) -> bytes: ...
    def close(self): ...
```

The app adds the T=1 framing on top, so the plug-in only moves bytes.

### 4.5 What happens during a read

1. **SELECT MF (3F00)**, then every MF-level file and DF.
2. Parse EF_DIR and list every application AID.
3. **USIM, ISIM, CSIM**: SELECT the AID from EF_DIR (or the TS.48 AID) on the basic channel. If the card refuses, open a logical channel with MANAGE CHANNEL and select there. The outcome is recorded either way, which is how ISIM logical-channel failures show up in the report. Then read every file in the application and its sub-DFs.
4. **eUICC**: open a logical channel to the ISD-R and send the read-only ES10 requests (GetEuiccInfo1, GetEuiccInfo2, GetEuiccData for the EID, ProfileInfoList, EuiccConfiguredAddresses).
5. Close every logical channel.

For each file, the app takes the structure, size, record size and record count from the File Control Parameters (FCP) of SELECT, then reads transparent files with READ BINARY and linear/cyclic files with READ RECORD. BER-TLV files are listed with their FCP.

**Scan depth.** **Known files** reads the TS.48 reference files plus the 3GPP/ETSI file catalog. **Full discovery** additionally probes the file ID space in each DF (2Fxx and 7Fxx under the MF, 6Fxx and 5Fxx/7Fxx DFs under each ADF and DF, 4Fxx under 5Fxx DFs), so files outside the catalog are found. Full discovery sends a few thousand SELECT commands; on a USB reader this takes a minute or two. **Cancel** stops a running scan.

A file that answers SELECT with 6A82 is **missing**. A file that exists but refuses READ is **access_denied**. Neither is ever filled in.

### 4.6 PIN handling

Most files are readable without a PIN, but some profiles protect files with PIN1. If you type a PIN:

- It is sent once per application channel, in a VERIFY command, to unlock read access.
- It is cleared from the form when the read starts.
- It is never stored in the profile data, the log, the command log or an export. The command log shows `(data hidden)` for VERIFY.

Without a PIN, protected files are reported as **access_denied** (mark `🔒`).

> **Caution.** Each wrong PIN uses up one attempt. Too many wrong attempts block the PIN. Only type a PIN you are sure of.

### 4.7 Opening a dump or package

Choose **Open a file** (or `--input` on the command line):

| Source | Notes |
|---|---|
| JSON dump | pySim-shell style dumps and the app's own saved scan (the JSON export). See Appendix B. |
| Text dump | One file per line: `ADF.USIM/6F3E: FFFF` or `3F00/7FFF/6F3E FFFF`. Repeat the path once per record for linear files. Lines starting with `#` are comments. |
| SAIP package | `.der`/`.upp`, a `.zip` of packages, or a folder. With pySim the app decodes the whole file system (MF, TELECOM, USIM, ISIM, CSIM and their sub-DFs), the applications and AIDs, and detects the variant (BER-TLV or not, RAM/RFM or not). Secret Profile Elements (keys, PIN, PUK, ADM, security domain keys) are kept only as an in-memory digest for match/mismatch. |

### 4.8 Simulated card

**Simulated card** answers the read commands from a dump or package as a real card would. Use it to try the app without hardware, to rehearse a scan, or to check a package through the full card-reading path.

---

## 5. What the app scans

| Area | Contents |
|---|---|
| MF | EF_DIR, EF_ICCID, EF_PL, EF_ARR, EF_UMPC and every other MF-level EF |
| DF_TELECOM (7F10) | EF_ADN, EF_MSISDN, EF_SMS, … and DF_PHONEBOOK (5F3A), DF_GRAPHICS, DF_MULTIMEDIA, DF_MCS, DF_5GS where present |
| ADF_USIM | Every USIM EF (EF_IMSI, EF_UST, EF_GID1, EF_GID2, EF_PNN, EF_OPL, EF_SPN, PLMN lists, EF_ECC, …) and its sub-DFs (DF_PHONEBOOK, DF_GSM-ACCESS 5F3B, DF_5GS 5FC0, DF_SAIP 5FD0, DF_SNPN, 7F66 and its 5F40, …) |
| ADF_ISIM | EF_IMPI, EF_DOMAIN, EF_IMPU, EF_IST, EF_AD, EF_PCSCF, … |
| ADF_CSIM | Every CSIM EF |
| Other AIDs in EF_DIR | Listed with their label; not walked |
| eUICC | EID, EUICCInfo1 (SVN, CI keys), EUICCInfo2 (versions, capabilities, free memory, category), installed profiles (ICCID, state, class, name), default SM-DP+ and root SM-DS addresses |

Secret files (EF_Keys 6F08, EF_KeysPS 6F09, EF_EPSNSC 6FE4, EF_Kc, EF_KcGPRS, 5G security context files) are read so they can be compared, but their content is never shown or exported (section 9).

---

## 6. The GUI

The desktop GUI and the browser GUI have the same layout and features.

### 6.1 Layout

**Sidebar**

| Section | Controls |
|---|---|
| 1 Source | Read a card / Open a file; interface and its settings; scan depth; eUICC information on/off; PIN; or the dump/package file |
| 2 Compare with | TS.48 v7 (variant: Auto, bundled summary, or an installed variant), another package/dump/saved scan (with an optional package name inside a zip), or no comparison (inventory only) |
| Buttons | **Read card and compare** (or **Open file and compare**), **Cancel**, **Compare again** (re-run the comparison with another baseline without reading the card again) |
| 3 Export | Markdown, JSON, Excel, CSV, Word, PowerPoint |

**Main area**: the verdict banner with the reasons, the mark counts (click one in the browser GUI to filter), and these tabs:

| Tab | Contents |
|---|---|
| Comparison | One row per file: mark, path (critical TS.48 files are tagged), name, expected, actual, details. Filter by text or mark, or show differences only. Select a row for the expected and actual hex with differing bytes highlighted and records numbered. With several baselines (Auto, or a zip), a fit table ranks them. |
| Files | Every file read: path, name, structure, size, status, status word, content preview. Select a row for the full record: FCP, access type, channel, and the full content, record by record. **Also list files that were not on the card** adds the missing ones. |
| Applications | USIM/ISIM/CSIM with mark, expected and actual AID, listed in EF_DIR, channel and status; the secret Profile Elements (match / mismatch / not provided); and the application checks (for example ISIM missing from EF_DIR, or the logical channel failing). |
| eUICC | EID, EUICCInfo1/2, addresses and each installed profile |
| Log | Every step of the read |

### 6.2 Read status values

| Status | Meaning |
|---|---|
| `ok` | File selected and content read |
| `missing` | SELECT returned 6A82: the file is not on the card |
| `access_denied` | The file exists, but READ was refused. The content is not available, and the file is **not** missing. |
| `error` | Another failure. The status word is shown. |

### 6.3 Browser GUI

The browser GUI is served by the app on `127.0.0.1:48148` and is reachable only from this computer. It refuses requests that do not name this computer, and every action needs a header that pages from other web sites cannot send. Uploaded files and exports are kept in a temporary folder that is removed when the server stops. Use `--port` to change the port and `--no-browser` to not open a browser.

---

## 7. How the comparison works

### 7.1 Per-file checks

Every file in the baseline and in the profile is matched by its path (for example `ADF.USIM/6FC5`). 7FD0 and 7FFF are the same USIM ADF. For each file:

| Check | Difference when |
|---|---|
| Presence | In the baseline but not in the profile (`−`), or the reverse (`+`) |
| Structure | Transparent, linear fixed, cyclic or BER-TLV differs |
| Size | Transparent size, record size or record count differs |
| Content | Any byte differs. The report gives the offsets and, for record files, the record numbers. |
| Application | AID differs, application missing, or not listed in EF_DIR |

On top of the file comparison, the TS.48 rules in section 7.2 are checked against the profile (critical files and applications).

### 7.2 Rules the comparison follows

- **All-FF content means present but unassigned.** A file that exists with all-FF content matches an all-FF baseline. A file that does not exist is **missing**, even if the baseline content is all FF.
- **UST is not proof.** A service marked available in EF_UST does not show that the file exists. Only a successful SELECT and READ does.
- **EF_OPL (6FC6) is not EF_OPLMNwAcT (6F61).**
- **ISIM is an application, not a field.** It needs its AID in EF_DIR and an ADF that can be selected.
- **access_denied is not missing.** A protected file is present; its content is not compared.
- **Copied PLMN or PIN values do not make a profile TS.48.** A template that reuses TS.48 values is compared file by file like any other profile. A SIMlessly Regular or Conformance_Test template is not assumed to be complete.
- **BER-TLV file content is not compared**; their presence and structure are.

### 7.3 Verified TS.48 v7 points in the bundled summary

| File | ID | Expected |
|---|---|---|
| EF_GID1 | ADF_USIM / 6F3E | Transparent, 2 bytes, `FF FF` |
| EF_GID2 | ADF_USIM / 6F3F | Transparent, 2 bytes, `FF FF` |
| EF_PNN | ADF_USIM / 6FC5 | Linear fixed, 5 records × 20 bytes, all `FF`, read with READ RECORD |
| EF_OPL | ADF_USIM / 6FC6 | Linear fixed, 10 records × 8 bytes, all `FF`, read with READ RECORD |
| ISIM | AID `A0000000871004FF49FF0589` in EF_DIR, ADF 7FB0 | Present as a separate application |
| USIM | AID `A0000000871002FF49FF0589`, ADF 7FD0 (7FFF accepted) | Present. Other USIM AIDs with the 3GPP prefix `A0000000871002` are accepted with a note. |
| EF_DIR | MF / 2F00 | Lists the USIM and ISIM AIDs |

### 7.4 Choosing the baseline

| Baseline | Use |
|---|---|
| TS.48 v7, variant **Auto** | Compares with every installed variant and reports the best fit, with a fit table. Without installed variants, the bundled summary is used. |
| TS.48 v7, a named variant | BER-TLV or not, with or without RAM/RFM, as built with `build-reference` |
| TS.48 v7, **bundled summary** | The verified points only. Never gives MATCH. |
| Another package, dump or saved scan | An operator SAIP package, a zip of packages (best fit, or name one in **Package inside a zip**), another card's saved scan, or a dump |
| No comparison | Inventory only |

### 7.5 Difference marks

| Mark | Meaning |
|---|---|
| `=` | Same as the baseline |
| `≠` | Present, but structure, size or content differs. Differing bytes are highlighted in the GUI, red in Excel, Word and PowerPoint, and bold in Markdown. |
| `−` | In the baseline, missing in the profile |
| `+` | In the profile, not in the baseline (only against a complete baseline) |
| `·` | In the profile, not covered by a partial baseline |
| `?` | In the baseline, not scanned (run Full discovery) |
| `🔒` | Present, but not readable (access_denied) |
| `■` | Secret: only match / mismatch / not provided is shown |

### 7.6 Verdicts

| Verdict | Meaning |
|---|---|
| **MATCH** | Every baseline file is present and identical, the baseline is complete, and nothing was left unread |
| **DIFFERS** | At least one `≠`, `−` or `+`, a secret mismatch, an application difference, or a failed TS.48 rule |
| **INCOMPLETE EVIDENCE** | No difference was found, but something prevents a MATCH: a partial baseline, files not scanned, unreadable files, files compared by structure only, or secrets not provided. The reasons are listed under the verdict. |

---

## 8. Exporting results

Exports contain the verdict and reasons, the counts per mark, the critical TS.48 files, every compared file with its mark, the applications, the secret elements (match / mismatch / not provided only), the eUICC information and the file inventory. Without a comparison, the export is an inventory.

| Format | Contents |
|---|---|
| Markdown (.md) | Sections for each part, tables with the marks, differing bytes in **bold** |
| JSON (.json) | Everything, machine-readable. It also contains the profile as a saved scan, so it can be opened again or used as a baseline. |
| Excel (.xlsx) | Sheets: Summary, Differences (differing bytes in red), All files, Critical files, Applications, Baseline fit, Secrets, Legend, eUICC, Inventory |
| CSV (.csv) | `name.csv` (comparison), `name_summary.csv`, `name_inventory.csv`; the browser GUI downloads them as one zip |
| Word (.docx) | A report with the verdict, summary, baseline fit, critical files, applications, the difference table (differing bytes in red), secrets, all files, legend, eUICC and inventory |
| PowerPoint (.pptx) | Slides: verdict, critical files, applications and ISIM status, top differences, eUICC |

Every export passes the redaction rules in section 9. As a last check, the app scans each written file for the content of the secret files it read; if any is found, the file is deleted and the export fails with an error.

---

## 9. Security and redaction

The app never shows, logs or exports these values:

- Ki / K, OPc / OP
- ADM keys, PIN, PUK
- Activation codes, QR codes, matching IDs, confirmation codes

For these, reports show only **match**, **mismatch** or **not provided**. Secret file content (EF_Keys 6F08, EF_KeysPS 6F09, EF_Kc, EF_KcGPRS, EF_EPSNSC 6FE4 and the 5G security context files) is replaced with `[REDACTED]` everywhere. Saved scans store only a SHA-256 digest of it. Secret Profile Elements in a SAIP package are compared through a keyed digest that exists only while the app runs.

The card session can only send: SELECT, READ BINARY, READ RECORD, GET RESPONSE, STATUS, MANAGE CHANNEL (open/close), VERIFY (only when you enter a PIN) and STORE DATA limited to the five read-only ES10 requests in section 4.5. Any other command, including UPDATE, profile enable/disable/delete, PIN change and unblock, is refused inside the app before it reaches the card or the transport.

Do not paste secret values from the official GSMA workbooks into reports, tickets or screenshots.

---

## 10. Command line

Run from the app folder as `python -m src.cli <command>`.

| Command | Purpose |
|---|---|
| `validate --reader -o report.xlsx` | Read the card in the first PC/SC reader and compare with TS.48 v7 (variant Auto) |
| `validate --reader --reader-name "uTrust" --depth full -o report.docx -o report.md` | Specific reader, full discovery, two report formats |
| `validate --interface at --opt port=COM5 --opt at_mode=csim -o report.xlsx` | Read through a modem |
| `validate --interface spi --opt driver=ftdi --opt url=ftdi://ftdi:232h/1 -o r.md` | Read an eUICC on SPI through an FTDI bridge |
| `validate --interface i3c --opt plugin=my_bridge.py:Bridge -o r.md` | Read through a bridge plug-in |
| `validate --input profile.der --baseline file --baseline-file TS48_v7.0_SAIP2.3.zip -o r.xlsx` | Compare a package with the official TS.48 packages (best fit) |
| `validate --input scan.json --variant NoBER-TLV-RAM -o r.json` | Compare a saved scan with one installed TS.48 variant |
| `compare BASELINE PROFILE -o diff.md` | Compare two files directly |
| `scan --reader --depth full -o inventory.json` | Read everything without comparing (inventory and saved scan) |
| `build-reference --package TS48_v7.0_SAIP2.3.zip --pysim-path D:\pysim-master\pysim-master` | Build the per-variant TS.48 baselines |
| `serve [--port 48148] [--no-browser]` | Start the browser GUI |
| `interfaces` | List the interfaces, their settings, the devices found and the optional components |
| `readers` | List PC/SC readers |
| `show-reference --critical-only` / `check-reference` | Show or check the bundled summary |

Other `validate` options: `--pin`, `--no-euicc`, `--member` (one package in a zip baseline), `--pysim-path`, `--no-summary`.

Exit codes for `validate` and `compare`: **0** match, **1** differs, **2** incomplete evidence, **3** error.

> A PIN typed on the command line can remain in shell history. Prefer the GUI for PIN-protected reads.

---

## 11. Troubleshooting

| Symptom | Cause and action |
|---|---|
| "No PC/SC reader found" | Connect the reader, install its driver, make sure the Windows **Smart Card** service is running, then ↻. |
| "pyscard / pyserial / pyftdi is not installed" | `pip install pyscard`, `pip install pyserial` or `pip install pyftdi`. |
| "SELECT MF failed" | No card, the card is reversed, or it is not a UICC. Reseat the card. |
| Many files `access_denied` | The files are PIN-protected. Read again with the PIN. |
| ISIM "could not be selected", logical channel failed | The ISIM logical-channel failure the app is meant to detect. Check that the ISIM AID is in EF_DIR and the ADF exists. Keep the exported report as evidence. |
| GID1/GID2/PNN/OPL shown as `−` | The profile does not contain these files. All-FF content would have matched, so missing is a real deviation. |
| Verdict INCOMPLETE EVIDENCE with many `?` | The scan used Known files. Run Full discovery. |
| Comparison against TS.48 never gives MATCH | Only the bundled summary is installed. Use the official package as the baseline or run `build-reference` (section 1.2). |
| AT modem: ISIM/CSIM/eUICC not selectable | The modem is in CRSM mode or refuses `AT+CCHO`. Use CSIM mode if the modem allows it. |
| SPI/I2C: timeouts or repeated checksum errors | The framing or bus settings do not match the eUICC. Check NAD, LEN bytes, checksum, address, clock and SPI mode against the datasheet. |
| SAIP package shows only Profile Elements | pySim was not found. Install it and set its folder (section 2.2). |
| Card returns SW 91xx | A proactive command is pending. The app does not send FETCH; the read is not affected. |
| Browser GUI port in use | `python -m src.cli serve --port <other port>` |

---

## Appendix A. Status words seen in the log

| SW | Meaning |
|---|---|
| 9000 | Success |
| 61xx | Response bytes available (the app sends GET RESPONSE) |
| 6Cxx | Wrong length (the app retries with the correct length) |
| 6982 | Security status not satisfied (access_denied) |
| 6985 | Conditions of use not satisfied; often returned when ISIM is selected on the basic channel |
| 6A82 | File or application not found (missing) |
| 6A83 | Record not found |
| 6A88 | Referenced data not found (an ES10 request the eUICC does not support) |
| 91xx | Success, proactive command pending |

## Appendix B. JSON dump format

The app reads its own saved scan (the JSON export) and simpler dumps like this:

```json
{
  "applications": {
    "USIM": {"aid": "A0000000871002FF49FF0589", "file_id": "7FD0"},
    "ISIM": {"aid": "A0000000871004FF49FF0589", "file_id": "7FB0"}
  },
  "files": [
    {"file_id": "6F3E", "parent": "7FD0", "structure": "transparent",
     "length": 2, "content": "FFFF"},
    {"file_id": "6FC5", "parent": "7FD0", "structure": "linear_fixed",
     "record_size": 20, "num_records": 5, "access_type": "RECORD",
     "content": "FFFF…"}
  ]
}
```

A file can also be given by `key` (for example `"key": "ADF.USIM/6FC5"`) and `records_hex` (a list, one entry per record). Add `"complete": true` at the top level when the dump lists every file, so it can serve as a complete baseline. Leave secret fields out of dumps; if they are present, the app redacts them.

## Appendix C. Glossary

| Term | Meaning |
|---|---|
| ADF | Application Dedicated File: the root of an application such as USIM, ISIM or CSIM |
| AID | Application Identifier, listed in EF_DIR |
| EF / DF | Elementary File (holds data) / Dedicated File (a folder) |
| ES10 | The interface between the device and the eUICC's ISD-R (SGP.22) |
| FCP | File Control Parameters, returned by SELECT |
| ISD-R | Issuer Security Domain Root on an eUICC, which manages profiles |
| SAIP | SIMalliance (TCA) Interoperable Profile, the profile package format |
| T=1 | Block transmission protocol (ISO/IEC 7816-3) used on SPI/I2C/I3C |
| TS.48 | GSMA Generic eUICC Test Profile specification |
| UST / IST | USIM / ISIM Service Table |
