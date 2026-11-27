"""
Profile comparator module for validating profiles against TS.48 v7 reference.

This module performs detailed comparison of profile structure and content
against the official specification.
"""

from typing import Dict, List, Optional, Any, Tuple
from enum import Enum

try:
    from .reference_loader import TS48Reference
    from .profile_reader import ProfileData
    from .security import redact_comparison_result, is_sensitive_field
except ImportError:
    from reference_loader import TS48Reference
    from profile_reader import ProfileData
    from security import redact_comparison_result, is_sensitive_field


class ComparisonStatus(Enum):
    """Status of a comparison check."""
    MATCH = "match"
    MISMATCH = "mismatch"
    MISSING = "missing"
    UNEXPECTED = "unexpected"
    NOT_CHECKED = "not_checked"
    PARTIAL = "partial"


class FileComparison:
    """Result of comparing a single file."""
    
    def __init__(self, file_name: str):
        """Initialize file comparison."""
        self.file_name = file_name
        self.file_id: Optional[str] = None
        self.status = ComparisonStatus.NOT_CHECKED
        self.issues: List[str] = []
        self.notes: List[str] = []
        self.is_critical = False
        self.checks: Dict[str, Any] = {}
        
    def add_issue(self, issue: str) -> None:
        """Add an issue to this comparison."""
        self.issues.append(issue)
        
    def add_note(self, note: str) -> None:
        """Add a note to this comparison."""
        self.notes.append(note)
    
    def set_status(self, status: ComparisonStatus) -> None:
        """Set the overall status."""
        self.status = status
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for reporting."""
        return {
            'file_name': self.file_name,
            'file_id': self.file_id,
            'status': self.status.value,
            'is_critical': self.is_critical,
            'issues': self.issues,
            'notes': self.notes,
            'checks': self.checks
        }


class ProfileComparison:
    """Result of comparing entire profile against reference."""
    
    def __init__(self):
        """Initialize profile comparison."""
        self.overall_status = ComparisonStatus.NOT_CHECKED
        self.file_comparisons: Dict[str, FileComparison] = {}
        self.application_checks: Dict[str, Any] = {}
        self.summary: Dict[str, Any] = {}
        self.errors: List[str] = []
        self.warnings: List[str] = []
        
    def add_file_comparison(self, file_name: str, comparison: FileComparison) -> None:
        """Add a file comparison result."""
        self.file_comparisons[file_name] = comparison
    
    def get_file_comparison(self, file_name: str) -> Optional[FileComparison]:
        """Get comparison result for a file."""
        return self.file_comparisons.get(file_name)
    
    def calculate_summary(self) -> None:
        """Calculate summary statistics."""
        total_files = len(self.file_comparisons)
        matches = sum(1 for fc in self.file_comparisons.values() 
                     if fc.status == ComparisonStatus.MATCH)
        mismatches = sum(1 for fc in self.file_comparisons.values() 
                        if fc.status == ComparisonStatus.MISMATCH)
        missing = sum(1 for fc in self.file_comparisons.values() 
                     if fc.status == ComparisonStatus.MISSING)
        unexpected = sum(1 for fc in self.file_comparisons.values() 
                        if fc.status == ComparisonStatus.UNEXPECTED)
        
        critical_files = [fc for fc in self.file_comparisons.values() if fc.is_critical]
        critical_issues = sum(1 for fc in critical_files 
                             if fc.status not in [ComparisonStatus.MATCH, ComparisonStatus.NOT_CHECKED])
        
        self.summary = {
            'total_files_checked': total_files,
            'matches': matches,
            'mismatches': mismatches,
            'missing': missing,
            'unexpected': unexpected,
            'critical_files_total': len(critical_files),
            'critical_files_with_issues': critical_issues,
        }
        
        # Determine overall status
        if critical_issues > 0:
            self.overall_status = ComparisonStatus.MISMATCH
        elif missing > 0 or mismatches > 0:
            self.overall_status = ComparisonStatus.PARTIAL
        elif matches == total_files and total_files > 0:
            self.overall_status = ComparisonStatus.MATCH
        else:
            self.overall_status = ComparisonStatus.NOT_CHECKED
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for reporting."""
        return {
            'overall_status': self.overall_status.value,
            'summary': self.summary,
            'file_comparisons': {
                name: fc.to_dict() 
                for name, fc in self.file_comparisons.items()
            },
            'application_checks': self.application_checks,
            'errors': self.errors,
            'warnings': self.warnings,
        }


def _lookup_profile_file(profile: ProfileData, file_spec: Dict[str, Any]):
    """Find a present file, honoring ADF parent and file-id variants."""
    ids = []
    if file_spec.get('file_id'):
        ids.append(file_spec.get('file_id'))
    ids.extend(file_spec.get('file_id_variants') or [])
    parent = file_spec.get('parent')
    for fid in ids:
        hit = profile.get_file(fid, parent=parent)
        if hit is not None and hit.get('read_status') != 'missing':
            return hit
    return None


def compare_profile(reference: TS48Reference, profile: ProfileData) -> ProfileComparison:
    """
    Compare a profile against TS.48 v7 reference.
    
    Args:
        reference: TS48Reference object
        profile: ProfileData object to validate
        
    Returns:
        ProfileComparison with detailed results
    """
    result = ProfileComparison()
    
    # Check for profile read errors
    if profile.errors:
        result.errors.extend(profile.errors)
    if profile.warnings:
        result.warnings.extend(profile.warnings)
    
    # Check critical files
    critical_files = reference.get_critical_files()
    
    for file_name in critical_files:
        file_spec = reference.get_file_spec(file_name)
        if not file_spec:
            continue
            
        file_comp = FileComparison(file_name)
        file_comp.is_critical = True
        file_comp.file_id = file_spec.get('file_id')
        
        actual_file = _lookup_profile_file(profile, file_spec)
        file_id = file_spec.get('file_id')
        
        if not actual_file:
            # File is missing
            file_comp.set_status(ComparisonStatus.MISSING)
            file_comp.add_issue(f"Critical file {file_name} ({file_id}) is MISSING")
            
            # Special note for FF-content files
            if reference.is_ff_content_file(file_name):
                file_comp.add_note(
                    f"This file should be PRESENT with FF content (empty/unassigned), "
                    f"not absent. Missing file is a MISMATCH."
                )
        else:
            # File exists - check details
            file_comp = _compare_file_details(file_name, file_spec, actual_file, 
                                             reference, file_comp)
        
        result.add_file_comparison(file_name, file_comp)
    
    # Check other reference files
    for file_name, file_spec in reference.files.items():
        if file_name in critical_files:
            continue  # Already checked
            
        file_comp = FileComparison(file_name)
        file_comp.file_id = file_spec.get('file_id')
        
        actual_file = _lookup_profile_file(profile, file_spec)
        
        if actual_file:
            file_comp = _compare_file_details(file_name, file_spec, actual_file,
                                             reference, file_comp)
        else:
            file_comp.set_status(ComparisonStatus.MISSING)
            file_comp.add_note(f"File not present in profile")
        
        result.add_file_comparison(file_name, file_comp)
    
    # Check applications (USIM, ISIM)
    result.application_checks = _check_applications(reference, profile)
    
    # Calculate summary
    result.calculate_summary()
    
    return result


def _compare_file_details(file_name: str, 
                         file_spec: Dict[str, Any],
                         actual_file: Dict[str, Any],
                         reference: TS48Reference,
                         file_comp: FileComparison) -> FileComparison:
    """
    Compare detailed file attributes.
    
    Args:
        file_name: Logical file name
        file_spec: Expected file specification
        actual_file: Actual file data from profile
        reference: Reference object
        file_comp: FileComparison object to populate
        
    Returns:
        Updated FileComparison
    """
    checks_passed = 0
    checks_failed = 0
    
    # Check structure (transparent vs linear)
    expected_structure = file_spec.get('structure')
    actual_structure = actual_file.get('structure') or actual_file.get('type')
    
    if expected_structure:
        if actual_structure and actual_structure.lower() == expected_structure.lower():
            file_comp.checks['structure'] = 'match'
            checks_passed += 1
        else:
            file_comp.checks['structure'] = 'mismatch'
            file_comp.add_issue(
                f"Structure mismatch: expected {expected_structure}, "
                f"got {actual_structure or 'unknown'}"
            )
            checks_failed += 1
    
    # Check size/length for transparent files
    if expected_structure == 'transparent':
        expected_length = file_spec.get('length')
        actual_length = actual_file.get('length') or actual_file.get('size')
        
        if expected_length and actual_length:
            if int(actual_length) == int(expected_length):
                file_comp.checks['length'] = 'match'
                checks_passed += 1
            else:
                file_comp.checks['length'] = 'mismatch'
                file_comp.add_issue(
                    f"Length mismatch: expected {expected_length} bytes, "
                    f"got {actual_length} bytes"
                )
                checks_failed += 1
    
    # Check record size/count for linear files
    if expected_structure == 'linear_fixed':
        expected_rec_size = file_spec.get('record_size')
        expected_num_recs = file_spec.get('num_records')
        actual_rec_size = actual_file.get('record_size') or actual_file.get('record_length')
        actual_num_recs = actual_file.get('num_records') or actual_file.get('record_count')
        
        if expected_rec_size and actual_rec_size:
            if int(actual_rec_size) == int(expected_rec_size):
                file_comp.checks['record_size'] = 'match'
                checks_passed += 1
            else:
                file_comp.checks['record_size'] = 'mismatch'
                file_comp.add_issue(
                    f"Record size mismatch: expected {expected_rec_size} bytes, "
                    f"got {actual_rec_size} bytes"
                )
                checks_failed += 1
        
        if expected_num_recs and actual_num_recs:
            if int(actual_num_recs) == int(expected_num_recs):
                file_comp.checks['num_records'] = 'match'
                checks_passed += 1
            else:
                file_comp.checks['num_records'] = 'mismatch'
                file_comp.add_issue(
                    f"Record count mismatch: expected {expected_num_recs} records, "
                    f"got {actual_num_recs} records"
                )
                checks_failed += 1
    
    if actual_file.get('read_status') == 'access_denied':
        file_comp.add_note(
            "File is present on the card, but READ was refused "
            "(security status not satisfied). Content was not retrieved. "
            "This is not a missing file."
        )
        file_comp.checks['content'] = 'not_provided'
        if checks_failed:
            file_comp.set_status(ComparisonStatus.MISMATCH)
        else:
            file_comp.set_status(ComparisonStatus.PARTIAL)
        return file_comp

    # Check content for FF-content files
    if reference.is_ff_content_file(file_name):
        actual_content = actual_file.get('content') or actual_file.get('content_hex') or ''
        
        if isinstance(actual_content, str):
            # Remove spaces and normalize
            actual_content_normalized = actual_content.replace(' ', '').replace('0x', '').upper()
            
            # Check if all FF
            is_all_ff = all(c == 'F' for c in actual_content_normalized if c in '0123456789ABCDEF')
            
            if is_all_ff and len(actual_content_normalized) > 0:
                file_comp.checks['ff_content'] = 'match'
                file_comp.add_note(
                    f"Content is all-FF (present but unassigned) as expected"
                )
                checks_passed += 1
            else:
                file_comp.checks['ff_content'] = 'mismatch'
                file_comp.add_issue(
                    f"Expected all-FF content (present but unassigned), "
                    f"but got: {actual_content_normalized[:50]}"
                )
                checks_failed += 1
    
    # Check access type for record files
    if reference.requires_record_access(file_name):
        access_type = actual_file.get('access_type') or actual_file.get('access_mode')
        if access_type:
            if 'record' in access_type.lower():
                file_comp.checks['access_type'] = 'match'
                checks_passed += 1
            else:
                file_comp.checks['access_type'] = 'mismatch'
                file_comp.add_issue(
                    f"Should use RECORD access, got {access_type}"
                )
                checks_failed += 1
        else:
            file_comp.add_note("Access type not specified in profile")
    
    # Determine overall file status
    if checks_failed == 0 and checks_passed > 0:
        file_comp.set_status(ComparisonStatus.MATCH)
    elif checks_failed > 0:
        file_comp.set_status(ComparisonStatus.MISMATCH)
    else:
        file_comp.set_status(ComparisonStatus.PARTIAL)
    
    return file_comp


def _check_applications(reference: TS48Reference, 
                       profile: ProfileData) -> Dict[str, Any]:
    """
    Check applications (USIM, ISIM) in profile.
    
    Args:
        reference: TS48Reference object
        profile: ProfileData object
        
    Returns:
        Dictionary with application check results
    """
    checks = {}
    
    # Check USIM
    usim_spec = reference.get_application_spec('USIM')
    if usim_spec:
        usim_check = {
            'expected_aid': usim_spec.get('aid'),
            'found': profile.has_application('USIM'),
            'status': 'unknown'
        }
        
        if profile.has_application('USIM'):
            usim_data = profile.get_application('USIM')
            actual_aid = usim_data.get('aid') if usim_data else None
            usim_check['actual_aid'] = actual_aid
            
            expected_aids = [a.upper() for a in usim_spec.get('aid_variants', [usim_spec.get('aid')]) if a]
            prefix = (usim_spec.get('aid_prefix') or '').upper()
            usim_check['issues'] = []
            if actual_aid and actual_aid.upper() in expected_aids:
                usim_check['status'] = 'match'
            elif actual_aid and prefix and actual_aid.upper().startswith(prefix):
                usim_check['status'] = 'match'
                usim_check['note'] = (
                    f"USIM AID {actual_aid} has the 3GPP USIM prefix; the full value differs from "
                    f"{usim_spec.get('aid')} (TS.48 v5 package). Confirm against TS.48 v7 Annex A.")
            elif actual_aid:
                usim_check['status'] = 'aid_mismatch'
                usim_check['issues'].append(f"USIM AID {actual_aid} is not a USIM AID (expected prefix {prefix})")
            else:
                usim_check['status'] = 'aid_unknown'
            if usim_data and usim_data.get('selected') is False:
                usim_check['status'] = 'not_selectable'
                usim_check['issues'].append('USIM is listed but could not be selected')
            if usim_data and usim_data.get('in_ef_dir') is False:
                usim_check['issues'].append('USIM AID is not listed in EF_DIR')
        else:
            usim_check['status'] = 'missing'
            usim_check['issues'] = ['USIM application is MISSING']
        
        checks['USIM'] = usim_check
    
    # Check ISIM
    isim_spec = reference.get_application_spec('ISIM')
    isim_reqs = reference.get_isim_requirements()
    
    if isim_spec:
        isim_check = {
            'expected_aid': isim_spec.get('aid'),
            'found': profile.has_application('ISIM'),
            'status': 'unknown',
            'is_separate_application': True,
            'must_appear_in_ef_dir': isim_reqs.get('must_appear_in_ef_dir', True),
            'issues': []
        }
        
        if profile.has_application('ISIM'):
            isim_data = profile.get_application('ISIM')
            actual_aid = isim_data.get('aid') if isim_data else None
            isim_check['actual_aid'] = actual_aid
            
            expected_aids = isim_spec.get('aid_variants', [isim_spec.get('aid')])
            if actual_aid and actual_aid.upper() in [a.upper() for a in expected_aids]:
                isim_check['status'] = 'match'
                channel = isim_data.get('channel') if isim_data else None
                if channel not in (None, ''):
                    isim_check['channel'] = channel
                if isim_data and isim_data.get('logical_channel_ok') is False:
                    isim_check['status'] = 'logical_channel_failed'
                    isim_check['issues'].append(
                        "ISIM logical-channel access failed. "
                        "ISIM is a separate application and was not readable "
                        "on the basic channel or a logical channel."
                    )
            elif actual_aid:
                isim_check['status'] = 'aid_mismatch'
                isim_check['issues'].append(
                    f"ISIM AID mismatch: expected {isim_spec.get('aid')}, got {actual_aid}"
                )
            else:
                isim_check['status'] = 'aid_unknown'
        else:
            isim_check['status'] = 'missing'
            isim_check['issues'].append(
                "ISIM application is MISSING. ISIM is a separate application "
                "that must appear in EF_DIR, not a fillable field."
            )
        
        ef_dir = profile.get_file('2F00', parent='3F00') or profile.get_file('2F00')
        if ef_dir:
            isim_check['ef_dir_found'] = True
            content = (ef_dir.get('content_hex') or '') + ''.join(ef_dir.get('records_hex') or [])
            if content:
                listed = isim_spec.get('aid', '').upper() in content.upper().replace(' ', '')
                isim_check['aid_in_ef_dir'] = listed
                if not listed:
                    isim_check['issues'].append(
                        f"EF_DIR does not list the ISIM AID {isim_spec.get('aid')}")
                    if isim_check['status'] == 'match':
                        isim_check['status'] = 'not_in_ef_dir'
            else:
                isim_check['issues'].append('EF_DIR content was not available, so the ISIM entry was not checked')
        else:
            isim_check['ef_dir_found'] = False
            isim_check['issues'].append("EF_DIR not found - cannot verify ISIM reference")
        
        checks['ISIM'] = isim_check
    
    return checks


# Export public interface
__all__ = [
    'ComparisonStatus',
    'FileComparison',
    'ProfileComparison',
    'compare_profile',
]
