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

3. **No hardware?** Click **Try sample profile** (or run `python -m src.cli demo`) to load the bundled sample and walk the comparison UI. For a known MATCH, use `python -m src.cli demo --baseline self`.

   Save a reusable baseline any time with **Save scan JSON**, or:

   ```cmd
   python -m src.cli save-scan -i card.json -o golden.json
   python -m src.cli batch-validate dumps\ --baseline file --baseline-file golden.json --out-dir reports
   ```

4. **1 Source**: choose **Read a card**, the interface (for example **USB smart card reader (PC/SC)**) and the reader. Pick **Full discovery** for a complete comparison. Enter the PIN only if files are PIN-protected; each wrong PIN uses an attempt.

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

More: [User Manual](docs/USER_MANUAL.md).
