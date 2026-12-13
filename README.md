# TS.48 eSIM Profile Inspector

**Professional tool for eSIM/UICC profile validation, conformance testing, and analysis**

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-See%20LICENSE-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey.svg)](#installation)

---

## Overview

The TS.48 eSIM Profile Inspector is a comprehensive tool for field application engineers (FAEs), test engineers, and QA teams working with eSIM/UICC profiles. It performs complete file-system validation, byte-level comparison, and conformance testing against GSMA TS.48 v7 specifications.

### Key Features

✅ **Complete Profile Reading**
- Reads every file from MF, TELECOM, USIM, ISIM, CSIM and sub-DFs
- Retrieves eUICC information (EID, EUICCInfo1/2, installed profiles)
- Supports both Known files (fast) and Full discovery (comprehensive) modes

✅ **Multiple Hardware Interfaces**
- USB smart card readers (PC/SC) — most common
- Cellular modems via AT commands (CSIM/CRSM)
- SPI/I2C for embedded eUICCs (FTDI bridge or Linux)
- I3C and custom bridges via opt-in plugin architecture (`INSPECTOR_ALLOW_PLUGINS=1`)
- Built-in virtual eSIM card and dump/package simulation for hardware-free testing

✅ **Comprehensive Comparison**
- GSMA TS.48 v7 conformance testing with auto-variant detection
- Compare against custom baselines (SAIP packages, dumps, saved scans)
- Byte-level difference highlighting with offset/record tracking
- Clear result summary: **Passed** / **Not fit** / incomplete evidence
- Special validation for critical files (GID1, GID2, PNN, OPL, ISIM)

✅ **Professional Reporting**
- Export to Excel, Word, PowerPoint, Markdown, JSON, CSV
- Side labels mark test-profile vs readout differences in exports
- Color-coded difference highlighting
- Complete audit trail with logs

✅ **Security First**
- **100% Read-Only** — Never writes, enables, or deletes
- Secrets never logged or exported (Ki, OPc, ADM, PIN, PUK)
- Browser GUI: loopback-only, Host check, per-session CSRF token
- Bus plug-ins disabled until you explicitly opt in
- Automatic secret leak detection in exports
- Redacted command logs for sensitive operations

📖 **Full Documentation:** [User Manual](docs/USER_MANUAL.md) • [Quick Start](QUICKSTART.md) • [Testing Guide](TESTING.md)

---

## Use Cases

| Scenario | Description |
|---|---|
| **TS.48 Conformance Testing** | Verify new profiles match GSMA TS.48 v7 specifications exactly |
| **QA & Production Validation** | Automated batch testing before shipping |
| **Field Troubleshooting** | Diagnose why profiles aren't working in devices |
| **Profile Comparison** | Understand differences between profile versions |
| **Package Analysis** | Inspect SAIP packages before personalization |
| **Regression Testing** | Ensure updates don't break existing functionality |
| **Documentation** | Generate professional validation reports |

## How It Works

```mermaid
graph LR
    A[eSIM/UICC Card] --> B[Read Interface]
    B --> C[Profile Scanner]
    C --> D[Comparison Engine]
    D --> E[Report Generator]
    E --> F[Excel/Word/JSON/etc]
    
    G[Baseline: TS.48/Package/Dump] --> D
    
    style A fill:#e1f5ff
    style F fill:#e8f5e9
    style D fill:#fff3e0
```

### Reading Phase

**Interfaces Supported:**
- 🔌 USB smart card readers (PC/SC)
- 📱 Cellular modems (AT+CSIM / AT+CRSM)
- 🔧 SPI/I2C (FTDI FT232H/FT2232H or Linux /dev)
- 🎯 Custom bridges (plugin architecture)
- 💾 File import (SAIP .der/.zip, JSON dumps)

**Scan Coverage:**
- Master File (MF) and all MF-level EFs
- DF_TELECOM and sub-DFs (PHONEBOOK, GRAPHICS, etc.)
- ADF_USIM, ADF_ISIM, ADF_CSIM applications
- eUICC information (EID, profiles, capabilities)
- Two modes: Known files (catalog, fast) or Full discovery (comprehensive)

### Comparison Phase

**Validation Checks:**
- ✓ File presence (missing / extra files)
- ✓ File structure (transparent, linear, cyclic, BER-TLV)
- ✓ File size (bytes, record size, record count)
- ✓ Content (byte-level with offset tracking)
- ✓ Applications (AID, EF_DIR listing, channel access)
- ✓ TS.48 rules (critical files, ISIM requirements)

**Difference Marks:**

| Mark | Meaning |
|---|---|
| `=` | Identical to baseline |
| `≠` | Differs (structure/size/content) |
| `−` | In baseline, missing in profile |
| `+` | In profile, not in baseline |
| `·` | Not covered by partial baseline |
| `?` | In baseline, not scanned yet |
| `🔒` | Present but PIN-protected |
| `■` | Secret (match/mismatch only) |

**Verdicts:**
- **MATCH** — Profile fully conformant ✓
- **DIFFERS** — Deviations found, review required
- **INCOMPLETE EVIDENCE** — Partial validation (see reasons)

### Export Phase

Generate professional reports in multiple formats:

| Format | Use Case | Features |
|---|---|---|
| **Excel (.xlsx)** | Detailed analysis | Multiple sheets, filtering, color-coded diffs |
| **Word (.docx)** | Formal reports | Professional formatting, tables, highlights |
| **PowerPoint (.pptx)** | Presentations | Executive summary slides |
| **Markdown (.md)** | Documentation | Version control friendly, readable |
| **JSON (.json)** | Automation | Machine-readable, re-importable as baseline |
| **CSV (.csv)** | Data processing | Simple tabular format |

---

## Installation

### Option 1: Portable Windows Package (Recommended for Quick Start)

**Zero installation required** — Self-contained executable package.

1. **Download** `TS48-eSIM-Inspector-2.0.0-win64.zip`
2. **Extract** to any folder (e.g., `C:\TS48-Inspector`)
3. **Run** launchers:
   - `Start App.bat` — One app (browser GUI at http://127.0.0.1:48148/)
   - `Start Desktop GUI.bat` — Optional desktop window for the same app
   - `Check Setup.bat` — Verify readers detected

**What's Included:**
- Bundled Python 3.12
- All dependencies (pyscard, pyserial, openpyxl, etc.)
- Tk GUI libraries
- No admin rights required
- No system modifications

**Build Portable Package Yourself:**

```bash
python packaging/build_windows.py
# Output: dist/TS48-eSIM-Inspector-X.X.X-win64.zip
```

*Linux users: requires `msitools` package for Tk extraction*

---

### Option 2: Install from Source

**Requirements:**
- Python 3.9 or later
- pip package manager

**Installation Steps:**

```bash
# Clone repository
git clone https://github.com/bevog/ts48-esim-inspector.git
cd ts48-esim-inspector

# Install core dependencies
pip install -r requirements.txt

# Optional: FTDI SPI/I2C support
pip install pyftdi

# Optional: pySim for SAIP package decoding
# Download: https://github.com/osmocom/pysim
# Configure: export PYSIM_PATH=/path/to/pysim
```

**What Gets Installed:**

| Package | Purpose |
|---|---|
| `pyscard` | PC/SC smart card reader support |
| `pyserial` | AT modem communication |
| `openpyxl` | Excel report generation |
| `python-docx` | Word document export |
| `python-pptx` | PowerPoint presentation export |
| `click` | Command-line interface |
| `pyftdi` *(optional)* | FTDI SPI/I2C bridges |

---

## Quick Start

### 5-Minute Validation

**Step 1: Launch Application**

| Interface | Windows (Portable) | Source Install |
|---|---|---|
| **One app (browser)** | Double-click `Start App.bat` | `./start.sh` or `python -m src.cli serve` |
| **Desktop GUI** | Double-click `Start Desktop GUI.bat` | `./start_desktop.sh` or `python -m src.gui` |
| **Command Line** | `Command Prompt Here.bat` | `python -m src.cli --help` |

**Step 2: Connect Hardware**
- Insert eSIM/UICC into USB smart card reader
- Ensure profile to test is **enabled**

**Step 3: Configure & Read**
1. Select interface: **USB smart card reader (PC/SC)**
2. Choose reader from dropdown (or leave empty for first reader)
3. Set scan depth: **Known files** (fast) or **Full discovery** (complete)
4. Select baseline: **TS.48 v7** → **Auto** (finds best variant)
5. Click **"Read card and compare"**

**Step 4: Review Results**
- Check **Verdict** (MATCH / DIFFERS / INCOMPLETE)
- Review **Comparison** tab for differences
- Check **Applications** tab for ISIM status
- Export to **Excel** or **Word** for documentation

**Offline edit (optional):** Files tab or `python -m src.cli edit …` / `edit-batch` change JSON/memory only — never the card. Secrets cannot be edited.

**No Hardware?** Click **Try sample profile** in the GUI, or run `python -m src.cli demo`.

---

## Command Line Usage

### Basic Examples

```bash
# Setup check and bundled sample (no hardware)
python -m src.cli check-setup
python -m src.cli demo
python -m src.cli demo --baseline self -o sample-match.md

# Save a reusable scan, then batch-validate a folder of dumps
python -m src.cli save-scan -i card.json -o golden.json
python -m src.cli batch-validate ./dumps --baseline file --baseline-file golden.json --out-dir ./reports

# Quick validation - read card, compare with TS.48, export Excel
python -m src.cli validate --reader -o report.xlsx

# Full scan with multiple outputs
python -m src.cli validate \
    --reader \
    --depth full \
    -o report.xlsx \
    -o report.md \
    -o report.json

# AT modem interface
python -m src.cli validate \
    --interface at \
    --opt port=/dev/ttyUSB0 \
    --opt at_mode=csim \
    -o report.docx

# SAIP package comparison
python -m src.cli validate \
    --input profile.der \
    --baseline file \
    --baseline-file TS48_v7.0_SAIP2.3.zip \
    -o comparison.xlsx

# Compare two profiles directly
python -m src.cli compare baseline.json test.json -o diff.md

# Inventory scan (no comparison)
python -m src.cli scan --reader --depth full -o inventory.json

# Build TS.48 reference baselines
python -m src.cli build-reference \
    --package TS48_v7.0_SAIP2.3.zip \
    --pysim-path /path/to/pysim
```

### Exit Codes (for automation)

| Code | Meaning | CI/CD Action |
|---|---|---|
| **0** | MATCH | ✅ Pass build |
| **1** | DIFFERS | ❌ Fail build |
| **2** | INCOMPLETE EVIDENCE | ⚠️ Decide based on context |
| **3** | ERROR | ❌ Fail build (technical issue) |

### Batch Processing Example

```bash
#!/bin/bash
# Batch validate multiple profiles
for card in {1..10}; do
    echo "Testing card $card..."
    python -m src.cli validate \
        --reader \
        --depth full \
        -o "reports/card_${card}.xlsx"
    
    if [ $? -eq 0 ]; then
        echo "✓ Card $card: MATCH"
    else
        echo "✗ Card $card: FAILED"
    fi
done
```

For complete CLI reference, see the [User Manual](docs/USER_MANUAL.md#10-command-line).

---

## TS.48 Reference Data

The app includes a **bundled summary** at `reference_data/ts48_v7_reference.json`:

**What's Included:**
- ✓ Critical file verification points (GID1, GID2, PNN, OPL)
- ✓ ISIM and USIM AID requirements
- ✓ EF_DIR structure validation
- ⚠️ **Partial coverage** — Gives INCOMPLETE EVIDENCE at best

**For Complete Conformance Testing:**

Official GSMA TS.48 v7 SAIP packages required (not included). Two approaches:

| Method | Speed | Use Case |
|---|---|---|
| **Direct comparison** | Slower (each test) | First-time users, occasional testing |
| **Pre-built baselines** | Fast (one-time build) | Frequent testing, automation |

**Build Pre-Built Baselines:**

```bash
python -m src.cli build-reference \
    --package TS48_v7.0_SAIP2.3.zip \
    --pysim-path /path/to/pysim

# Creates: reference_data/ts48_v7/[variants]/
# Then select specific variant from GUI dropdown
```

**Security:** Secrets never copied from reference packages. Only SHA-256 digests stored.

---

## Project Architecture

```
ts48-esim-inspector/
│
├── src/                          # Core application
│   ├── gui.py                    # Desktop GUI (tkinter)
│   ├── webapp.py                 # Web server
│   ├── web/                      # Browser GUI (HTML/JS/CSS)
│   │   ├── index.html
│   │   ├── app.js
│   │   └── style.css
│   ├── cli.py                    # Command-line interface
│   ├── app_service.py            # Shared business logic
│   ├── card_reader.py            # Read-only scanner
│   ├── euicc.py                  # ES10 eUICC info retrieval
│   ├── transports/               # Hardware interfaces
│   │   ├── pcsc.py               # USB readers
│   │   ├── at_modem.py           # Cellular modems
│   │   ├── buses.py              # SPI/I2C
│   │   ├── t1.py                 # T=1 protocol
│   │   └── simulated.py          # Virtual cards
│   ├── saip.py                   # SAIP package decoder
│   ├── profile_reader.py         # Dump parsers
│   ├── diff.py                   # Comparison engine
│   ├── baseline.py               # Baseline management
│   ├── comparator.py             # TS.48 validation rules
│   ├── exporters.py              # Report generators
│   ├── security.py               # Secret redaction
│   ├── reporter.py               # Report formatting
│   └── uicc_names.py             # File ID catalog
│
├── tests/                        # Test suite
│   ├── test_*.py                 # Unit tests
│   ├── synthetic.py              # Test data generator
│   └── fixtures/                 # Test fixtures
│
├── packaging/                    # Windows portable build
│   ├── build_windows.py          # Build script
│   └── requirements-windows.txt  # Dependencies
│
├── reference_data/               # TS.48 baselines
│   ├── ts48_v7_reference.json    # Bundled summary
│   └── ts48_v7/                  # Pre-built baselines (after build-reference)
│
├── docs/                         # Documentation
│   └── USER_MANUAL.md            # Comprehensive guide (3500+ lines)
│
├── README.md                     # This file
├── QUICKSTART.md                 # Quick start guide
├── TESTING.md                    # Testing guide
├── LICENSE                       # License
├── requirements.txt              # Python dependencies
├── setup.py                      # Package metadata
├── start.bat / start.sh          # One-app launcher (browser GUI)
├── start_desktop.bat / .sh       # Optional desktop GUI
├── start_web.bat / start_web.sh  # Compatibility aliases for start.*
└── .gitignore                    # Git exclusions
```

---

## Testing

The project includes a comprehensive test suite with 100% coverage of core logic.

**Run Tests:**

```bash
# All tests (no hardware required)
python -m pytest

# With coverage report
python -m pytest --cov=src --cov-report=html

# Specific test file
python -m pytest tests/test_card_reader.py

# Verbose output
python -m pytest -v
```

**Test Features:**
- ✓ Deterministic synthetic profile generation
- ✓ Fake transports (no hardware needed)
- ✓ Comprehensive APDU sequence validation
- ✓ Comparison logic verification
- ✓ Export format validation
- ✓ Security redaction checks

**Optional Tests with Real Data:**

Set environment variables to test against official packages:

```bash
export TS48_PACKAGE=/path/to/TS48_v7.0_SAIP2.3.zip
export PYSIM_PATH=/path/to/pysim
python -m pytest -v
```

See [TESTING.md](TESTING.md) for detailed testing guide.

---

## Examples & Tutorials

### Example 1: Basic Conformance Test

```python
# Using Python API (advanced users)
from src.app_service import AppService
from src.card_reader import CardReader

# Create reader
reader = CardReader(interface='pcsc', reader_name='')

# Scan profile
profile = reader.scan_full()

# Compare with TS.48
service = AppService()
result = service.compare_with_ts48(profile, variant='Auto')

# Generate report
service.export(result, 'report.xlsx', 'report.md')

print(f"Verdict: {result.verdict}")
print(f"Differences: {result.mark_counts['differs']}")
```

### Example 2: Automated CI/CD Integration

```yaml
# .github/workflows/validate.yml
name: Profile Validation

on: [push, pull_request]

jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: '3.9'
      
      - name: Install dependencies
        run: pip install -r requirements.txt
      
      - name: Validate profile
        run: |
          python -m src.cli validate \
            --input profiles/test.der \
            --baseline file \
            --baseline-file refs/ts48.json \
            -o report.json
      
      - name: Upload report
        uses: actions/upload-artifact@v3
        with:
          name: validation-report
          path: report.json
```

### Example 3: Batch Analysis Script

```python
#!/usr/bin/env python3
"""Batch validate profiles and generate summary."""
import subprocess
import json
from pathlib import Path

profiles_dir = Path('profiles')
reports_dir = Path('reports')
reports_dir.mkdir(exist_ok=True)

results = []

for profile_file in profiles_dir.glob('*.der'):
    print(f"Validating {profile_file.name}...")
    
    report_file = reports_dir / f"{profile_file.stem}.json"
    
    result = subprocess.run([
        'python', '-m', 'src.cli', 'validate',
        '--input', str(profile_file),
        '-o', str(report_file)
    ], capture_output=True)
    
    with open(report_file) as f:
        data = json.load(f)
    
    results.append({
        'file': profile_file.name,
        'verdict': data['verdict'],
        'differs': data['mark_counts'].get('differs', 0),
        'exit_code': result.returncode
    })

# Generate summary
print("\n=== Validation Summary ===")
for r in results:
    status = "✓" if r['exit_code'] == 0 else "✗"
    print(f"{status} {r['file']}: {r['verdict']} ({r['differs']} differs)")
```

---

## Troubleshooting

### Common Issues

**Issue: "No PC/SC reader found"**
- **Cause:** Reader not connected or driver missing
- **Fix:** 
  - Windows: Check Smart Card service is running
  - Linux: `sudo systemctl start pcscd`
  - Verify reader with `Check Setup.bat` or `python -m src.cli readers`

**Issue: "SELECT MF failed"**
- **Cause:** Card communication problem
- **Fix:** 
  - Remove and reinsert card
  - Check card orientation
  - Try different USB port
  - Clean card contacts

**Issue: "pySim not found"**
- **Cause:** pySim not installed or path not configured
- **Fix:**
  ```bash
  export PYSIM_PATH=/path/to/pysim
  # or
  python -m src.cli validate --pysim-path /path/to/pysim ...
  ```

**Issue: Many files show "access_denied" (🔒)**
- **Cause:** Files are PIN-protected
- **Fix:** Re-run with `--pin 1234` (GUI: enter PIN field)

**More Help:**
- 📖 [Complete Troubleshooting Guide](docs/USER_MANUAL.md#11-troubleshooting)
- 🔧 [FAQ Section](docs/USER_MANUAL.md#12-frequently-asked-questions)
- 📋 [Issue Tracker](https://github.com/bevog/ts48-esim-inspector/issues)

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, tests, and PR expectations. Security reports: [SECURITY.md](SECURITY.md).

```bash
git clone https://github.com/bevog/ts48-esim-inspector.git
cd ts48-esim-inspector
pip install -e ".[dev]"
python -m pytest
```

---

## License

See [LICENSE](LICENSE) file for details.

---

## Acknowledgments

- **GSMA** — TS.48 specification
- **3GPP** — USIM/ISIM specifications
- **TCA (Trusted Connectivity Alliance)** — SAIP format
- **pySim** — SAIP decoding library
- **Community contributors** — Testing and feedback

---

## Support & Contact

- 📖 **Documentation:** [User Manual](docs/USER_MANUAL.md) • [Quick Start](QUICKSTART.md)
- 🐛 **Issues:** [GitHub Issues](https://github.com/bevog/ts48-esim-inspector/issues)
- 💬 **Discussions:** [GitHub Discussions](https://github.com/bevog/ts48-esim-inspector/discussions)
- 📧 **Email:** See repository for contact information

---

**Made with ❤️ for FAEs and test engineers worldwide**
