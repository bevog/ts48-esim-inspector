# TS.48 eSIM Profile Inspector — User Manual

**Version 2.0** · For field application engineers (FAEs) and test engineers

---

## Table of Contents

1. [Quick Start Guide](#quick-start-guide)
2. [What This App Does](#1-what-the-app-is-for)
3. [Installation](#2-installation)
4. [Reading Interfaces](#4-reading-interfaces)
5. [Understanding Comparisons](#7-how-the-comparison-works)
6. [Exporting Results](#8-exporting-results)
7. [Command Line Usage](#10-command-line)
8. [Troubleshooting](#11-troubleshooting)
9. [FAQ](#12-frequently-asked-questions)
10. [Appendices](#appendix-a-status-words-seen-in-the-log)

---

## Quick Start Guide

**Get started in 5 minutes:**

1. **Download & Extract** — Unzip the portable package (Windows) or install from source
2. **Connect Hardware** — Insert your eSIM/UICC into a USB smart card reader
3. **Launch** — Double-click `Start Desktop GUI.bat` or `Start Browser GUI.bat`
4. **Read & Compare** — Select your reader, choose "TS.48 v7" as baseline, click **Read card and compare**
5. **Review Results** — Check the verdict, examine differences, export to Excel/Word/Markdown

**First time?** See [Section 3: Quick start](#3-quick-start-read-a-card-and-compare) for detailed walkthrough.

---

## 1. What the app is for

The TS.48 eSIM Profile Inspector reads every file and its content from an eSIM/UICC profile, along with the eUICC information, and compares the result against a baseline. The primary baseline is the **GSMA TS.48 v7 Generic Test Profile** (Annex A), but you can also compare against other SAIP packages, dumps, or saved scans.

### Key Capabilities

The app answers critical questions like:

- ✓ **Conformance Testing**: Was this profile built according to TS.48 v7 specifications?
- ✓ **File Verification**: Are EF_GID1, EF_GID2, EF_PNN, and EF_OPL present with correct structure?
- ✓ **Application Validation**: Is ISIM present in EF_DIR and can it be selected?
- ✓ **Difference Analysis**: Which files are missing, extra, or have different content?
- ✓ **eUICC Information**: What does the eUICC report (EID, EUICCInfo1/2, profiles, state)?
- ✓ **Byte-Level Comparison**: Which specific bytes differ between baseline and actual profile?

### Safety First

> **The app is completely read-only**. It never writes to, personalizes, enables, disables, or deletes anything on a card or profile. Your data is safe.

### 1.1 Feature Overview

All features documented in this manual are fully implemented and available.

#### User Interfaces

- **Desktop GUI** — Native tkinter application for Windows/Linux/macOS
- **Browser GUI** — Web interface served locally at `http://127.0.0.1:48148/`
- **Command Line** — Full CLI with scriptable commands for automation

#### Supported Reading Interfaces

| Interface | Description | Use Case |
|---|---|---|
| **PC/SC** | USB smart card readers (e.g., Identiv uTrust 4701 F) | Standard testing with physical cards |
| **AT Modem** | `AT+CSIM` (preferred) or `AT+CRSM` via serial | eSIM soldered in cellular modules |
| **SPI/I2C** | FTDI bridges (FT232H/FT2232H) or Linux `/dev/spidev`, `/dev/i2c` | Embedded eUICCs (MFF2) on host bus |
| **I3C/Custom** | Plugin-based architecture for custom bridges | Proprietary interfaces |
| **Simulated** | Virtual card from dump/package | Training, testing, offline analysis |

#### Data Import Formats

- **SAIP Packages** — `.der`, `.upp`, `.zip` archives, or folder structures
- **JSON Dumps** — pySim-shell style or app's saved scans
- **Text Dumps** — Simple format: `ADF.USIM/6F3E: FFFF`

#### Scan Coverage

**File System Scan:**
- Master File (MF) and all MF-level EFs
- DF_TELECOM (7F10) and sub-DFs
- ADF_USIM, ADF_ISIM, ADF_CSIM
- All AIDs listed in EF_DIR
- Two scan depths: **Known files** (fast) or **Full discovery** (comprehensive)

**eUICC Information:**
- EID, EUICCInfo1, EUICCInfo2
- Installed profiles (ICCID, state, class, name)
- Configured SM-DP+ and SM-DS addresses

#### Comparison Features

- ✓ Compare against **TS.48 v7** with automatic variant detection
- ✓ Compare against **custom baselines** (SAIP packages, dumps, saved scans)
- ✓ Detailed **difference marks** for every file (see [Section 7.5](#75-difference-marks))
- ✓ **Byte-level highlighting** of differences

#### Export Formats

Export your analysis results in multiple formats:

| Format | Best For |
|---|---|
| **Markdown** (`.md`) | Documentation, version control |
| **JSON** (`.json`) | Machine processing, re-import as baseline |
| **Excel** (`.xlsx`) | Detailed analysis with multiple sheets |
| **CSV** (`.csv`) | Data processing, spreadsheet import |
| **Word** (`.docx`) | Formal reports, presentations to stakeholders |
| **PowerPoint** (`.pptx`) | Executive summaries, quick overviews |

### 1.2 Reference Data & Baselines

#### Bundled Summary

The app includes `reference_data/ts48_v7_reference.json` — a **verified summary** of critical TS.48 v7 checkpoints (see [Section 7.3](#73-verified-ts48-v7-points-in-the-bundled-summary)).

> **Note:** The bundled summary is **partial** and covers only critical files. Comparisons against it yield **INCOMPLETE EVIDENCE** at best, never MATCH.

#### Complete TS.48 Comparison

For full conformance testing with MATCH verdicts, use the official **TS.48 v7 SAIP packages** in one of two ways:

**Option 1: Direct Comparison (Recommended for first-time users)**
- Choose **"Another package"** as baseline in the GUI
- Select the official `TS48_v7.0_SAIP2.3.zip` file
- The app decodes all variants and reports the best fit

**Option 2: Pre-built Reference Baselines (Faster for repeated testing)**
- Run `build-reference` command once (see [Section 10](#10-command-line))
- Baselines are saved to `reference_data/ts48_v7/`
- Variants then appear in the **"TS.48 package variant"** dropdown

**Requirements:**
- Both methods require **pySim** (see [Section 2.2](#22-install))
- Official packages must be obtained from GSMA (not included with app)

**Security Note:** The app never exports or logs secret values from reference packages. Secret file content is stored only as SHA-256 digests, and secret profile elements are kept in memory only during comparison.

---

## 2. Installation

### 2.0 Option A: Portable Windows Package (Recommended)

**Best for:** Quick testing, no Python installation required

The portable package `TS48-eSIM-Inspector-2.0.0-win64.zip` is a complete, self-contained distribution:

#### Installation Steps

1. **Download & Extract**
   - Unzip to any folder (e.g., `C:\TS48-Inspector`)
   - No installation or admin rights required

2. **Connect Hardware**
   - Plug in your USB smart card reader (e.g., Identiv uTrust 4701 F)
   - Insert the eSIM/UICC card

3. **Verify Setup**
   - Double-click **`Check Setup.bat`**
   - Confirm your reader appears under "PC/SC readers"
   - If not visible: check reader driver and Windows **Smart Card** service

4. **Launch Application**
   - Choose **`Start Desktop GUI.bat`** for native interface
   - OR **`Start Browser GUI.bat`** for web interface (keep window open)
   - Follow [Section 3](#3-quick-start-read-a-card-and-compare) for usage

#### Available Launchers

| Launcher Script | Purpose |
|---|---|
| **Start Desktop GUI.bat** | Launch native tkinter GUI |
| **Start Browser GUI.bat** | Launch web GUI at `http://127.0.0.1:48148/` |
| **Check Setup.bat** | Verify interfaces, readers, modem ports, components |
| **Command Prompt Here.bat** | Open terminal with bundled Python for CLI commands |
| **Install pySim Support.bat** | Add pySim support to bundled Python (requires internet) |

> **Windows SmartScreen Warning?** This is normal for downloaded `.bat` files. Click **More info** → **Run anyway**.

#### Building Your Own Portable Package

Advanced users can build from source:

```cmd
python packaging/build_windows.py
```

---

### 2.1 Option B: Run from Source

**Best for:** Developers, Linux/macOS users, customization

#### System Requirements

| Requirement | Details |
|---|---|
| **Operating System** | Windows 10/11, Linux (any recent distro), macOS 10.14+ |
| **Python Version** | 3.9 or later (ensure "Add to PATH" is enabled during install) |
| **USB Reader** | Reader driver + Windows **Smart Card** service (Windows only) |
| **AT Modem** | Serial/COM port access |
| **SPI/I2C** | FTDI FT232H/FT2232H bridge OR Linux `/dev/spidev*` / `/dev/i2c-*` |

#### Installation Steps

**Step 1: Clone or Download Repository**

```bash
git clone https://github.com/bevog/ts48-esim-inspector.git
cd ts48-esim-inspector
```

**Step 2: Install Core Dependencies**

```bash
pip install -r requirements.txt
```

This installs:
- **pyscard** — PC/SC smart card reader support
- **pyserial** — AT modem communication
- **openpyxl** — Excel export
- **python-docx** — Word export
- **python-pptx** — PowerPoint export
- **click** — Command-line interface

**Step 3: Optional Components**

Install these if needed for your use case:

```bash
# For FTDI SPI/I2C bridges
pip install pyftdi

# For SAIP package decoding (see pySim setup below)
```

#### pySim Setup (For SAIP Package Decoding)

**pySim** is required for complete SAIP package analysis but is **not available on PyPI**.

1. **Download pySim:**
   ```bash
   # Clone to a known location
   git clone https://github.com/osmocom/pysim.git /path/to/pysim
   ```

2. **Install pySim Requirements:**
   ```bash
   pip install -r /path/to/pysim/requirements.txt
   ```

3. **Configure Path (choose one):**
   - Set environment variable: `export PYSIM_PATH=/path/to/pysim`
   - Use `--pysim-path` flag when running commands
   - Place in default location: `D:\pysim-master\pysim-master` (Windows)

> **Without pySim:** SAIP packages will only show Profile Elements (no file system decoding)

---

### 2.2 Launching the Application

#### Desktop GUI (Recommended for Beginners)

```bash
# Windows
start.bat

# Linux/macOS or manual launch
python -m src.gui
```

#### Browser GUI

```bash
# Windows
start_web.bat

# Linux/macOS or manual launch
python -m src.cli serve
```

Browser automatically opens to `http://127.0.0.1:48148/`

**Options:**
- Change port: `python -m src.cli serve --port 8080`
- Suppress auto-open: `python -m src.cli serve --no-browser`

#### Command Line Interface

```bash
python -m src.cli --help
```

See [Section 10](#10-command-line) for complete CLI reference.

> **Tip:** The desktop GUI includes a button to launch the browser GUI: **Open the browser GUI**

---

## 3. Quick start: read a card and compare

This walkthrough demonstrates the most common use case: reading a physical card and comparing it against the TS.48 v7 baseline.

### Prerequisites

- ✓ Card reader connected with eSIM/UICC inserted
- ✓ **The profile you want to inspect must be ENABLED** (not disabled)
- ✓ Application launched (desktop or browser GUI)

### Step-by-Step Guide

#### Step 1: Configure Source

In the **"1 Source"** section:

1. **Mode:** Keep **"Read a card"** selected
2. **Interface:** Choose **"USB smart card reader (PC/SC)"** (most common)
3. **Reader:** Select your reader from dropdown
   - Click ↻ to refresh if your reader doesn't appear
   - Leave empty to use the first available reader

#### Step 2: Choose Scan Depth

| Scan Depth | Speed | Coverage | When to Use |
|---|---|---|---|
| **Known files** | Fast (~30 sec) | Catalog files only | Quick validation, known profiles |
| **Full discovery** | Slower (~2 min) | All file IDs probed | Complete comparison, unknown profiles, custom files |

> **Recommendation:** Start with **Known files**. Use **Full discovery** if the report shows many `?` marks or you need comprehensive validation.

#### Step 3: Optional - Enter PIN

If your profile has PIN-protected files:

- Enter the **PIN** in the PIN field
- PIN is sent only during the read, never stored or logged
- Without PIN, protected files show as `🔒 access_denied`

> **⚠️ WARNING:** Each incorrect PIN counts as a failed attempt. Too many failures will block the PIN. Only enter PINs you're certain about.

#### Step 4: Configure Baseline

In the **"2 Compare with"** section:

**For TS.48 Conformance Testing (Typical):**
- Keep **"TS.48 v7 Generic Test Profile"** selected
- Variant: Choose **"Auto"** (finds best matching variant automatically)

**For Custom Comparisons:**
- Select **"Another package, dump or saved scan"**
- Browse to your reference SAIP package, dump file, or saved scan

#### Step 5: Execute Read

Click **"Read card and compare"**

**Progress Indicators:**
- Watch the progress line for current operation
- Switch to **"Log"** tab for detailed command-by-command output
- Click **"Cancel"** if you need to stop (safe, no harm to card)

#### Step 6: Review Results

**A. Check the Verdict** (top of screen)

| Verdict | Meaning |
|---|---|
| **MATCH** | Perfect match — profile fully conforms to baseline |
| **DIFFERS** | Differences found — review Comparison tab |
| **INCOMPLETE EVIDENCE** | Cannot confirm match — see reasons below verdict |

**B. Examine Differences** (Comparison tab)

- Each file shows a **mark** (see [Section 7.5](#75-difference-marks) for meanings)
- Click **"Differences only"** to filter
- Select a row to see **byte-level differences** highlighted in red
- Critical TS.48 files are **tagged** for quick identification

**C. Check Applications** (Applications tab)

- Verify USIM, ISIM, CSIM presence and status
- Check if AIDs match baseline
- Review secret element match/mismatch

**D. Review eUICC Info** (eUICC tab)

- EID and eUICC capabilities
- Installed profiles and their states
- Configured addresses

#### Step 7: Export Results

In the **"3 Export"** section, choose your format:

| Format | Best For |
|---|---|
| **Excel** | Detailed analysis, multiple worksheets, filtering |
| **Word** | Formal reports, documentation |
| **Markdown** | Version control, plain text, GitHub/GitLab |
| **JSON** | Machine processing, re-import as baseline |
| **PowerPoint** | Executive summaries, stakeholder presentations |
| **CSV** | Data processing, custom scripts |

---

### Alternative: Inspect a File

To analyze a **dump or SAIP package** instead of a physical card:

1. In **"1 Source"**, select **"Open a file"**
2. Click **"Browse"** and select:
   - JSON dump (pySim format or previous export)
   - SAIP package (`.der`, `.upp`, `.zip`)
   - Text dump
3. Configure baseline and proceed from **Step 4**

---

## 4. Reading interfaces

The app supports multiple hardware interfaces for reading eSIM/UICC profiles. All interfaces execute the same read-only APDU sequence (see [Section 4.5](#45-what-happens-during-a-read)) — only the **transport layer** differs.

### 4.1 USB Smart Card Reader (PC/SC)

**Most common interface** — Works with any CCID-compliant USB smart card reader.

#### Recommended Hardware

- **Identiv uTrust 4701 F** (widely used, well-supported)
- Any PC/SC-compliant reader
- Contactless readers (if card supports)

#### Configuration

| Setting | Value | Notes |
|---|---|---|
| **Interface** | USB smart card reader (PC/SC) | Select from dropdown |
| **Reader name** | Choose from list or leave empty | Empty = first available reader |

#### Setup Requirements

**Windows:**
1. Install reader driver (usually automatic)
2. Ensure **Smart Card** service is running:
   - Run `services.msc`
   - Find "Smart Card"
   - Status should be "Running"

**Linux:**
```bash
# Install PC/SC daemon
sudo apt-get install pcscd pcsc-tools

# Start service
sudo systemctl start pcscd

# Test readers
pcsc_scan
```

**macOS:**
- PC/SC support built-in
- Readers work automatically after driver install

> **Tip:** Click the ↻ refresh button if your reader doesn't appear after connecting.

### 4.2 Cellular Modem (AT Commands)

**Use case:** eSIM soldered into a cellular module where only the AT command port is accessible (not removable).

#### Configuration

| Setting | Value | Notes |
|---|---|---|
| **AT port** | `COM5` (Windows) or `/dev/ttyUSB2` (Linux) | Serial port name |
| **Baud rate** | `115200` (default) | Adjust if modem requires different rate |
| **Command set** | `csim` (preferred) or `crsm` | See comparison below |

#### Command Set Comparison

**CSIM Mode (Recommended)**

- ✅ **Full access** — Reads everything a USB reader can
- ✅ Supports MF, USIM, ISIM, CSIM, eUICC
- ✅ Uses logical channels for multi-application access
- **Commands:** `AT+CSIM`, `AT+CCHO`, `AT+CGLA`, `AT+CCHC`
- **Use when:** Modem supports `AT+CSIM` command

**CRSM Mode (Fallback)**

- ⚠️ **Limited access** — Only MF and USIM (`3F00/7FFF`)
- ❌ Cannot read ISIM, CSIM, or eUICC information
- ⚠️ Results in **INCOMPLETE EVIDENCE** verdict
- **Commands:** `AT+CRSM` (GET RESPONSE 192, READ BINARY 176, READ RECORD 178)
- **Use when:** Modem blocks `AT+CSIM`

#### Modem Compatibility

- Support varies by vendor (Quectel, Sierra Wireless, Telit, etc.)
- Refused commands appear in **Log** tab and report warnings
- Test with `Check Setup.bat` (Windows portable) or `python -m src.cli interfaces`

#### Troubleshooting

| Issue | Solution |
|---|---|
| **Port not found** | Check Device Manager (Windows) or `ls /dev/tty*` (Linux) |
| **Connection timeout** | Verify baud rate, try different rates (9600, 115200, 921600) |
| **Commands refused** | Switch from CSIM to CRSM mode |
| **ISIM not selectable** | Expected with CRSM mode (limitation) |

### 4.3 SPI and I2C

**Use case:** Embedded eUICCs (MFF2, WLCSP) soldered to a host bus. Requires USB bridge for PC access.

#### Supported Bridges

**FTDI (FT232H / FT2232H)** — USB bridge, Windows/Linux/macOS
- Requires: `pip install pyftdi`
- Example: `ftdi://ftdi:232h/1`

**Linux Native** — Direct access to kernel devices
- SPI: `/dev/spidev<bus>.<chipselect>`
- I2C: `/dev/i2c-<bus>`
- No additional drivers needed

#### Configuration Settings

| Setting | Description | Example Values |
|---|---|---|
| **Bridge** | Bridge type | `ftdi` or `linux` |
| **FTDI URL** | Device identifier | `ftdi://ftdi:232h/1` |
| **Linux bus** | Kernel device bus number | `0`, `1`, `2` |
| **Chip select** | SPI only | `0`, `1` |
| **I2C address** | I2C only (7-bit) | `0x48`, `0x50` |
| **Clock (Hz)** | Bus speed | `100000` (100 kHz), `400000` (400 kHz) |
| **SPI mode** | Clock polarity/phase | `0`, `1`, `2`, `3` |

#### T=1 Framing Configuration

APDUs are transported using **ISO/IEC 7816-3 T=1** protocol blocks:

```
[NAD] [PCB] [LEN] [INF...] [EDC]
```

**Presets:**

| Preset | NAD | LEN bytes | Checksum | Use Case |
|---|---|---|---|---|
| **GP** | `0x21` | 2 bytes | CRC-16 | GlobalPlatform compliant eUICCs |
| **ISO** | `0x00` | 1 byte | LRC | ISO/IEC 7816-3 standard |

**Custom Framing:**

If presets don't work, override individual fields:
- **NAD** — Node address (usually `0x00` or `0x21`)
- **LEN field bytes** — 1 or 2 byte length encoding
- **Checksum** — `LRC` (XOR-based) or `CRC-16`

> **Important:** T=1 parameters vary by eUICC vendor. Check your eUICC or bridge datasheet for correct values. Wrong settings cause **timeouts or checksum errors**, not incorrect data.

#### Protocol Features

The app handles T=1 protocol automatically:
- ✓ Block chaining for large APDUs
- ✓ R-block acknowledgement
- ✓ Automatic retransmission on errors
- ✓ WTX (Wait Time Extension) handling

#### Troubleshooting

| Symptom | Likely Cause | Solution |
|---|---|---|
| Timeouts | Wrong framing (NAD/LEN/checksum) | Check eUICC datasheet, try both presets |
| Checksum errors | Incorrect checksum type | Switch between LRC and CRC-16 |
| No response | Wrong I2C address or bus | Scan bus: `i2cdetect -y <bus>` (Linux) |
| Connection failed | FTDI not detected | Check cable, try different USB port |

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

### 4.6 PIN Handling

Most profile files are readable without authentication, but some profiles protect sensitive files with **PIN1**.

#### How PIN Works

**When you enter a PIN:**

1. ✓ Sent once per application channel via VERIFY command
2. ✓ Unlocks read access to protected files
3. ✓ **Automatically cleared** from form when read starts
4. ✓ **Never stored** in any output (logs, exports, saved scans)
5. ✓ Command logs show `(data hidden)` for VERIFY commands

**Without PIN:**

- Protected files show status: **`access_denied`**
- Comparison mark: `🔒`
- File structure visible, content not readable

#### Security & Privacy

**The PIN is:**
- ❌ Never logged to files
- ❌ Never exported to reports
- ❌ Never stored in memory after use
- ❌ Never transmitted outside the card session

**Command line users:** PINs typed in terminal may remain in shell history. Use GUI for PIN-protected reads when possible.

#### ⚠️ CRITICAL WARNING

> **Each incorrect PIN attempt is counted by the card.**
>
> - Too many wrong attempts (typically 3) will **BLOCK** the PIN
> - Blocked PINs require PUK to unblock
> - **Only enter PINs you are absolutely certain about**
> - When in doubt, perform read without PIN first

#### Best Practices

1. **Test without PIN first** — See which files are protected
2. **Verify PIN separately** — Use a different tool to confirm PIN works
3. **Document attempts** — Keep track of verification attempts
4. **Use GUI** — Avoid shell history recording PIN values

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

### 7.1 Per-file comparison logic

The app performs comprehensive file-level validation between baseline and actual profile.

#### File Matching

- Files are matched by **path** (e.g., `ADF.USIM/6FC5`)
- 7FD0 and 7FFF both refer to USIM ADF (treated as equivalent)
- Each file undergoes multiple validation checks

#### Validation Checks

| Check Type | What's Validated | Difference Marked When |
|---|---|---|
| **Presence** | File exists | File in baseline but missing in profile (`−`)<br>File in profile but not in baseline (`+`) |
| **Structure** | File type | Type differs: transparent ↔ linear fixed ↔ cyclic ↔ BER-TLV |
| **Size** | Dimensions | Transparent: byte size differs<br>Records: record size or count differs |
| **Content** | Actual bytes | Any byte differs (offsets shown)<br>Records: record numbers provided |
| **Application** | AID & presence | AID value differs<br>Application not found<br>Not listed in EF_DIR |

#### Additional TS.48 Validation

Beyond file-by-file comparison, **TS.48-specific rules** are enforced (see [Section 7.2](#72-rules-the-comparison-follows)):

- Critical file requirements
- Application mandates (ISIM presence)
- Service table vs actual file presence
- File naming disambiguation (EF_OPL ≠ EF_OPLMNwAcT)

### 7.2 Comparison Rules & Logic

The comparison engine follows strict rules to ensure accurate validation:

#### All-FF Content Interpretation

**Rule:** All-FF content means "present but unassigned"

✓ **Matches:** File exists with all-FF content vs. all-FF baseline
✗ **Missing:** File does not exist, even if baseline is all-FF

**Example:**
- Baseline: `EF_GID1 = FF FF` (exists)
- Profile: File exists with `FF FF` → **MATCH** (`=`)
- Profile: File doesn't exist → **MISSING** (`−`)

#### Service Table Limitations

**Rule:** EF_UST/EF_IST indicators are not proof of file existence

A service marked "available" in the service table **does not guarantee** the corresponding file exists. Only a successful SELECT and READ proves presence.

**Why:** Cards can have incomplete implementations where UST bits are set but files are absent.

#### File Identification Precision

**Rule:** File IDs must be exact — similar names are not equivalent

| File | ID | Different From |
|---|---|---|
| **EF_OPL** | 6FC6 | EF_OPLMNwAcT (6F61) |
| **EF_FPLMN** | 6F7B | EF_FPLMNwAcT (6F31) |

Do not confuse files based on name similarity. Each file ID is unique.

#### ISIM Requirements

**Rule:** ISIM is an application, not just a file

ISIM conformance requires:
1. ✓ AID listed in EF_DIR
2. ✓ ADF that can be selected
3. ✓ Accessible on logical channel (TS.48 requirement)

Presence of ISIM files in USIM is **not sufficient** — ISIM must be a separate application.

#### Access Denied ≠ Missing

**Rule:** Protected files are present, just unreadable

| Status | Meaning | Comparison |
|---|---|---|
| **access_denied** (`🔒`) | File exists, authentication required | Presence confirmed, content not compared |
| **missing** (`−`) | File does not exist | Marked as absent |

**Implication:** PIN-protected files contribute to INCOMPLETE EVIDENCE if PIN not provided, but don't cause DIFFERS verdict.

#### Template Reuse Is Not Conformance

**Rule:** Copied values don't equal TS.48 conformance

Profiles that reuse TS.48 reference values (PLMNs, PINs) are still compared **file by file**. The app does not assume:

- ❌ "SIMlessly Regular" template = complete TS.48
- ❌ "Conformance_Test" label = verified conformance
- ❌ Matching PLMN = full TS.48 compliance

**Every file is validated independently.**

#### BER-TLV Files

**Rule:** BER-TLV files compared by structure only, not content

BER-TLV file contents are complex and variable. Comparison checks:

✓ File presence
✓ File structure (is BER-TLV)
✓ File size

✗ Byte-by-byte content matching (not performed)

**Examples:** EF_ARR, many sub-DF files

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

Each file in the comparison receives a **mark** indicating its status:

| Mark | Status | Meaning | Visual Formatting |
|---|---|---|---|
| `=` | **MATCH** | Identical to baseline | No highlight |
| `≠` | **DIFFERS** | Structure, size, or content differs | GUI: highlighted<br>Excel/Word/PPT: red<br>Markdown: **bold** |
| `−` | **MISSING** | In baseline, absent in profile | Standard text |
| `+` | **EXTRA** | In profile, not in baseline | Only with complete baselines |
| `·` | **UNCOVERED** | In profile, not in partial baseline | Standard text |
| `?` | **NOT SCANNED** | In baseline, not scanned yet | Run Full discovery |
| `🔒` | **PROTECTED** | Present but unreadable (access_denied) | Standard text |
| `■` | **SECRET** | Sensitive content redacted | Only shows match/mismatch |

#### Mark Details

**`=` MATCH**
- File exists in both baseline and profile
- Structure, size, and all bytes identical
- Contributes to MATCH verdict

**`≠` DIFFERS**
- File exists in both but has differences
- Differing bytes shown with offset/record numbers
- **Visual Highlighting:**
  - Desktop/Browser GUI: Yellow/orange background
  - Excel: Red text
  - Word/PowerPoint: Red text
  - Markdown: **Bold**

**`−` MISSING**
- File required by baseline but absent in profile
- Always indicates deviation (even if baseline is all-FF)
- Contributes to DIFFERS verdict

**`+` EXTRA**
- File present in profile but not in baseline
- Only shown when baseline is **complete**
- With partial baselines (bundled summary), use `·` instead

**`·` UNCOVERED**
- File exists in profile
- Not covered by partial baseline (e.g., bundled summary)
- Prevents MATCH verdict (incomplete coverage)

**`?` NOT SCANNED**
- File in baseline but not scanned from card
- Use **Full discovery** to scan
- Prevents MATCH verdict

**`🔒` PROTECTED**
- File exists but requires PIN authentication
- Structure visible, content not read
- Provide PIN to access content
- Contributes to INCOMPLETE EVIDENCE if not unlocked

**`■` SECRET**
- Sensitive content (Ki, OPc, PIN, PUK, ADM)
- Only shows: **match** / **mismatch** / **not provided**
- Never exported or displayed (security policy)

#### Quick Reference

**Good News Marks:** `=`
**Issues to Review:** `≠`, `−`, `+`
**Investigation Needed:** `?`, `·`, `🔒`
**Security Redacted:** `■`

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

This section covers common issues and their solutions. For quick answers, also see [Section 12: FAQ](#12-frequently-asked-questions).

### Hardware & Connection Issues

#### "No PC/SC reader found"

**Cause:** Reader not connected, driver missing, or PC/SC service not running

**Solutions:**

1. **Check physical connection**
   - Ensure reader is plugged into USB port
   - Try a different USB port
   - Check reader LED (if present) indicates power

2. **Windows: Verify Smart Card service**
   ```
   1. Press Win+R, type services.msc, press Enter
   2. Find "Smart Card"
   3. Status should be "Running"
   4. If not: Right-click → Start
   ```

3. **Linux: Check pcscd service**
   ```bash
   sudo systemctl status pcscd
   # If not running:
   sudo systemctl start pcscd
   
   # Test readers:
   pcsc_scan
   ```

4. **Refresh reader list**
   - Click ↻ button in app
   - Restart app if needed

5. **Install/update reader driver**
   - Visit manufacturer website
   - Download latest driver for your OS

---

#### "SELECT MF failed"

**Cause:** Card communication problem

**Solutions:**

1. **Check card insertion**
   - Remove and reinsert card
   - Ensure chip contacts face correctly
   - Clean contacts with soft cloth if dirty

2. **Verify card type**
   - Card must be UICC/SIM/USIM/ISIM
   - Not all smart cards are UICCs
   - Try a known-working card to test reader

3. **Card orientation**
   - Some readers are sensitive to orientation
   - Try inserting card rotated 180°

4. **Try different reader** (if available)

---

#### "pyscard / pyserial / pyftdi is not installed"

**Cause:** Missing Python dependencies

**Solutions:**

```bash
# For PC/SC reader support
pip install pyscard

# For AT modem support
pip install pyserial

# For FTDI SPI/I2C bridge support
pip install pyftdi
```

If installation fails:
```bash
# Upgrade pip first
pip install --upgrade pip

# Try with admin/sudo
sudo pip install pyscard  # Linux/macOS
# or run CMD as Administrator (Windows)
```

---

### PIN & Access Issues

#### Many files show `access_denied` / `🔒`

**Cause:** Files are PIN-protected

**Solutions:**

1. **Enter PIN and re-read**
   - Type PIN in PIN field
   - Click "Read card and compare" again
   - **Warning:** Verify PIN is correct to avoid blocking

2. **Accept limited comparison**
   - Protected files won't prevent other comparisons
   - Export will note which files were inaccessible
   - Consider verdict: may be "INCOMPLETE EVIDENCE"

3. **Check with card issuer**
   - Confirm correct PIN
   - Verify which files require authentication
   - Some test profiles have no PIN

---

### ISIM Issues

#### ISIM shows "could not be selected" or "logical channel failed"

**Important:** This is **not an app error** — it's a card issue the app is designed to detect.

**What this means:**

- ISIM application exists but cannot be properly accessed
- May be missing from EF_DIR
- May refuse logical channel selection
- This is evidence of a conformance problem

**Actions:**

1. **Verify in comparison results**
   - Check "Applications" tab
   - Look for ISIM status and channel info
   - Note any error messages

2. **Export report as evidence**
   - Create Word or Excel report
   - Document for QA/certification

3. **Check baseline expectations**
   - TS.48 requires ISIM on logical channel
   - Verify ISIM AID in EF_DIR
   - Confirm ISIM ADF (7FB0) exists

This is working as intended — the app is correctly identifying the issue.

---

### Comparison & Verdict Issues

#### Verdict always "INCOMPLETE EVIDENCE" with many `?` marks

**Cause:** Files not scanned

**Solution:** Use **Full discovery** scan depth
- Change "Scan depth" to "Full discovery"
- Re-run comparison
- Takes longer but covers all file IDs

---

#### TS.48 comparison never gives "MATCH"

**Cause:** Using partial bundled summary

**Solutions:**

**Option 1: Use official packages directly**
```
1. Set "Compare with" = "Another package"
2. Browse to TS48_v7.0_SAIP2.3.zip
3. Read card and compare
```

**Option 2: Build reference baselines (faster for repeated use)**
```bash
python -m src.cli build-reference \
  --package TS48_v7.0_SAIP2.3.zip \
  --pysim-path /path/to/pysim
```

Then select specific variant from dropdown.

---

#### GID1/GID2/PNN/OPL shown as missing (`−`)

**This is correct behavior** — not an error.

**Explanation:**

- These files genuinely don't exist on the card
- Even all-FF content would have matched if present
- Missing (`−`) indicates real deviation from TS.48 baseline
- This is evidence the profile is not TS.48 conformant

**No action needed** — document in report.

---

### Interface-Specific Issues

#### AT Modem: ISIM/CSIM/eUICC not selectable

**Cause:** Modem in CRSM mode or blocks logical channels

**Solutions:**

1. **Check AT command mode**
   - Current mode shown in log
   - CRSM only supports MF and USIM

2. **Try CSIM mode** (if modem supports)
   - Change "Command set" to "csim"
   - Re-run scan

3. **Accept limitations**
   - CRSM mode is inherently limited
   - Use USB reader for complete scans
   - Note in report: "Scanned via CRSM mode"

4. **Verify modem capabilities**
   ```bash
   python -m src.cli interfaces
   # Check which AT commands are available
   ```

---

#### SPI/I2C: Timeouts or repeated checksum errors

**Cause:** Incorrect framing or bus configuration

**Diagnostic:** Wrong settings cause timeouts/checksum errors, **not** incorrect data. If you're getting data but it looks wrong, the problem is elsewhere.

**Solutions:**

1. **Try both framing presets**
   - Switch between "GP" and "ISO"
   - One should work

2. **Check eUICC datasheet**
   - Verify NAD value (usually 0x00 or 0x21)
   - Confirm LEN encoding (1 or 2 bytes)
   - Check checksum type (LRC or CRC-16)

3. **Adjust bus parameters**
   
   **I2C:**
   - Verify 7-bit address (commonly 0x48, 0x50)
   - Try lower clock rate (100 kHz first)
   - Scan bus: `i2cdetect -y <bus>` (Linux)
   
   **SPI:**
   - Try all SPI modes (0, 1, 2, 3)
   - Reduce clock speed
   - Check chip select line

4. **Hardware checks**
   - Verify wiring connections
   - Check voltage levels (1.8V vs 3.3V)
   - Ensure proper pull-up resistors (I2C)

---

### SAIP Package Issues

#### Package shows only "Profile Elements"

**Cause:** pySim not found

**Solutions:**

1. **Install pySim**
   ```bash
   git clone https://github.com/osmocom/pysim.git
   pip install -r pysim/requirements.txt
   ```

2. **Configure path** (choose one)
   ```bash
   # Option A: Environment variable
   export PYSIM_PATH=/path/to/pysim
   
   # Option B: Command line flag
   python -m src.cli validate --pysim-path /path/to/pysim
   
   # Option C: Default Windows location
   # Place at: D:\pysim-master\pysim-master
   ```

3. **Verify detection**
   ```bash
   python -m src.cli interfaces
   # Check "pySim" line
   ```

---

### Browser GUI Issues

#### "Port in use" error

**Cause:** Another service using port 48148

**Solutions:**

1. **Use different port**
   ```bash
   python -m src.cli serve --port 8080
   ```

2. **Stop conflicting service**
   ```bash
   # Windows: Find process using port
   netstat -ano | findstr :48148
   taskkill /PID <process_id> /F
   
   # Linux/macOS
   lsof -ti:48148 | xargs kill
   ```

3. **Close other instance**
   - Check if another instance of app is running
   - Close previous browser GUI sessions

---

### Misc Issues

#### Card returns SW 91xx

**What it means:** Proactive command pending (normal UICC behavior)

**Action:** None needed. The app doesn't send FETCH, and reads continue normally. This is logged for information only.

---

#### Export fails with "sensitive data detected"

**What it means:** App detected secret content in export (safety feature)

**This should never happen** — it indicates a bug. If you see this:

1. Report the issue
2. Check which files were scanned
3. Use different export format
4. Contact support with details (don't send actual profile data)

---

### Still Having Issues?

1. **Check the log**
   - Switch to "Log" tab
   - Look for error messages
   - Note the failing command

2. **Run diagnostics**
   ```bash
   python -m src.cli interfaces
   python -m src.cli readers
   ```

3. **Try minimal test**
   - Use "Simulated card" mode
   - Load a test dump
   - Verify app functions correctly

4. **Collect information**
   - OS and version
   - Python version
   - App version
   - Hardware details
   - Error messages from log

---

## 12. Frequently Asked Questions

### General Usage

**Q: Can this app harm my card or profile?**

A: **No.** The app is completely read-only. It cannot write, enable, disable, delete, or personalize anything. The only commands sent are SELECT, READ, GET RESPONSE, STATUS, MANAGE CHANNEL, and (optionally) VERIFY for PIN. No UPDATE or DELETE commands are ever sent.

**Q: Do I need the official TS.48 packages to use this app?**

A: Not for basic analysis. The bundled summary covers critical checkpoints. However, for **complete TS.48 conformance testing with MATCH verdicts**, you need the official GSMA TS.48 v7 SAIP packages.

**Q: Which scan depth should I use?**

A: 
- **Known files** — Fast, covers all standard 3GPP/TS.48 files (90% of use cases)
- **Full discovery** — Comprehensive, finds custom/vendor-specific files, required for MATCH verdict

**Q: Why does my comparison never show MATCH?**

A: Several possible reasons:
1. Using bundled summary (partial) — Use official TS.48 packages
2. Scan depth = "Known files" — Use "Full discovery"
3. Some files protected (PIN) — Provide PIN
4. Profile genuinely differs — Review Comparison tab

**Q: Can I compare two custom profiles?**

A: **Yes.** Use one profile as baseline:
1. Read first profile → Export as JSON
2. Read second profile → Choose "Another package" → Select JSON from step 1

### Hardware & Interfaces

**Q: My USB reader isn't detected. What should I check?**

A: Checklist:
1. Reader driver installed?
2. Windows: Smart Card service running? (`services.msc`)
3. Linux: `pcscd` service running? (`sudo systemctl status pcscd`)
4. Card properly inserted?
5. Try different USB port
6. Click ↻ refresh button in app

**Q: Can I use contactless readers?**

A: **Yes**, if your card and reader both support contactless operation. The app treats it as standard PC/SC.

**Q: What's the difference between CSIM and CRSM modem modes?**

A: 
- **CSIM** — Full access (MF, USIM, ISIM, CSIM, eUICC). Preferred.
- **CRSM** — Limited to MF and USIM only. Fallback for modems that block AT+CSIM.

**Q: Do I need special hardware for SPI/I2C?**

A: 
- **PC:** Yes, FTDI FT232H or FT2232H USB bridge (~$15-30)
- **Linux embedded:** No, use kernel `/dev/spidev` or `/dev/i2c` directly

### Results & Comparison

**Q: What do the marks mean?**

A: Quick reference:
- `=` Same as baseline
- `≠` Differs (structure/size/content)
- `−` In baseline, missing in profile
- `+` In profile, not in baseline
- `🔒` Protected (access denied)
- `?` Not scanned (use Full discovery)

See [Section 7.5](#75-difference-marks) for complete list.

**Q: Why are GID1/GID2/PNN/OPL marked as missing (−)?**

A: They genuinely don't exist on the card. Even all-FF content would have matched if present, so this is a real deviation from TS.48.

**Q: What is "INCOMPLETE EVIDENCE"?**

A: The app cannot confirm a MATCH because:
- Partial baseline (bundled summary)
- Files not scanned (use Full discovery)
- Protected files without PIN
- BER-TLV files (structure-only comparison)

### ISIM Issues

**Q: ISIM shows "could not be selected" or "logical channel failed". Is this normal?**

A: **This is exactly what the app is designed to detect.** It's a real issue:
- Check if ISIM AID is listed in EF_DIR
- Verify ISIM ADF (7FB0) exists
- Some cards require logical channel for ISIM
- Export report as evidence of the issue

**Q: Why is ISIM tested on a logical channel?**

A: Per 3GPP specs, ISIM should work on logical channels. Some profiles incorrectly fail this test. The app checks both basic and logical channels.

### Exports & Reports

**Q: Which export format should I use?**

A: Depends on your needs:
- **Quick review** — Markdown (readable in any text editor)
- **Detailed analysis** — Excel (multiple sheets, filtering)
- **Formal reports** — Word (professional formatting)
- **Automation** — JSON (machine-readable, re-importable)
- **Presentations** — PowerPoint (executive summary)

**Q: Can I use exported JSON as a baseline?**

A: **Yes.** JSON exports contain complete profile data and can be re-imported as baselines for future comparisons.

**Q: Where do my exports go?**

A: 
- **Desktop GUI** — You choose location via save dialog
- **Browser GUI** — Downloads folder (temporary files cleaned on server stop)
- **CLI** — Specified via `-o` / `--output` flag

### Security & Privacy

**Q: Are my PINs/keys stored anywhere?**

A: **Absolutely not.** The app:
- Never logs PINs, Ki, OPc, ADM, or activation codes
- Stores secret files only as SHA-256 digests
- Redacts all sensitive data in exports
- Clears PINs from memory immediately after use

**Q: What happens if I accidentally export sensitive data?**

A: The app scans every export file for secret content patterns before writing. If any secret is detected, the file is **deleted** and export fails with an error.

**Q: Can this app extract activation codes or QR codes?**

A: **No.** Even if present in the profile, these are never extracted, displayed, or exported. Only match/mismatch status is shown.

### Advanced Topics

**Q: How do I build complete TS.48 reference baselines?**

A: 
```bash
python -m src.cli build-reference \
  --package TS48_v7.0_SAIP2.3.zip \
  --pysim-path /path/to/pysim
```

Baselines saved to `reference_data/ts48_v7/` and appear in variant dropdown.

**Q: Can I automate testing with scripts?**

A: **Yes.** Use CLI with exit codes:
```bash
python -m src.cli validate --reader -o report.xlsx
# Exit codes: 0=match, 1=differs, 2=incomplete, 3=error
```

**Q: How do I test without real hardware?**

A: Use **Simulated card** mode:
1. Source: "Simulated card"
2. Select dump or SAIP package
3. App responds as if card were present

Perfect for training, testing, and offline analysis.

**Q: Does this work with multi-IMSI or eSA profiles?**

A: **Yes.** The app reads the entire file system regardless of profile type. Multi-IMSI configurations appear in the file inventory and comparison.

**Q: Can I inspect disabled profiles?**

A: **No.** The card only exposes the **enabled** profile's file system. To inspect a disabled profile, enable it first (using SM-DP+ or device settings), then run the app.

### Performance

**Q: How long does a scan take?**

A: 
- **Known files** — 20-40 seconds
- **Full discovery** — 1-3 minutes (probes ~2000-3000 file IDs)
- **Modem (CRSM)** — Slower due to serial communication

**Q: Can I cancel a running scan?**

A: **Yes.** Click **Cancel** button. This is safe — the app only reads, so there's no risk to the card.

**Q: Why is Full discovery so slow?**

A: It probes every possible file ID in the file system (0x2F00-0x2FFF, 0x4F00-0x4FFF, 0x6F00-0x6FFF, 0x7F00-0x7FFF per DF). Most return "file not found," but this ensures complete coverage.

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
