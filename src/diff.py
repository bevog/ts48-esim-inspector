"""
File-by-file difference between a baseline and a profile, with difference marks.

Marks (see the user manual, section 7.5):

=   same as the baseline
≠   present, but structure, size or content differs
−   in the baseline, missing in the profile
+   in the profile, not in the baseline (only when the baseline lists every file)
·   in the profile, not covered by a partial baseline (for example the TS.48 summary)
?   in the baseline, but the scan did not look there (catalog scan); not evidence either way
🔒  present, but not readable (access denied)
■   secret field: only match / mismatch / not provided is reported
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

try:
    from .profile_reader import ProfileData
    from .uicc_names import is_sensitive_key
except ImportError:
    from profile_reader import ProfileData
    from uicc_names import is_sensitive_key

MARKS = {
    '=': 'Same as the baseline',
    '≠': 'Present, but structure, size or content differs',
    '−': 'In the baseline, missing in the profile',
    '+': 'In the profile, not in the baseline',
    '·': 'In the profile, not covered by the partial baseline',
    '?': 'In the baseline, not scanned (use full discovery)',
    '🔒': 'Present, but not readable (access denied)',
    '■': 'Secret field: only match / mismatch / not provided is shown',
}

# Short result-summary labels used in the banner, chips, and exports.
SUMMARY_LABELS = {
    '=': 'Passed',
    '≠': 'Not fit',
    '−': 'Missing',
    '+': 'Extra',
    '·': 'Outside baseline',
    '?': 'Not scanned',
    '🔒': 'Not readable',
    '■': 'Secrets',
}

VERDICT_MATCH = 'MATCH'
VERDICT_DIFFERS = 'DIFFERS'
VERDICT_INCOMPLETE = 'INCOMPLETE EVIDENCE'

VERDICT_TEXT = {
    VERDICT_MATCH: 'The profile matches the baseline for every file compared.',
    VERDICT_DIFFERS: 'The profile differs from the baseline.',
    VERDICT_INCOMPLETE: 'No difference was found, but the evidence is incomplete, so a match cannot be claimed.',
}

VERDICT_SUMMARY_LABELS = {
    VERDICT_MATCH: 'Passed',
    VERDICT_DIFFERS: 'Not fit',
    VERDICT_INCOMPLETE: 'Incomplete',
    'ERROR': 'Error',
}

CRITICAL_KEYS = {'ADF.USIM/6F3E', 'ADF.USIM/6F3F', 'ADF.USIM/6FC5', 'ADF.USIM/6FC6', 'MF/2F00', 'ADF.ISIM'}


@dataclass
class DiffRow:
    key: str
    name: str
    application: str
    mark: str
    status: str
    expected: str = ''
    actual: str = ''
    details: List[str] = field(default_factory=list)
    critical: bool = False
    sensitive: bool = False
    expected_hex: str = ''
    actual_hex: str = ''
    diff_bytes: List[int] = field(default_factory=list)
    diff_records: List[int] = field(default_factory=list)
    record_size: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            'key': self.key, 'name': self.name, 'application': self.application, 'mark': self.mark,
            'status': self.status, 'expected': self.expected, 'actual': self.actual,
            'details': list(self.details), 'critical': self.critical, 'sensitive': self.sensitive,
            'expected_hex': self.expected_hex, 'actual_hex': self.actual_hex,
            'diff_bytes': list(self.diff_bytes), 'diff_records': list(self.diff_records),
            'record_size': self.record_size,
        }


@dataclass
class DiffResult:
    baseline_label: str
    profile_label: str
    rows: List[DiffRow] = field(default_factory=list)
    applications: List[Dict[str, Any]] = field(default_factory=list)
    secrets: List[Dict[str, str]] = field(default_factory=list)
    rule_checks: Dict[str, Any] = field(default_factory=dict)
    verdict: str = VERDICT_INCOMPLETE
    reasons: List[str] = field(default_factory=list)
    baseline_complete: bool = False
    variant_fit: List[Dict[str, Any]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    profile_info: Dict[str, Any] = field(default_factory=dict)

    def counts(self) -> Dict[str, int]:
        out = {mark: 0 for mark in MARKS}
        for row in self.rows:
            out[row.mark] = out.get(row.mark, 0) + 1
        return out

    def summary(self) -> List[Dict[str, Any]]:
        """Ordered result summary: Passed / Not fit / Missing / Extra / … with counts."""
        counts = self.counts()
        items = []
        for mark, label in SUMMARY_LABELS.items():
            count = counts.get(mark, 0)
            if not count:
                continue
            items.append({
                'mark': mark,
                'label': label,
                'count': count,
                'meaning': MARKS.get(mark, ''),
            })
        return items

    def summary_text(self) -> str:
        parts = [f"{item['label']} {item['count']}" for item in self.summary()]
        verdict_label = VERDICT_SUMMARY_LABELS.get(self.verdict, self.verdict)
        head = f'{verdict_label} ({self.verdict})'
        return head if not parts else f"{head} — {', '.join(parts)}"

    def differences(self) -> List[DiffRow]:
        return [row for row in self.rows if row.mark in ('≠', '−', '+')
                or (row.mark == '■' and row.status == 'secret mismatch')]

    def to_dict(self) -> Dict[str, Any]:
        variant_fit = []
        for item in self.variant_fit:
            entry = dict(item)
            entry['fit_label'] = VERDICT_SUMMARY_LABELS.get(
                entry.get('verdict'), entry.get('verdict') or '')
            if entry.get('best'):
                entry['fit_label'] = f"Best fit — {entry['fit_label']}"
            elif entry.get('verdict') == VERDICT_DIFFERS:
                entry['fit_label'] = 'Not fit'
            variant_fit.append(entry)
        return {
            'baseline': self.baseline_label, 'profile': self.profile_label, 'verdict': self.verdict,
            'verdict_text': VERDICT_TEXT[self.verdict],
            'verdict_label': VERDICT_SUMMARY_LABELS.get(self.verdict, self.verdict),
            'reasons': list(self.reasons),
            'baseline_complete': self.baseline_complete, 'counts': self.counts(),
            'summary': self.summary(), 'summary_text': self.summary_text(),
            'marks': MARKS, 'summary_labels': SUMMARY_LABELS,
            'rows': [row.to_dict() for row in self.rows],
            'applications': self.applications, 'secrets': self.secrets,
            'rule_checks': self.rule_checks, 'variant_fit': variant_fit, 'notes': self.notes,
            'profile_info': self.profile_info,
        }


# --------------------------------------------------------------------------- helpers

def _present(record: Optional[Dict[str, Any]]) -> bool:
    return bool(record) and record.get('read_status') != 'missing'


def _describe(record: Dict[str, Any]) -> str:
    structure = record.get('structure') or record.get('type') or ''
    if structure == 'df':
        return record.get('type') or 'DF'
    if structure in ('linear_fixed', 'cyclic'):
        return f"{structure}, {record.get('num_records') or '?'} x {record.get('record_size') or '?'} B"
    if record.get('length') not in (None, ''):
        return f"{structure}, {record.get('length')} B"
    return structure


def _content(record: Dict[str, Any]) -> str:
    content = record.get('content_hex') or ''
    if not content and record.get('records_hex'):
        content = ''.join(record['records_hex'])
    return content.upper() if content != '[REDACTED]' else ''


def _digest(record: Dict[str, Any]) -> str:
    import hashlib
    if record.get('content_sha256'):
        return record['content_sha256'].lower()
    content = _content(record)
    return hashlib.sha256(bytes.fromhex(content)).hexdigest() if content else ''


def byte_diff(expected_hex: str, actual_hex: str) -> List[int]:
    """Byte offsets that differ, including bytes present on one side only."""
    expected = bytes.fromhex(expected_hex) if expected_hex else b''
    actual = bytes.fromhex(actual_hex) if actual_hex else b''
    longest = max(len(expected), len(actual))
    return [index for index in range(longest)
            if index >= len(expected) or index >= len(actual) or expected[index] != actual[index]]


def hex_segments(hex_text: str, diff_bytes: List[int]) -> List[Tuple[str, bool]]:
    """Split spaced hex into (text, differs) runs for highlighting in exports."""
    data = bytes.fromhex(hex_text) if hex_text else b''
    marked = set(diff_bytes)
    segments: List[Tuple[str, bool]] = []
    for index, byte in enumerate(data):
        text = f'{byte:02X}'
        flag = index in marked
        if segments and segments[-1][1] == flag:
            segments[-1] = (segments[-1][0] + ' ' + text, flag)
        else:
            if segments:
                segments[-1] = (segments[-1][0] + ' ', segments[-1][1])
            segments.append((text, flag))
    return segments


def _scanned(profile: ProfileData, key: str) -> bool:
    """Whether the profile source looked for ``key`` (complete source or explicit probe)."""
    if profile.complete or key in profile.files:
        return True
    return not str(profile.source_type).startswith(('card', 'pcsc', 'at', 'spi', 'i2c', 'i3c', 'simulated'))


# --------------------------------------------------------------------------- compare

def compare(baseline: ProfileData, profile: ProfileData, baseline_label: Optional[str] = None,
            reference=None) -> DiffResult:
    result = DiffResult(baseline_label=baseline_label or baseline.label, profile_label=profile.label,
                        baseline_complete=bool(baseline.complete))
    keys = sorted(set(baseline.files) | set(profile.files), key=_order)
    for key in keys:
        expected = baseline.files.get(key)
        actual = profile.files.get(key)
        row = _compare_key(key, expected, actual, baseline, profile)
        if row is not None:
            result.rows.append(row)

    result.applications = _compare_applications(baseline, profile)
    result.secrets = _compare_secrets(baseline, profile)
    if reference is not None:
        try:
            from .comparator import compare_profile
        except ImportError:
            from comparator import compare_profile
        result.rule_checks = compare_profile(reference, profile).to_dict()
    result.profile_info = {
        'source_type': profile.source_type, 'interface': profile.interface,
        'complete': profile.complete, 'coverage': profile.coverage, 'package': profile.package,
        'errors': list(profile.errors), 'warnings': list(profile.warnings),
    }
    _decide(result, baseline, profile)
    return result


def _order(key: str):
    root = key.split('/')[0]
    return ({'MF': 0, 'ADF.USIM': 1, 'ADF.ISIM': 2, 'ADF.CSIM': 3}.get(root, 4), key)


def _compare_key(key: str, expected, actual, baseline: ProfileData, profile: ProfileData) -> Optional[DiffRow]:
    source = expected if _present(expected) else actual
    if source is None:
        return None
    name = (expected or {}).get('name') or (actual or {}).get('name') or key
    app = (expected or {}).get('application') or (actual or {}).get('application') or ''
    sensitive = is_sensitive_key(key) or bool((expected or {}).get('sensitive') or (actual or {}).get('sensitive'))
    row = DiffRow(key=key, name=name, application=app, mark='=', status='same',
                  critical=key in CRITICAL_KEYS, sensitive=sensitive)

    if not _present(expected):
        if not _present(actual):
            return None
        row.actual = _describe(actual)
        if baseline.complete:
            row.mark, row.status = '+', 'extra'
            row.details.append('Not in the baseline')
        else:
            row.mark, row.status = '·', 'not in reference'
            row.details.append('The baseline does not list this file; not compared')
        return row

    row.expected = _describe(expected)
    if not _present(actual):
        if actual is None and not _scanned(profile, key):
            row.mark, row.status = '?', 'not scanned'
            row.details.append('Not scanned. Run a full discovery scan to check this file.')
            return row
        row.mark, row.status = '−', 'missing'
        row.actual = 'missing'
        if actual and actual.get('sw'):
            row.details.append(f"SELECT returned {actual['sw']}")
        if set(_content(expected)) == {'F'}:
            row.details.append('The baseline holds this file with all-FF content (present, unassigned). '
                               'A missing file is not an FF match.')
        return row

    row.actual = _describe(actual)
    differences: List[str] = []
    if expected.get('structure') == 'df' or actual.get('structure') == 'df':
        if expected.get('aid') and actual.get('aid') and expected['aid'].upper() != actual['aid'].upper():
            differences.append(f"AID differs: expected {expected['aid']}, got {actual['aid']}")
        if differences:
            row.mark, row.status = '≠', 'differs'
            row.details.extend(differences)
        return row

    exp_structure, act_structure = expected.get('structure'), actual.get('structure')
    if exp_structure and act_structure and exp_structure != 'unknown' and exp_structure != act_structure:
        differences.append(f'Structure differs: expected {exp_structure}, got {act_structure}')
    for field_name, label in (('length', 'Size'), ('record_size', 'Record size'), ('num_records', 'Record count')):
        exp_value, act_value = expected.get(field_name), actual.get(field_name)
        if exp_value not in (None, '') and act_value not in (None, '') and int(exp_value) != int(act_value):
            differences.append(f'{label} differs: expected {exp_value}, got {act_value}')

    if actual.get('read_status') == 'access_denied':
        if sensitive:
            row.mark, row.status = '■', 'secret not provided'
            row.details.append('Secret content: not provided (present, but READ was refused)')
        else:
            row.mark, row.status = '🔒', 'not readable'
            row.details.append('Present, but READ was refused (security status). Content not compared.')
        if differences:
            row.mark, row.status = '≠', 'differs'
            row.details.extend(differences)
        return row

    if exp_structure == 'ber_tlv' or act_structure == 'ber_tlv':
        row.details.append('BER-TLV EF: content not compared')
    elif sensitive:
        exp_digest, act_digest = _digest(expected), _digest(actual)
        if not exp_digest or not act_digest:
            row.mark, row.status = '■', 'secret not provided'
            row.details.append('Secret content: not provided on one side')
        elif exp_digest != act_digest:
            row.mark, row.status = '■', 'secret mismatch'
            row.details.append('Secret content: mismatch (values hidden)')
        else:
            row.mark, row.status = '■', 'secret match'
            row.details.append('Secret content: match (values hidden)')
        if differences:
            row.details.extend(differences)
            row.mark, row.status = '≠', 'differs'
        return row
    else:
        exp_content, act_content = _content(expected), _content(actual)
        if exp_content and act_content:
            offsets = byte_diff(exp_content, act_content)
            if offsets:
                row.expected_hex, row.actual_hex, row.diff_bytes = exp_content, act_content, offsets
                size = int(actual.get('record_size') or expected.get('record_size') or 0)
                row.record_size = size
                if size and act_structure in ('linear_fixed', 'cyclic'):
                    row.diff_records = sorted({offset // size + 1 for offset in offsets})
                    differences.append('Content differs in record(s) ' + ', '.join(str(n) for n in row.diff_records))
                else:
                    differences.append(f'Content differs at {len(offsets)} byte(s), first at offset {offsets[0]}')
        elif exp_content and not act_content:
            row.details.append('Content not available in the profile; structure compared only')
            row.status = 'structure only'
        elif not exp_content:
            row.details.append('The baseline gives no content for this file; structure compared only')
            row.status = 'structure only'

    if differences:
        row.mark, row.status = '≠', 'differs'
        row.details.extend(differences)
    return row


def _compare_applications(baseline: ProfileData, profile: ProfileData) -> List[Dict[str, Any]]:
    rows = []
    for name in sorted(set(baseline.applications) | set(profile.applications)):
        exp = baseline.applications.get(name) or {}
        act = profile.applications.get(name) or {}
        entry = {'application': name, 'expected_aid': exp.get('aid', ''), 'actual_aid': act.get('aid', ''),
                 'in_ef_dir': act.get('in_ef_dir'), 'selected': act.get('selected'),
                 'channel': act.get('channel')}
        if exp and not act:
            entry['mark'], entry['status'] = '−', 'missing'
        elif act and not exp:
            entry['mark'], entry['status'] = ('+', 'extra') if baseline.complete else ('·', 'not in reference')
        elif act.get('selected') is False:
            entry['mark'], entry['status'] = '🔒', 'not selectable'
        elif exp.get('aid') and act.get('aid') and exp['aid'].upper() != act['aid'].upper():
            entry['mark'], entry['status'] = '≠', 'AID differs'
        else:
            entry['mark'], entry['status'] = '=', 'same'
        if exp and act and exp.get('in_ef_dir') and act.get('in_ef_dir') is False:
            entry['mark'], entry['status'] = '≠', 'not listed in EF_DIR'
        rows.append(entry)
    return rows


def _compare_secrets(baseline: ProfileData, profile: ProfileData) -> List[Dict[str, str]]:
    rows = []
    for label in sorted(set(baseline.secrets) | set(profile.secrets)):
        exp, act = baseline.secrets.get(label), profile.secrets.get(label)
        if not exp or not act:
            status = 'not provided'
        else:
            status = 'match' if exp == act else 'mismatch'
        rows.append({'element': label, 'mark': '■', 'status': status})
    return rows


def _decide(result: DiffResult, baseline: ProfileData, profile: ProfileData) -> None:
    counts = result.counts()
    reasons = []
    differs = counts['≠'] + counts['−'] + counts['+']
    differs += sum(1 for row in result.rows if row.status == 'secret mismatch')
    differs += sum(1 for app in result.applications if app['mark'] in ('≠', '−'))
    rules = result.rule_checks or {}
    rule_failures = []
    for name, check in (rules.get('file_comparisons') or {}).items():
        if check.get('is_critical') and check.get('status') in ('missing', 'mismatch'):
            rule_failures.append(f"{name}: {check.get('status')}")
    for name, check in (rules.get('application_checks') or {}).items():
        if check.get('status') not in ('match', None):
            rule_failures.append(f"{name}: {check.get('status')}")
    if differs:
        reasons.append(f'{differs} difference(s) found')
    if rule_failures:
        reasons.append('TS.48 checks failed: ' + '; '.join(rule_failures))
    if differs or rule_failures:
        result.verdict = VERDICT_DIFFERS
        result.reasons = reasons
        return
    if profile.errors:
        reasons.append('The profile source reported errors: ' + '; '.join(profile.errors[:3]))
    if not baseline.complete:
        reasons.append('The baseline is a partial summary, so files outside it were not compared')
    if counts['?']:
        reasons.append(f"{counts['?']} baseline file(s) were not scanned")
    if counts['🔒']:
        reasons.append(f"{counts['🔒']} file(s) could not be read")
    structure_only = sum(1 for row in result.rows if row.status == 'structure only')
    if structure_only:
        reasons.append(f'{structure_only} file(s) compared by structure only')
    not_provided = sum(1 for row in result.rows if row.status == 'secret not provided')
    if not_provided:
        reasons.append(f'{not_provided} secret file(s) not provided')
    if not result.rows:
        reasons.append('Nothing was compared')
    result.verdict = VERDICT_INCOMPLETE if reasons else VERDICT_MATCH
    result.reasons = reasons or ['Every baseline file is present and identical']


def fit_variants(candidates: List[Tuple[str, ProfileData]], profile: ProfileData, reference=None) -> DiffResult:
    """Compare against each baseline and return the best fit, with the fit table attached."""
    scored = []
    for label, baseline in candidates:
        result = compare(baseline, profile, baseline_label=label, reference=reference)
        counts = result.counts()
        score = counts['≠'] + counts['−'] + counts['+']
        scored.append((score, -counts['='], label, result))
    scored.sort(key=lambda item: (item[0], item[1]))
    best = scored[0][3]
    fit_rows = []
    for index, (score, same, label, res) in enumerate(scored):
        fit_label = VERDICT_SUMMARY_LABELS.get(res.verdict, res.verdict)
        if index == 0:
            fit_label = f'Best fit — {fit_label}'
        elif res.verdict == VERDICT_DIFFERS:
            fit_label = 'Not fit'
        fit_rows.append({
            'baseline': label, 'differences': score, 'same': -same, 'verdict': res.verdict,
            'best': index == 0, 'fit_label': fit_label,
        })
    best.variant_fit = fit_rows
    best.notes.append(f'Best fit: {best.baseline_label} ({scored[0][0]} difference(s)) out of {len(scored)} baselines')
    return best


__all__ = ['MARKS', 'DiffRow', 'DiffResult', 'compare', 'fit_variants', 'byte_diff', 'hex_segments',
           'VERDICT_MATCH', 'VERDICT_DIFFERS', 'VERDICT_INCOMPLETE', 'VERDICT_TEXT']
