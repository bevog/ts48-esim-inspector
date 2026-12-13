# Quick start

Portable Windows package: unzip `TS48-eSIM-Inspector-2.0.0-win64.zip`, run **Check Setup.bat** to confirm the reader is found, then double-click **Start Browser GUI.bat** or **Start Desktop GUI.bat** and continue at step 3.

1. From source: install Python 3.9 or later, then in the app folder:

   ```cmd
   pip install -e ".[dev]"
   rem Optional PC/SC readers (needs a reader + OS PC/SC stack):
   rem pip install -e ".[pcsc]"
   ```

   Or: `pip install -r requirements.txt` then `python -m src.cli …`.
   Check readiness any time with `python -m src.cli check-setup`.

2. Start the app (one entry): `./start.sh` / `start.bat` opens the browser GUI at http://127.0.0.1:48148/. Desktop GUI: `python -m src.gui` or `start_desktop.sh` / `start_desktop.bat`.

3. **No hardware?** Choose interface **Virtual eSIM card** and click **Read card and compare**
   (optional test PIN1=`1234`, PIN2=`5678`, ADM=`0123456789ABCDEF`). Or click **Try sample profile** /
   `python -m src.cli demo`. For a known MATCH: `python -m src.cli demo --baseline self`.

   CLI virtual scan:

   ```cmd
   python -m src.cli validate --interface virtual --depth full -o report.md
   python -m src.cli validate --interface virtual --pin 1234 --pin2 5678 --adm 0123456789ABCDEF -o report.json
   ```

   Save a reusable baseline any time with **Save scan JSON**, or:

   ```cmd
   python -m src.cli save-scan --interface virtual -o golden.json
   python -m src.cli batch-validate dumps\ --baseline file --baseline-file golden.json --out-dir reports
   ```

4. **1 Source**: choose **Read a card**, then **Virtual eSIM card** (no hardware) or a real interface
   such as **USB smart card reader (PC/SC)**. Pick **Full discovery** for a complete comparison.
   Enter PIN/ADM only if files are protected; each wrong attempt counts.

   Or choose **Open a file** / **Simulated card** with your own dump, saved scan or package.

5. **2 Compare with**: **TS.48 v7 Generic Test Profile** (variant **Auto**), or **Another package, dump or saved scan**, for example the official `TS48_v7.0_SAIP2.3` zip.

6. Click **Read card and compare**. Read the verdict, then use the **Comparison** tab: filter by mark or tick **Differences only**, and select a row to see the differing bytes (Copy path / Copy hex in the browser drawer).

7. **3 Export**: Markdown, JSON, Excel, CSV, Word or PowerPoint.

Marks: `=` same · `≠` differs · `−` missing · `+` extra · `·` outside a partial baseline · `?` not scanned · `🔒` not readable · `■` secret (match / mismatch / not provided).

The bundled TS.48 summary alone never gives MATCH. For a full TS.48 check, use the official package as the baseline, or run once:

Offline edit: after a load, use the **Files** tab (Editable only / Apply edit) or `python -m src.cli edit` / `edit-batch`. Edits are offline JSON only — never written to the card.

```cmd
python -m src.cli build-reference --package TS48_v7.0_SAIP2.3.zip --pysim-path D:\pysim-master\pysim-master
```

SPI/I2C/I3C bridge plug-ins execute local code and are off by default. Only when you trust the plug-in:

```cmd
set INSPECTOR_ALLOW_PLUGINS=1
python -m src.cli validate --interface i3c --opt plugin=my_bridge.py:Bridge -o report.md
```

More: [User Manual](docs/USER_MANUAL.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md).
