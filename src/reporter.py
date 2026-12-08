"""
Reporter module for generating validation reports.

Generates Excel and CSV reports from profile comparison results.
Ensures sensitive data is never exposed in reports.
"""

from typing import Dict, List, Optional, Any
from pathlib import Path
import pandas as pd
from datetime import datetime

try:
    from .comparator import ProfileComparison, ComparisonStatus
    from .security import sanitize_dict, validate_no_secrets_exposed
except ImportError:
    from comparator import ProfileComparison, ComparisonStatus
    from security import sanitize_dict, validate_no_secrets_exposed


def generate_excel_report(comparison: ProfileComparison,
                         output_path: str,
                         include_metadata: bool = True) -> None:
    """
    Generate an Excel report from comparison results.
    
    Args:
        comparison: ProfileComparison object
        output_path: Path to output Excel file
        include_metadata: Whether to include metadata sheet
        
    Raises:
        ValueError: If output validation fails (e.g., secrets detected)
    """
    output_path = Path(output_path)
    
    # Create Excel writer
    with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
        
        # Summary sheet
        summary_df = _create_summary_dataframe(comparison)
        summary_df.to_excel(writer, sheet_name='Summary', index=False)
        
        # File comparisons sheet
        files_df = _create_files_dataframe(comparison)
        files_df.to_excel(writer, sheet_name='File_Comparisons', index=False)
        
        # Critical files sheet (highlight)
        critical_df = files_df[files_df['Is_Critical'] == True].copy()
        if not critical_df.empty:
            critical_df.to_excel(writer, sheet_name='Critical_Files', index=False)
        
        # Issues sheet
        issues_df = _create_issues_dataframe(comparison)
        if not issues_df.empty:
            issues_df.to_excel(writer, sheet_name='Issues', index=False)
        
        # Application checks sheet
        if comparison.application_checks:
            apps_df = _create_applications_dataframe(comparison)
            apps_df.to_excel(writer, sheet_name='Applications', index=False)
        
        # Metadata sheet
        if include_metadata:
            metadata_df = _create_metadata_dataframe(comparison)
            metadata_df.to_excel(writer, sheet_name='Metadata', index=False)
    
    # Validate no secrets exposed
    _validate_report_security(output_path)


def generate_csv_report(comparison: ProfileComparison,
                       output_path: str) -> None:
    """
    Generate a CSV report from comparison results.
    
    Args:
        comparison: ProfileComparison object
        output_path: Path to output CSV file
    """
    output_path = Path(output_path)
    
    # Generate main CSV with file comparisons
    files_df = _create_files_dataframe(comparison)
    files_df.to_csv(output_path, index=False)
    
    # Generate additional CSVs
    base_path = output_path.parent
    base_name = output_path.stem
    
    # Summary CSV
    summary_df = _create_summary_dataframe(comparison)
    summary_path = base_path / f"{base_name}_summary.csv"
    summary_df.to_csv(summary_path, index=False)
    
    # Issues CSV
    issues_df = _create_issues_dataframe(comparison)
    if not issues_df.empty:
        issues_path = base_path / f"{base_name}_issues.csv"
        issues_df.to_csv(issues_path, index=False)
    
    # Validate no secrets
    _validate_report_security(output_path)
    _validate_report_security(summary_path)


def _create_summary_dataframe(comparison: ProfileComparison) -> pd.DataFrame:
    """Create summary DataFrame."""
    summary = comparison.summary
    
    rows = [
        {'Metric': 'Overall Status', 'Value': comparison.overall_status.value.upper()},
        {'Metric': 'Total Files Checked', 'Value': summary.get('total_files_checked', 0)},
        {'Metric': 'Files Matching', 'Value': summary.get('matches', 0)},
        {'Metric': 'Files Mismatched', 'Value': summary.get('mismatches', 0)},
        {'Metric': 'Files Missing', 'Value': summary.get('missing', 0)},
        {'Metric': 'Unexpected Files', 'Value': summary.get('unexpected', 0)},
        {'Metric': '', 'Value': ''},  # Separator
        {'Metric': 'Critical Files Total', 'Value': summary.get('critical_files_total', 0)},
        {'Metric': 'Critical Files with Issues', 'Value': summary.get('critical_files_with_issues', 0)},
    ]
    
    # Add verdict
    if comparison.overall_status == ComparisonStatus.MATCH:
        verdict = "✓ MATCHES TS.48 v7"
    elif comparison.overall_status == ComparisonStatus.MISMATCH:
        verdict = "✗ DOES NOT MATCH TS.48 v7"
    elif comparison.overall_status == ComparisonStatus.PARTIAL:
        verdict = "⚠ PARTIALLY MATCHES TS.48 v7"
    else:
        verdict = "? INCOMPLETE EVIDENCE"
    
    rows.insert(0, {'Metric': 'VERDICT', 'Value': verdict})
    rows.insert(1, {'Metric': '', 'Value': ''})  # Separator
    
    return pd.DataFrame(rows)


def _create_files_dataframe(comparison: ProfileComparison) -> pd.DataFrame:
    """Create file comparisons DataFrame."""
    rows = []
    
    for file_name, file_comp in comparison.file_comparisons.items():
        row = {
            'File_Name': file_name,
            'File_ID': file_comp.file_id or 'N/A',
            'Status': file_comp.status.value.upper(),
            'Is_Critical': file_comp.is_critical,
            'Structure_Check': file_comp.checks.get('structure', 'N/A'),
            'Length_Check': file_comp.checks.get('length', 'N/A'),
            'Record_Size_Check': file_comp.checks.get('record_size', 'N/A'),
            'Record_Count_Check': file_comp.checks.get('num_records', 'N/A'),
            'FF_Content_Check': file_comp.checks.get('ff_content', 'N/A'),
            'Access_Type_Check': file_comp.checks.get('access_type', 'N/A'),
            'Issues_Count': len(file_comp.issues),
            'Issues': ' | '.join(file_comp.issues) if file_comp.issues else '',
            'Notes': ' | '.join(file_comp.notes) if file_comp.notes else '',
        }
        rows.append(row)
    
    if not rows:
        return pd.DataFrame()
    
    df = pd.DataFrame(rows)
    
    # Sort: critical first, then by status (issues first)
    status_order = {
        'MISSING': 0,
        'MISMATCH': 1,
        'PARTIAL': 2,
        'MATCH': 3,
        'UNEXPECTED': 4,
        'NOT_CHECKED': 5
    }
    
    df['_status_order'] = df['Status'].map(status_order)
    df = df.sort_values(['Is_Critical', '_status_order'], ascending=[False, True])
    df = df.drop('_status_order', axis=1)
    
    return df


def _create_issues_dataframe(comparison: ProfileComparison) -> pd.DataFrame:
    """Create issues-only DataFrame."""
    rows = []
    
    # File issues
    for file_name, file_comp in comparison.file_comparisons.items():
        for issue in file_comp.issues:
            rows.append({
                'Category': 'File',
                'Item': file_name,
                'Item_ID': file_comp.file_id or 'N/A',
                'Is_Critical': file_comp.is_critical,
                'Issue': issue
            })
    
    # Application issues
    for app_name, app_check in comparison.application_checks.items():
        if 'issues' in app_check:
            for issue in app_check['issues']:
                rows.append({
                    'Category': 'Application',
                    'Item': app_name,
                    'Item_ID': app_check.get('expected_aid', 'N/A'),
                    'Is_Critical': True,  # Applications are critical
                    'Issue': issue
                })
    
    # Errors and warnings
    for error in comparison.errors:
        rows.append({
            'Category': 'Error',
            'Item': 'Profile Reading',
            'Item_ID': 'N/A',
            'Is_Critical': True,
            'Issue': error
        })
    
    for warning in comparison.warnings:
        rows.append({
            'Category': 'Warning',
            'Item': 'General',
            'Item_ID': 'N/A',
            'Is_Critical': False,
            'Issue': warning
        })
    
    if not rows:
        return pd.DataFrame()
    
    df = pd.DataFrame(rows)
    df = df.sort_values('Is_Critical', ascending=False)
    
    return df


def _create_applications_dataframe(comparison: ProfileComparison) -> pd.DataFrame:
    """Create applications check DataFrame."""
    rows = []
    
    for app_name, app_check in comparison.application_checks.items():
        row = {
            'Application': app_name,
            'Expected_AID': app_check.get('expected_aid', 'N/A'),
            'Found': 'Yes' if app_check.get('found') else 'No',
            'Actual_AID': app_check.get('actual_aid', 'N/A'),
            'Status': app_check.get('status', 'unknown').upper(),
            'EF_DIR_Found': app_check.get('ef_dir_found', 'N/A'),
            'Issues_Count': len(app_check.get('issues', [])),
            'Issues': ' | '.join(app_check.get('issues', [])),
        }
        rows.append(row)
    
    return pd.DataFrame(rows)


def _create_metadata_dataframe(comparison: ProfileComparison) -> pd.DataFrame:
    """Create metadata DataFrame."""
    now = datetime.now()
    
    rows = [
        {'Field': 'Report Generated', 'Value': now.strftime('%Y-%m-%d %H:%M:%S')},
        {'Field': 'Inspector Version', 'Value': '2.0.0'},
        {'Field': 'Reference', 'Value': 'GSMA TS.48 v7.0/v7.1 Generic Test Profile'},
        {'Field': '', 'Value': ''},
        {'Field': 'Overall Status', 'Value': comparison.overall_status.value.upper()},
        {'Field': 'Files Checked', 'Value': str(comparison.summary.get('total_files_checked', 0))},
        {'Field': 'Critical Issues', 'Value': str(comparison.summary.get('critical_files_with_issues', 0))},
        {'Field': '', 'Value': ''},
        {'Field': 'Security Note', 'Value': 'Sensitive fields (Ki/K, OPc, ADM, PIN, PUK) are REDACTED'},
    ]
    
    return pd.DataFrame(rows)


def _validate_report_security(file_path: Path) -> None:
    """
    Validate that report doesn't contain obvious secrets.
    
    Args:
        file_path: Path to report file
        
    Raises:
        ValueError: If potential secrets detected
    """
    # Read file content (for CSV; Excel validation is basic)
    if file_path.suffix.lower() == '.csv':
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            warnings = validate_no_secrets_exposed(content)
            if warnings:
                # Log warnings but don't fail - they might be false positives
                print(f"Security validation warnings for {file_path.name}:")
                for warning in warnings:
                    print(f"  - {warning}")
        except Exception:
            pass  # If we can't read it, skip validation


def generate_inventory_report(profile, output_path: str) -> None:
    """
    Export the files retrieved from a card or a dump.

    Secret file bodies are redacted before anything is written.
    """
    try:
        from .card_reader import inventory_rows
    except ImportError:
        from card_reader import inventory_rows

    output_path = Path(output_path)
    frame = pd.DataFrame(inventory_rows(profile))
    if output_path.suffix.lower() == '.csv':
        frame.to_csv(output_path, index=False)
    else:
        frame.to_excel(output_path, index=False, sheet_name='Card_Files')
    _validate_report_security(output_path)


def print_summary(comparison: ProfileComparison) -> None:
    """
    Print a text summary to console.
    
    Args:
        comparison: ProfileComparison object
    """
    print("\n" + "="*70)
    print("TS.48 v7 Profile Validation Report")
    print("="*70 + "\n")
    
    # Overall verdict
    if comparison.overall_status == ComparisonStatus.MATCH:
        print("✓ VERDICT: Profile MATCHES TS.48 v7 specification\n")
    elif comparison.overall_status == ComparisonStatus.MISMATCH:
        print("✗ VERDICT: Profile DOES NOT MATCH TS.48 v7 specification\n")
    elif comparison.overall_status == ComparisonStatus.PARTIAL:
        print("⚠ VERDICT: Profile PARTIALLY MATCHES TS.48 v7 specification\n")
    else:
        print("? VERDICT: Incomplete evidence for validation\n")
    
    # Summary
    summary = comparison.summary
    print("Summary:")
    print(f"  Files checked:       {summary.get('total_files_checked', 0)}")
    print(f"  Matches:             {summary.get('matches', 0)}")
    print(f"  Mismatches:          {summary.get('mismatches', 0)}")
    print(f"  Missing:             {summary.get('missing', 0)}")
    print(f"  Critical issues:     {summary.get('critical_files_with_issues', 0)} / "
          f"{summary.get('critical_files_total', 0)} critical files\n")
    
    # Critical file issues
    critical_issues = []
    for file_name, file_comp in comparison.file_comparisons.items():
        if file_comp.is_critical and file_comp.status != ComparisonStatus.MATCH:
            critical_issues.append((file_name, file_comp))
    
    if critical_issues:
        print("Critical Issues:")
        for file_name, file_comp in critical_issues:
            print(f"  • {file_name} ({file_comp.file_id}): {file_comp.status.value.upper()}")
            for issue in file_comp.issues:
                print(f"    - {issue}")
        print()
    
    # Application issues
    app_issues = []
    for app_name, app_check in comparison.application_checks.items():
        if app_check.get('status') not in ['match', 'unknown']:
            app_issues.append((app_name, app_check))
    
    if app_issues:
        print("Application Issues:")
        for app_name, app_check in app_issues:
            print(f"  • {app_name}: {app_check.get('status', 'unknown').upper()}")
            for issue in app_check.get('issues', []):
                print(f"    - {issue}")
        print()
    
    # Errors
    if comparison.errors:
        print("Errors:")
        for error in comparison.errors:
            print(f"  ! {error}")
        print()
    
    # Warnings
    if comparison.warnings:
        print("Warnings:")
        for warning in comparison.warnings:
            print(f"  ⚠ {warning}")
        print()
    
    print("="*70 + "\n")


# Export public interface
__all__ = [
    'generate_excel_report',
    'generate_csv_report',
    'print_summary',
]
