# Quick start

Portable Windows package: unzip `TS48-eSIM-Inspector-2.0.0-win64.zip`, run **Check Setup.bat** to confirm the reader is found, then double-click **Start Browser GUI.bat** or **Start Desktop GUI.bat** and continue at step 3.

1. From source: install Python 3.9 or later, then in the app folder:

   ```cmd
   pip install -e ".[dev]"
   rem Optional PC/SC readers (needs a reader + OS PC/SC stack):
   rem pip install -e ".[pcsc]"
   ```

   Or: `pip install -r requirements.txt` then `python -m src.cli …`.

2. Start the app: double-click `start.bat` (desktop) or `start_web.bat` (browser, http://127.0.0.1:48148/), or run `python -m src.cli serve`.

3. **1 Source**: choose **Read a card**, the interface (for example **USB smart card reader (PC/SC)**) and the reader. Pick **Full discovery** for a complete comparison. Enter the PIN only if files are PIN-protected; each wrong PIN uses an attempt.

   No hardware? Choose **Simulated card** and pick a dump, saved scan or package, or choose **Open a file**.

4. **2 Compare with**: **TS.48 v7 Generic Test Profile** (variant **Auto**), or **Another package, dump or saved scan**, for example the official `TS48_v7.0_SAIP2.3` zip.

5. Click **Read card and compare**. Read the verdict, then use the **Comparison** tab: filter by mark or tick **Differences only**, and select a row to see the differing bytes.

6. **3 Export**: Markdown, JSON, Excel, CSV, Word or PowerPoint.

Marks: `=` same · `≠` differs · `−` missing · `+` extra · `·` outside a partial baseline · `?` not scanned · `🔒` not readable · `■` secret (match / mismatch / not provided).

The bundled TS.48 summary alone never gives MATCH. For a full TS.48 check, use the official package as the baseline, or run once:

```cmd
python -m src.cli build-reference --package TS48_v7.0_SAIP2.3.zip --pysim-path D:\pysim-master\pysim-master
```

More: [User Manual](docs/USER_MANUAL.md).
