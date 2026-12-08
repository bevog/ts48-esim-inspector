"""In-app Using / Help topics that deep-link into the User Manual."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

try:
    from . import __version__
except ImportError:
    __version__ = '2.0.0'

# Each topic powers the Using menu (desktop + browser) and F1 help.
# ``manual_anchor`` matches headings in docs/USER_MANUAL.md (GitHub-style slugs).
HELP_TOPICS: List[Dict[str, Any]] = [
    {
        'id': 'quick-start',
        'title': 'Quick start',
        'summary': 'Read a card or open a dump, compare with TS.48 v7, review the verdict, then export.',
        'body': (
            '1. Choose **Read a card** (PC/SC or another interface) or **Open a file**.\n'
            '2. Under **Compare with**, pick **TS.48 v7** (variant Auto) or another package/dump.\n'
            '3. Click **Read card and compare** (or **Open file and compare**).\n'
            '4. Check the verdict banner, filter **Differences only**, and open a row for hex detail.\n'
            '5. Export Markdown, Excel, Word, or JSON from section 3.\n\n'
            'No hardware? Use **Simulated card** with a dump, or open a SAIP/JSON file directly.'
        ),
        'manual_anchor': 'quick-start-guide',
    },
    {
        'id': 'marks',
        'title': 'Difference marks',
        'summary': 'What = ≠ − + · ? 🔒 ■ mean in the Comparison tab.',
        'body': (
            '| Mark | Meaning |\n'
            '| --- | --- |\n'
            '| `=` | Identical to the baseline |\n'
            '| `≠` | Differs (structure, size, or content) |\n'
            '| `−` | In the baseline, missing in the profile |\n'
            '| `+` | In the profile, not in the baseline |\n'
            '| `·` | Outside a partial baseline (not covered) |\n'
            '| `?` | In the baseline, not scanned yet |\n'
            '| `🔒` | Present but PIN-protected / not readable |\n'
            '| `■` | Secret field (match / mismatch / not provided only) |\n\n'
            'A missing file is never shown as all-FF content. All-FF means present but unassigned.'
        ),
        'manual_anchor': '75-difference-marks',
    },
    {
        'id': 'baselines',
        'title': 'Choosing a baseline',
        'summary': 'TS.48 Auto vs bundled summary vs another package or saved scan.',
        'body': (
            '**TS.48 v7 Auto** tries installed per-variant references and picks the best fit. '
            'If none are installed, the **bundled summary** is used — it is partial and cannot prove a full MATCH.\n\n'
            'For a full conformance check, either:\n'
            '- Compare against the official `TS48_v7.0_SAIP2.3` zip under **Another package**, or\n'
            '- Run `python -m src.cli build-reference --package …` once so Auto can use real variants.\n\n'
            '**Another package / dump / saved scan** compares against any SAIP, JSON dump, or earlier export. '
            '**No comparison** reads inventory only.'
        ),
        'manual_anchor': '74-choosing-the-baseline',
    },
    {
        'id': 'interfaces',
        'title': 'Reading interfaces',
        'summary': 'Virtual eSIM, PC/SC, modem AT, SPI/I2C, plug-ins, and simulated dumps.',
        'body': (
            '- **Virtual eSIM card** — Built-in card for offline testing (no hardware). '
            'Test credentials: PIN1=`1234`, PIN2=`5678`, ADM=`0123456789ABCDEF` (ref `0x0A`). '
            'Never logged or exported.\n'
            '- **PC/SC** — USB readers (most common). Use **↻** to refresh the reader list.\n'
            '- **AT modem** — Prefer `AT+CSIM` with channel support; `AT+CRSM` is MF/USIM only.\n'
            '- **SPI / I2C** — FTDI bridges or Linux `/dev` nodes; T=1 framing applies.\n'
            '- **I3C / custom** — Supply a trusted `module:Class` or `file.py:Class` plug-in.\n'
            '- **Simulated** — Same APDU path from a dump/package, or leave empty for the virtual card.\n\n'
            'Every interface shares one read-only APDU allow-list. The app never writes to the card.'
        ),
        'manual_anchor': '4-reading-interfaces',
    },
    {
        'id': 'security',
        'title': 'Security & secrets',
        'summary': 'Read-only card access; PIN, Ki, OPc, ADM never logged or exported.',
        'body': (
            'Card access is **100% read-only** (SELECT / READ / STATUS / channel open-close / VERIFY PIN / '
            'allow-listed ES10 reads only).\n\n'
            'Enter a PIN only when files are PIN-protected; each wrong attempt counts on the card. '
            'The PIN is sent only in VERIFY and is never stored, logged, or exported.\n\n'
            'Ki, OPc, ADM, PUK and similar secrets appear only as digests or match/mismatch marks. '
            'Exports are scanned for secret material before they are kept.'
        ),
        'manual_anchor': '9-security-and-redaction',
    },
    {
        'id': 'export',
        'title': 'Exporting results',
        'summary': 'Markdown, JSON, Excel, CSV, Word, and PowerPoint reports.',
        'body': (
            'After a read (and optional compare), use section **3 Export**:\n'
            '- **Markdown / Word** — narrative reports for FAEs and customers\n'
            '- **Excel / CSV** — row-level analysis and batch tracking\n'
            '- **JSON** — machine-readable; can be re-imported as a dump or baseline\n'
            '- **PowerPoint** — short summary decks\n\n'
            'CLI: `python -m src.cli validate … -o report.xlsx -o report.md`.'
        ),
        'manual_anchor': '8-exporting-results',
    },
    {
        'id': 'troubleshoot',
        'title': 'Troubleshooting',
        'summary': 'No reader, INCOMPLETE EVIDENCE, ISIM / PIN problems.',
        'body': (
            '**No PC/SC readers** — Install pyscard (`pip install \'ts48-esim-inspector[pcsc]\'`), '
            'start the OS smart-card service, reseat the reader, then refresh.\n\n'
            '**INCOMPLETE EVIDENCE** — Usually the bundled summary, unread/PIN-locked files, or a '
            'structure-only compare. Use a full baseline and Full discovery when you need MATCH.\n\n'
            '**ISIM missing / channel errors** — Prefer CSIM over CRSM on modems; confirm EF_DIR lists ISIM.\n\n'
            '**Browser GUI will not open** — Only `127.0.0.1` / `localhost`; try another `--port` if 48148 is busy.'
        ),
        'manual_anchor': '11-troubleshooting',
    },
    {
        'id': 'cli',
        'title': 'Command line',
        'summary': 'Scriptable validate, scan, compare, inspect, find, self-test, and serve.',
        'body': (
            'From the app folder:\n\n'
            '```\n'
            'python -m src.cli validate --reader --depth full -o report.xlsx\n'
            'python -m src.cli scan --reader -o inventory.json\n'
            'python -m src.cli compare BASELINE PROFILE -o diff.md\n'
            'python -m src.cli inspect -i scan.json\n'
            'python -m src.cli find -i scan.json GID1\n'
            'python -m src.cli self-test\n'
            'python -m src.cli serve\n'
            'python -m src.cli readers\n'
            'python -m src.cli check-reference\n'
            '```\n\n'
            'Exit codes: 0 MATCH · 1 DIFFERS · 2 INCOMPLETE EVIDENCE · 3 error. '
            '`self-test` exits 0 only when every offline check passes.'
        ),
        'manual_anchor': '10-command-line',
    },
    {
        'id': 'tools',
        'title': 'Tools menu',
        'summary': 'Inspect, find files, copy verdict, and run offline self-test.',
        'body': (
            '**Tools** (desktop menu bar / browser top bar):\n'
            '- **Inspect current profile** — file counts, critical TS.48 files, applications\n'
            '- **Find files** — search path / name / file ID in the loaded profile\n'
            '- **Copy verdict** — clipboard text for tickets and chat\n'
            '- **Run offline self-test** — reference, manual, self-compare MATCH, no false MATCH '
            'on the bundled summary, export redaction, and find\n\n'
            'CLI equivalents: `inspect`, `find`, `self-test`.'
        ),
        'manual_anchor': '10-command-line',
    },
]


def topic_by_id(topic_id: str) -> Optional[Dict[str, Any]]:
    for topic in HELP_TOPICS:
        if topic['id'] == topic_id:
            return topic
    return None


def help_catalog() -> Dict[str, Any]:
    return {
        'version': __version__,
        'manual_path': 'USER_MANUAL.md',
        'manual_url': '/manual',
        'topics': [
            {
                'id': topic['id'],
                'title': topic['title'],
                'summary': topic['summary'],
                'body': topic['body'],
                'manual_anchor': topic['manual_anchor'],
                'manual_url': f"/manual#{topic['manual_anchor']}",
            }
            for topic in HELP_TOPICS
        ],
    }


def about_text() -> str:
    return (
        f'TS.48 eSIM Profile Inspector {__version__}\n\n'
        'Read every file of an eSIM/UICC profile and compare it with the GSMA TS.48 v7 '
        'Generic Test Profile or another profile. Card access is read-only.\n\n'
        'Open Help → User Manual for the full guide, or press F1 for the Using menu.'
    )
