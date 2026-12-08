"""
Report exports: Markdown, JSON, Excel, CSV, Word and PowerPoint.

All formats are built from the same redacted data: secret files carry no content, only a
match / mismatch / not provided status. After writing, every file is scanned for the
content of the profile's secret files, and the export is deleted if any is found.
"""

import csv
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from .baseline import serialize_profile
    from .card_reader import inventory_rows
    from .diff import (MARKS, SUMMARY_LABELS, VERDICT_SUMMARY_LABELS, VERDICT_TEXT,
                       DiffResult, DiffRow, hex_segments)
    from .euicc import euicc_rows
    from .profile_reader import ProfileData
    from .uicc_names import is_sensitive_key
except ImportError:
    from baseline import serialize_profile
    from card_reader import inventory_rows
    from diff import (MARKS, SUMMARY_LABELS, VERDICT_SUMMARY_LABELS, VERDICT_TEXT,
                      DiffResult, DiffRow, hex_segments)
    from euicc import euicc_rows
    from profile_reader import ProfileData
    from uicc_names import is_sensitive_key

FORMATS = {
    'md': 'Markdown (.md)',
    'json': 'JSON (.json)',
    'xlsx': 'Excel (.xlsx)',
    'csv': 'CSV (.csv)',
    'docx': 'Word (.docx)',
    'pptx': 'PowerPoint (.pptx)',
}

APP_NAME = 'TS.48 eSIM Profile Inspector'
CRITICAL_LABELS = {
    'ADF.USIM/6F3E': 'EF_GID1', 'ADF.USIM/6F3F': 'EF_GID2', 'ADF.USIM/6FC5': 'EF_PNN',
    'ADF.USIM/6FC6': 'EF_OPL', 'MF/2F00': 'EF_DIR', 'ADF.ISIM': 'ADF_ISIM',
}

# Clear side labels in every export: test profile = baseline, readout = scanned/loaded profile.
TEST_PROFILE_LABEL = 'Test profile (baseline)'
READOUT_LABEL = 'Readout profile'
CHANGE_LABELS = {
    '=': 'Same in test profile and readout',
    '≠': 'Differs: test profile vs readout',
    '−': 'In test profile, missing in readout',
    '+': 'In readout, not in test profile',
    '·': 'In readout, outside partial test profile',
    '?': 'In test profile, not scanned in readout',
    '🔒': 'Present in readout but not readable',
    '■': 'Secret field (match / mismatch / not provided only)',
}


@dataclass
class Report:
    diff: Optional[DiffResult]
    profile: ProfileData
    title: str = 'eSIM profile comparison'
    generated: str = field(default_factory=lambda: datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %Z (UTC%z)'))
    # When True, comparison tables/sheets list only ≠ / − / + and secret mismatches.
    # Verdict, mark counts, applications, secrets, eUICC and inventory stay complete.
    differences_only: bool = False

    @property
    def inventory(self) -> List[Dict[str, Any]]:
        return inventory_rows(self.profile)

    @property
    def euicc(self) -> List[Tuple[str, str]]:
        return euicc_rows(self.profile.euicc)

    def comparison_rows(self) -> List[DiffRow]:
        if self.diff is None:
            return []
        if self.differences_only:
            return self.diff.differences()
        return list(self.diff.rows)


class SecretLeakError(ValueError):
    pass


# --------------------------------------------------------------------------- helpers

def excerpt(row: DiffRow, side: str, limit: int = 32) -> List[Tuple[str, bool]]:
    """Hex around the first difference, as (text, differs) runs. Empty for secret rows."""
    if row.sensitive:
        return []
    hex_text = row.expected_hex if side == 'expected' else row.actual_hex
    if not hex_text or not row.diff_bytes:
        return []
    start = max(0, row.diff_bytes[0] - 4)
    if row.record_size and row.diff_records:
        start = (row.diff_records[0] - 1) * row.record_size
        limit = min(max(limit, row.record_size), 64)
    data = hex_text[start * 2:(start + limit) * 2]
    shifted = [offset - start for offset in row.diff_bytes if start <= offset < start + limit]
    segments = hex_segments(data, shifted)
    if start:
        segments.insert(0, (f'@{start}: ', False))
    if len(hex_text) // 2 > start + limit:
        segments.append((' …', False))
    return segments


def _plain(segments: List[Tuple[str, bool]]) -> str:
    return ''.join(text for text, _ in segments)


def _markdown_hex(segments: List[Tuple[str, bool]]) -> str:
    return ''.join(f'**{text.strip()}** ' if flag else text for text, flag in segments).strip()


def _md_cell(value: Any) -> str:
    return str(value if value is not None else '').replace('|', '\\|').replace('\n', '<br>')


def _verdict_line(diff: Optional[DiffResult]) -> str:
    if diff is None:
        return 'No comparison was run.'
    return f'{diff.verdict}: {VERDICT_TEXT[diff.verdict]}'


def critical_rows(diff: DiffResult) -> List[DiffRow]:
    rows = {row.key: row for row in diff.rows}
    out = []
    for key, label in CRITICAL_LABELS.items():
        row = rows.get(key)
        if row is None:
            row = DiffRow(key=key, name=label, application='', mark='?', status='not compared',
                          details=['Not in the baseline or the profile'])
        out.append(row)
    return out


def _detail_text(row: DiffRow) -> str:
    return '; '.join(row.details)


def change_label(row: DiffRow) -> str:
    """Plain-language mark of how the readout differs from the test profile."""
    if row.mark == '■':
        return f'Secret: {row.status}' if row.status else CHANGE_LABELS['■']
    if row.mark == '≠' and row.details:
        return f'Differs: {"; ".join(row.details[:2])}'
    return CHANGE_LABELS.get(row.mark, row.status or row.mark)


def summary_pairs(report: Report) -> List[Tuple[str, str]]:
    diff, profile = report.diff, report.profile
    pairs = [('Report', report.title), ('Generated', report.generated),
             (READOUT_LABEL, profile.label), ('Source type', profile.source_type)]
    if profile.interface:
        pairs.append(('Interface', profile.interface))
    if profile.coverage:
        pairs.append(('Scan depth', profile.coverage.get('depth_label', profile.coverage.get('depth', ''))))
    if profile.package:
        pairs.append(('Package decoder', str(profile.package.get('decoder', ''))))
        variant = profile.package.get('variant') or {}
        if variant:
            pairs.append(('Package variant', variant.get('name', '')))
    if diff is not None:
        pairs += [(TEST_PROFILE_LABEL, diff.baseline_label),
                  ('Test profile lists every file', 'yes' if diff.baseline_complete else 'no (partial)'),
                  ('Compared', f'{TEST_PROFILE_LABEL} ↔ {READOUT_LABEL}'),
                  ('Verdict', diff.verdict),
                  ('Result', VERDICT_SUMMARY_LABELS.get(diff.verdict, diff.verdict)),
                  ('Meaning', VERDICT_TEXT[diff.verdict]),
                  ('Summary', diff.summary_text()),
                  ('Difference rows (≠ / − / + / secret mismatch)', str(len(diff.differences())))]
        for item in diff.summary():
            mark = item['mark']
            pairs.append((f"{mark} {item['label']} — {CHANGE_LABELS.get(mark, MARKS[mark])}",
                          str(item['count'])))
        for mark, count in diff.counts().items():
            if count and mark not in SUMMARY_LABELS:
                pairs.append((f'{mark} {CHANGE_LABELS.get(mark, MARKS[mark])}', str(count)))
    pairs.append(('Files in readout', str(len([r for r in profile.file_records if r.get('read_status') != 'missing']))))
    return pairs


# --------------------------------------------------------------------------- markdown

def to_markdown(report: Report) -> str:
    diff = report.diff
    out: List[str] = [f'# {report.title}', '', f'Generated {report.generated} by {APP_NAME}.', '']
    out += ['## Verdict', '', f'**{_verdict_line(diff)}**', '']
    if diff is not None:
        out += [f'- {reason}' for reason in diff.reasons] + ['']
    out += ['## Summary', '', '| Item | Value |', '|---|---|']
    out += [f'| {_md_cell(k)} | {_md_cell(v)} |' for k, v in summary_pairs(report)] + ['']
    if diff is not None:
        out += ['## Result summary', '', '| Mark | Result | Count | Meaning |', '|---|---|---|---|']
        out += [f"| {item['mark']} | {item['label']} | {item['count']} | {_md_cell(item['meaning'])} |"
                for item in diff.summary()] + ['']
        if diff.variant_fit:
            out += ['## Baseline fit', '',
                    '| Baseline | Differences | Same | Verdict | Fit |', '|---|---|---|---|---|']
            out += [f"| {_md_cell(item['baseline'])} | {item['differences']} | {item['same']} | {item['verdict']} | "
                    f"{_md_cell(item.get('fit_label') or ('best fit' if item['best'] else ''))} |"
                    for item in diff.variant_fit] + ['']
        out += ['## Critical TS.48 files', '', '| Mark | File | Path | Status | Details |', '|---|---|---|---|---|']
        out += [f'| {row.mark} | {_md_cell(CRITICAL_LABELS.get(row.key, row.name))} | `{row.key}` | {row.status} | '
                f'{_md_cell(_detail_text(row))} |' for row in critical_rows(diff)] + ['']
        out += ['## Applications', '',
                f'| Mark | Application | {TEST_PROFILE_LABEL} AID | {READOUT_LABEL} AID | In EF_DIR | Channel | Status |',
                '|---|---|---|---|---|---|---|']
        out += [f"| {app['mark']} | {app['application']} | {app['expected_aid']} | {app['actual_aid']} | "
                f"{_md_cell(app.get('in_ef_dir'))} | {_md_cell(app.get('channel'))} | {app['status']} |"
                for app in diff.applications] + ['']
        checks = (diff.rule_checks or {}).get('application_checks') or {}
        issues = [f"- {name}: {issue}" for name, check in checks.items() for issue in check.get('issues') or []]
        if issues:
            out += ['### Application issues', ''] + issues + ['']
        differences = diff.differences()
        out += ['## Differences — test profile vs readout', '']
        out += [f'Each row marks where the **{READOUT_LABEL.lower()}** differs from the **{TEST_PROFILE_LABEL.lower()}**.', '']
        if not differences:
            out += ['No differences.', '']
        else:
            out += ['Differing bytes are in **bold**.', '',
                    f'| Mark | Difference | Path | Name | {TEST_PROFILE_LABEL} | {READOUT_LABEL} | Details |',
                    '|---|---|---|---|---|---|---|']
            for row in differences:
                expected = _md_cell(row.expected)
                actual = _md_cell(row.actual)
                exp_hex, act_hex = excerpt(row, 'expected'), excerpt(row, 'actual')
                if exp_hex or act_hex:
                    expected += f'<br>{_markdown_hex(exp_hex)}'
                    actual += f'<br>{_markdown_hex(act_hex)}'
                out.append(
                    f'| {row.mark} | {_md_cell(change_label(row))} | `{row.key}` | {_md_cell(row.name)} | '
                    f'{expected} | {actual} | {_md_cell(_detail_text(row))} |')
            out.append('')
        if diff.secrets:
            out += ['## Secret profile elements', '', 'Values are never shown.', '', '| Mark | Element | Result |', '|---|---|---|']
            out += [f"| ■ | {item['element']} | {item['status']} |" for item in diff.secrets] + ['']
        all_label = 'Differences only' if report.differences_only else 'All files (test profile vs readout)'
        rows = report.comparison_rows()
        out += [f'## {all_label}', '',
                f'| Mark | Difference | Path | Name | {TEST_PROFILE_LABEL} | {READOUT_LABEL} | Status | Details |',
                '|---|---|---|---|---|---|---|---|']
        out += [f'| {row.mark} | {_md_cell(change_label(row))} | `{row.key}` | {_md_cell(row.name)} | '
                f'{_md_cell(row.expected)} | {_md_cell(row.actual)} | {row.status} | {_md_cell(_detail_text(row))} |'
                for row in rows] + ['']
        out += ['## Legend', '', '| Mark | Meaning (test profile vs readout) |', '|---|---|']
        out += [f'| {mark} | {CHANGE_LABELS.get(mark, meaning)} |' for mark, meaning in MARKS.items()] + ['']
    euicc = report.euicc
    if euicc:
        out += ['## eUICC information', '', '| Field | Value |', '|---|---|']
        out += [f'| {_md_cell(k)} | {_md_cell(v)} |' for k, v in euicc] + ['']
    out += ['## File inventory', '', '| Path | Name | Structure | Size | Status | SW | Content |', '|---|---|---|---|---|---|---|']
    out += [f"| `{r['Path']}` | {_md_cell(r['Name'])} | {r['Structure']} | {r['Size']} | {r['Status']} | {r['SW']} | "
            f"{_md_cell(r['Content'])} |" for r in report.inventory] + ['']
    notes = list(report.profile.warnings) + (diff.notes if diff else [])
    if notes or report.profile.errors:
        out += ['## Notes', ''] + [f'- {note}' for note in report.profile.errors + notes] + ['']
    return '\n'.join(out)


# --------------------------------------------------------------------------- json / csv

def to_json(report: Report) -> Dict[str, Any]:
    comparison = report.diff.to_dict() if report.diff else None
    if comparison is not None:
        comparison = dict(comparison)
        comparison['sides'] = {
            'test_profile': comparison.get('baseline'),
            'readout_profile': comparison.get('profile'),
            'test_profile_label': TEST_PROFILE_LABEL,
            'readout_label': READOUT_LABEL,
        }
        comparison['difference_rows'] = [row.to_dict() for row in report.diff.differences()]
        for row in comparison['difference_rows']:
            match = next((item for item in report.diff.rows if item.key == row['key']), None)
            if match:
                row['difference'] = change_label(match)
        if report.differences_only:
            comparison['rows'] = [row.to_dict() for row in report.comparison_rows()]
            for row in comparison['rows']:
                match = next((item for item in report.diff.rows if item.key == row['key']), None)
                if match:
                    row['difference'] = change_label(match)
            comparison['differences_only'] = True
        else:
            for row in comparison['rows']:
                match = next((item for item in report.diff.rows if item.key == row['key']), None)
                if match:
                    row['difference'] = change_label(match)
    return {
        'app': APP_NAME,
        'generated': report.generated,
        'title': report.title,
        'differences_only': report.differences_only,
        'sides': {
            'test_profile_label': TEST_PROFILE_LABEL,
            'readout_label': READOUT_LABEL,
        },
        'comparison': comparison,
        'profile': serialize_profile(report.profile),
    }


def _write_csv(path: Path, header: List[str], rows: List[List[Any]]) -> None:
    with open(path, 'w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def write_csv(report: Report, path: Path) -> List[Path]:
    written = []
    if report.diff is not None:
        _write_csv(path, ['Mark', 'Difference', 'Path', 'Name', 'Application',
                          TEST_PROFILE_LABEL, READOUT_LABEL, 'Status', 'Critical',
                          f'{TEST_PROFILE_LABEL} bytes', f'{READOUT_LABEL} bytes', 'Details'],
                   [[row.mark, change_label(row), row.key, row.name, row.application, row.expected, row.actual,
                     row.status, 'yes' if row.critical else '', _plain(excerpt(row, 'expected')),
                     _plain(excerpt(row, 'actual')), _detail_text(row)] for row in report.comparison_rows()])
        written.append(path)
        diffs_path = path.with_name(path.stem + '_differences.csv')
        _write_csv(diffs_path, ['Mark', 'Difference', 'Path', 'Name',
                                TEST_PROFILE_LABEL, READOUT_LABEL,
                                f'{TEST_PROFILE_LABEL} bytes', f'{READOUT_LABEL} bytes', 'Details'],
                   [[row.mark, change_label(row), row.key, row.name, row.expected, row.actual,
                     _plain(excerpt(row, 'expected')), _plain(excerpt(row, 'actual')), _detail_text(row)]
                    for row in report.diff.differences()])
        written.append(diffs_path)
        summary = path.with_name(path.stem + '_summary.csv')
        _write_csv(summary, ['Item', 'Value'], [list(pair) for pair in summary_pairs(report)])
        written.append(summary)
        inventory = path.with_name(path.stem + '_inventory.csv')
    else:
        inventory = path
    rows = report.inventory
    header = list(rows[0].keys()) if rows else ['Path']
    _write_csv(inventory, header, [[row[key] for key in header] for row in rows])
    written.append(inventory)
    return written


# --------------------------------------------------------------------------- excel

def write_xlsx(report: Report, path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from openpyxl.styles import Alignment, Font, PatternFill

    red = InlineFont(color='FFC00000', b=True)
    fills = {'≠': 'FFFDE2E1', '−': 'FFFDE2E1', '+': 'FFFFF2CC', '=': 'FFE2F0D9', '?': 'FFEDEDED',
             '🔒': 'FFDDEBF7', '■': 'FFEDEDED', '·': 'FFFFFFFF'}
    bold = Font(bold=True)
    wb = Workbook()

    def sheet(title, header, rows, widths=None):
        ws = wb.create_sheet(title)
        ws.append(header)
        for cell in ws[1]:
            cell.font = bold
        for row in rows:
            ws.append(row)
        for index, width in enumerate(widths or [], 1):
            ws.column_dimensions[chr(64 + index)].width = width
        ws.freeze_panes = 'A2'
        return ws

    ws = wb.active
    ws.title = 'Summary'
    ws.append(['Item', 'Value'])
    ws['A1'].font = ws['B1'].font = bold
    for key, value in summary_pairs(report):
        ws.append([key, value])
    if report.diff:
        ws.append([])
        ws.append(['Reasons', ''])
        for reason in report.diff.reasons:
            ws.append(['', reason])
    ws.column_dimensions['A'].width = 42
    ws.column_dimensions['B'].width = 90

    def rich(segments):
        if not segments:
            return ''
        parts = [TextBlock(red, text) if flag else text for text, flag in segments]
        return CellRichText(*parts)

    if report.diff is not None:
        diff = report.diff
        ws = sheet('Differences',
                   ['Mark', 'Difference', 'Path', 'Name', TEST_PROFILE_LABEL, READOUT_LABEL,
                    f'{TEST_PROFILE_LABEL} bytes', f'{READOUT_LABEL} bytes', 'Details'],
                   [], [7, 36, 26, 22, 28, 28, 48, 48, 70])
        for row in diff.differences():
            ws.append([row.mark, change_label(row), row.key, row.name, row.expected, row.actual,
                       rich(excerpt(row, 'expected')), rich(excerpt(row, 'actual')), _detail_text(row)])
            ws.cell(ws.max_row, 1).fill = PatternFill('solid', fgColor=fills.get(row.mark, 'FFFFFFFF'))
        all_title = 'Differences only' if report.differences_only else 'All files'
        ws = sheet(all_title,
                   ['Mark', 'Difference', 'Path', 'Name', 'Application', TEST_PROFILE_LABEL, READOUT_LABEL,
                    'Status', 'Critical', 'Details'],
                   [], [7, 36, 26, 22, 12, 28, 28, 18, 9, 70])
        for row in report.comparison_rows():
            ws.append([row.mark, change_label(row), row.key, row.name, row.application, row.expected, row.actual,
                       row.status, 'yes' if row.critical else '', _detail_text(row)])
            ws.cell(ws.max_row, 1).fill = PatternFill('solid', fgColor=fills.get(row.mark, 'FFFFFFFF'))
        sheet('Critical files', ['Mark', 'Difference', 'File', 'Path', 'Status', 'Details'],
              [[row.mark, change_label(row), CRITICAL_LABELS.get(row.key, row.name), row.key, row.status, _detail_text(row)]
               for row in critical_rows(diff)], [7, 36, 14, 22, 18, 70])
        sheet('Applications',
              ['Mark', 'Application', f'{TEST_PROFILE_LABEL} AID', f'{READOUT_LABEL} AID',
               'In EF_DIR', 'Selected', 'Channel', 'Status'],
              [[app['mark'], app['application'], app['expected_aid'], app['actual_aid'], str(app.get('in_ef_dir')),
                str(app.get('selected')), str(app.get('channel')), app['status']] for app in diff.applications],
              [7, 12, 36, 36, 10, 10, 9, 20])
        if diff.summary():
            sheet('Result summary', ['Mark', 'Result', 'Count', 'Meaning'],
                  [[item['mark'], item['label'], item['count'], item['meaning']] for item in diff.summary()],
                  [8, 18, 10, 50])
        if diff.variant_fit:
            sheet('Baseline fit', ['Test profile variant', 'Differences', 'Same', 'Verdict', 'Fit'],
                  [[item['baseline'], item['differences'], item['same'], item['verdict'],
                    item.get('fit_label') or ('best fit' if item['best'] else '')]
                   for item in diff.variant_fit], [50, 12, 8, 22, 18])
        if diff.secrets:
            sheet('Secrets', ['Mark', 'Element', 'Result'], [['■', item['element'], item['status']] for item in diff.secrets],
                  [7, 30, 16])
        sheet('Legend', ['Mark', 'Meaning (test profile vs readout)'],
              [[mark, CHANGE_LABELS.get(mark, meaning)] for mark, meaning in MARKS.items()], [7, 60])
    if report.euicc:
        sheet('eUICC', ['Field', 'Value'], [list(pair) for pair in report.euicc], [36, 100])
    rows = report.inventory
    if rows:
        header = list(rows[0].keys())
        sheet('Inventory', header, [[row[key] for key in header] for row in rows], [26, 22, 8, 12, 14, 12, 9, 8, 14, 7, 70])
    for worksheet in wb.worksheets:
        for row in worksheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical='top', wrap_text=True)
    wb.save(path)


# --------------------------------------------------------------------------- word

def write_docx(report: Report, path: Path) -> None:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Pt, RGBColor

    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = section.page_height, section.page_width
    style = doc.styles['Normal']
    style.font.name = 'Calibri'
    style.font.size = Pt(9)
    red = RGBColor(0xC0, 0x00, 0x00)

    def table(header, rows):
        tbl = doc.add_table(rows=1, cols=len(header))
        tbl.style = 'Light Grid Accent 1'
        for index, text in enumerate(header):
            tbl.rows[0].cells[index].text = text
        for row in rows:
            cells = tbl.add_row().cells
            for index, value in enumerate(row):
                if isinstance(value, list):
                    paragraph = cells[index].paragraphs[0]
                    for text, flag in value:
                        run = paragraph.add_run(text)
                        run.font.name = 'Consolas'
                        if flag:
                            run.font.color.rgb = red
                            run.bold = True
                else:
                    cells[index].text = str(value if value is not None else '')
        return tbl

    doc.add_heading(report.title, 0)
    doc.add_paragraph(f'Generated {report.generated} by {APP_NAME}.')
    doc.add_heading('Verdict', 1)
    para = doc.add_paragraph()
    run = para.add_run(_verdict_line(report.diff))
    run.bold = True
    if report.diff:
        for reason in report.diff.reasons:
            doc.add_paragraph(reason, style='List Bullet')
    doc.add_heading('Summary', 1)
    table(['Item', 'Value'], summary_pairs(report))
    diff = report.diff
    if diff is not None:
        if diff.summary():
            doc.add_heading('Result summary', 1)
            table(['Mark', 'Result', 'Count', 'Meaning'],
                  [[i['mark'], i['label'], i['count'], i['meaning']] for i in diff.summary()])
        if diff.variant_fit:
            doc.add_heading('Baseline fit', 1)
            table(['Baseline', 'Differences', 'Same', 'Verdict', 'Fit'],
                  [[i['baseline'], i['differences'], i['same'], i['verdict'],
                    i.get('fit_label') or ('best fit' if i['best'] else '')] for i in diff.variant_fit])
        doc.add_heading('Critical TS.48 files', 1)
        table(['Mark', 'File', 'Path', 'Status', 'Details'],
              [[r.mark, CRITICAL_LABELS.get(r.key, r.name), r.key, r.status, _detail_text(r)] for r in critical_rows(diff)])
        doc.add_heading('Applications', 1)
        table(['Mark', 'Application', f'{TEST_PROFILE_LABEL} AID', f'{READOUT_LABEL} AID', 'In EF_DIR', 'Channel', 'Status'],
              [[a['mark'], a['application'], a['expected_aid'], a['actual_aid'], a.get('in_ef_dir'), a.get('channel'), a['status']]
               for a in diff.applications])
        doc.add_heading('Differences — test profile vs readout', 1)
        doc.add_paragraph(
            f'Each row marks where the {READOUT_LABEL.lower()} differs from the {TEST_PROFILE_LABEL.lower()}.')
        differences = diff.differences()
        if differences:
            doc.add_paragraph('Differing bytes are shown in red.')
            table(['Mark', 'Difference', 'Path', 'Name', TEST_PROFILE_LABEL, READOUT_LABEL, 'Details'],
                  [[r.mark, change_label(r), r.key, r.name, [(r.expected + '\n', False)] + excerpt(r, 'expected'),
                    [(r.actual + '\n', False)] + excerpt(r, 'actual'), _detail_text(r)] for r in differences])
        else:
            doc.add_paragraph('No differences.')
        if diff.secrets:
            doc.add_heading('Secret profile elements', 1)
            table(['Mark', 'Element', 'Result'], [['■', s['element'], s['status']] for s in diff.secrets])
        doc.add_heading('Differences only' if report.differences_only else 'All files (test profile vs readout)', 1)
        table(['Mark', 'Difference', 'Path', 'Name', TEST_PROFILE_LABEL, READOUT_LABEL, 'Status', 'Details'],
              [[r.mark, change_label(r), r.key, r.name, r.expected, r.actual, r.status, _detail_text(r)]
               for r in report.comparison_rows()])
        doc.add_heading('Legend', 1)
        table(['Mark', 'Meaning (test profile vs readout)'],
              [[mark, CHANGE_LABELS.get(mark, meaning)] for mark, meaning in MARKS.items()])
    if report.euicc:
        doc.add_heading('eUICC information', 1)
        table(['Field', 'Value'], report.euicc)
    doc.add_heading('File inventory', 1)
    rows = report.inventory
    table(['Path', 'Name', 'Structure', 'Size', 'Status', 'SW', 'Content'],
          [[r['Path'], r['Name'], r['Structure'], r['Size'], r['Status'], r['SW'], r['Content']] for r in rows])
    notes = report.profile.errors + report.profile.warnings + (diff.notes if diff else [])
    if notes:
        doc.add_heading('Notes', 1)
        for note in notes:
            doc.add_paragraph(note, style='List Bullet')
    doc.save(path)


# --------------------------------------------------------------------------- powerpoint

def write_pptx(report: Report, path: Path) -> None:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    red = RGBColor(0xC0, 0x00, 0x00)
    verdict_colors = {'MATCH': RGBColor(0x2E, 0x7D, 0x32), 'DIFFERS': red,
                      'INCOMPLETE EVIDENCE': RGBColor(0xB2, 0x6A, 0x00)}

    def title_slide(title, subtitle):
        slide = prs.slides.add_slide(prs.slide_layouts[0])
        slide.shapes.title.text = title
        slide.placeholders[1].text = subtitle
        return slide

    def content_slide(title):
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        slide.shapes.title.text = title
        slide.shapes.title.text_frame.paragraphs[0].font.size = Pt(28)
        return slide

    def add_table(slide, header, rows, top=1.4, widths=None, font=11):
        height = Inches(0.3) * (len(rows) + 1)
        shape = slide.shapes.add_table(len(rows) + 1, len(header), Inches(0.4), Inches(top), Inches(12.5), height)
        tbl = shape.table
        for index, width in enumerate(widths or []):
            tbl.columns[index].width = Inches(width)
        for col, text in enumerate(header):
            tbl.cell(0, col).text = text
            tbl.cell(0, col).text_frame.paragraphs[0].font.size = Pt(font)
        for r, row in enumerate(rows, 1):
            for col, value in enumerate(row):
                frame = tbl.cell(r, col).text_frame
                paragraph = frame.paragraphs[0]
                if isinstance(value, list):
                    for text, flag in value:
                        run = paragraph.add_run()
                        run.text = text
                        run.font.size = Pt(font - 1)
                        run.font.name = 'Consolas'
                        if flag:
                            run.font.color.rgb = red
                            run.font.bold = True
                else:
                    paragraph.text = str(value if value is not None else '')
                    paragraph.font.size = Pt(font)
        return tbl

    diff = report.diff
    title_slide(report.title, f'{report.profile.label}\n{report.generated}')

    slide = content_slide('Verdict')
    box = slide.shapes.add_textbox(Inches(0.5), Inches(1.4), Inches(12.3), Inches(1.4)).text_frame
    box.word_wrap = True
    box.text = (f"{VERDICT_SUMMARY_LABELS.get(diff.verdict, diff.verdict)} · {diff.verdict}"
                if diff else 'No comparison')
    box.paragraphs[0].font.size = Pt(32)
    box.paragraphs[0].font.bold = True
    if diff:
        box.paragraphs[0].font.color.rgb = verdict_colors[diff.verdict]
        for line in [VERDICT_TEXT[diff.verdict],
                     diff.summary_text(),
                     f'{TEST_PROFILE_LABEL}: {diff.baseline_label}',
                     f'{READOUT_LABEL}: {diff.profile_label}'] + diff.reasons[:4]:
            paragraph = box.add_paragraph()
            paragraph.text = line
            paragraph.font.size = Pt(15)
        add_table(slide, ['Mark', 'Result', 'Meaning (test vs readout)', 'Files'],
                  [[item['mark'], item['label'], CHANGE_LABELS.get(item['mark'], item['meaning']), item['count']]
                   for item in diff.summary()],
                  top=4.0, widths=[1.0, 1.6, 8.0, 1.8], font=12)

    if diff:
        slide = content_slide('Critical TS.48 files')
        add_table(slide, ['Mark', 'Difference', 'File', 'Path', 'Status'],
                  [[r.mark, change_label(r)[:40], CRITICAL_LABELS.get(r.key, r.name), r.key, r.status]
                   for r in critical_rows(diff)],
                  widths=[0.7, 3.2, 1.4, 2.4, 4.8])
        slide = content_slide('Applications (USIM, ISIM, CSIM)')
        add_table(slide, ['Mark', 'Application', f'{READOUT_LABEL} AID', 'In EF_DIR', 'Channel', 'Status'],
                  [[a['mark'], a['application'], a['actual_aid'], a.get('in_ef_dir'), a.get('channel'), a['status']]
                   for a in diff.applications], widths=[0.8, 1.6, 4.6, 1.4, 1.2, 2.9])
        checks = (diff.rule_checks or {}).get('application_checks') or {}
        issues = [f"{name}: {issue}" for name, check in checks.items() for issue in check.get('issues') or []]
        if issues:
            box = slide.shapes.add_textbox(Inches(0.5), Inches(5.2), Inches(12.3), Inches(2)).text_frame
            box.word_wrap = True
            box.text = issues[0]
            for issue in issues[1:6]:
                box.add_paragraph().text = issue
        differences = diff.differences()
        for page, start in enumerate(range(0, min(len(differences), 36), 12), 1):
            slide = content_slide(
                f'Test vs readout differences ({page})' if len(differences) > 12 else 'Test vs readout differences')
            add_table(slide, ['Mark', 'Difference', 'Path', TEST_PROFILE_LABEL, READOUT_LABEL],
                      [[r.mark, change_label(r)[:48], r.key,
                        [(r.expected + '  ', False)] + excerpt(r, 'expected', 12),
                        [(r.actual + '  ', False)] + excerpt(r, 'actual', 12)]
                       for r in differences[start:start + 12]], widths=[0.7, 3.0, 2.4, 3.2, 3.2], font=10)
        if not differences:
            slide = content_slide('Differences — test profile vs readout')
            slide.shapes.add_textbox(Inches(0.5), Inches(1.6), Inches(12), Inches(1)).text_frame.text = (
                'No differences found between the test profile and the readout.')
    if report.euicc:
        slide = content_slide('eUICC information')
        add_table(slide, ['Field', 'Value'], [[k, v[:140]] for k, v in report.euicc[:16]], widths=[3.5, 9.0], font=10)
    prs.save(path)


# --------------------------------------------------------------------------- dispatch

def _secret_needles(profile: ProfileData) -> List[str]:
    needles = []
    for record in profile.file_records:
        if not (record.get('sensitive') or is_sensitive_key(record.get('key', ''))):
            continue
        content = (record.get('content_hex') or ''.join(record.get('records_hex') or [])).upper()
        for chunk in re.findall(r'[0-9A-F]{8,}', content):
            for start in range(0, len(chunk) - 15, 2):
                piece = chunk[start:start + 16]
                if len(set(piece)) >= 6:
                    needles.append(piece)
    return needles


def _text_of(path: Path) -> str:
    if path.suffix.lower() in ('.xlsx', '.docx', '.pptx'):
        with zipfile.ZipFile(path) as archive:
            parts = [archive.read(name).decode('utf-8', errors='ignore') for name in archive.namelist()
                     if name.endswith('.xml')]
        text = ' '.join(parts)
        return re.sub(r'<[^>]+>', '', text)
    return path.read_text(encoding='utf-8-sig', errors='ignore')


def check_no_secrets(report: Report, paths: List[Path]) -> None:
    needles = set(_secret_needles(report.profile))
    if not needles:
        return
    for path in paths:
        flat = re.sub(r'[\s*`]', '', _text_of(path)).upper()
        if any(needle in flat for needle in needles):
            for item in paths:
                item.unlink(missing_ok=True)
            raise SecretLeakError(f'Export stopped: {path.name} would have contained secret file content.')


def export(report: Report, path: str, fmt: Optional[str] = None) -> List[Path]:
    """Write ``report`` in ``fmt`` (from the file suffix when omitted). Returns written files."""
    target = Path(path)
    fmt = (fmt or target.suffix.lstrip('.')).lower()
    if fmt not in FORMATS:
        raise ValueError(f'Unknown export format: {fmt}. Choose one of {", ".join(FORMATS)}')
    if target.suffix.lower() != f'.{fmt}':
        target = target.with_suffix(f'.{fmt}')
    target.parent.mkdir(parents=True, exist_ok=True)
    if fmt == 'md':
        target.write_text(to_markdown(report), encoding='utf-8')
        written = [target]
    elif fmt == 'json':
        target.write_text(json.dumps(to_json(report), indent=2, ensure_ascii=False, default=str), encoding='utf-8')
        written = [target]
    elif fmt == 'csv':
        written = write_csv(report, target)
    elif fmt == 'xlsx':
        write_xlsx(report, target)
        written = [target]
    elif fmt == 'docx':
        write_docx(report, target)
        written = [target]
    else:
        write_pptx(report, target)
        written = [target]
    check_no_secrets(report, written)
    return written


__all__ = ['FORMATS', 'Report', 'export', 'to_markdown', 'to_json', 'excerpt', 'SecretLeakError', 'critical_rows',
           'TEST_PROFILE_LABEL', 'READOUT_LABEL', 'CHANGE_LABELS', 'change_label', 'summary_pairs']
