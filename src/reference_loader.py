"""
Reference data loader for GSMA TS.48 v7 specifications.

This module loads and provides access to the official TS.48 v7 Generic Test Profile
reference data, including file structure, content expectations, and validation rules.
"""

import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Any


class TS48Reference:
    """Container for TS.48 v7 reference data."""
    
    def __init__(self, reference_data: Dict[str, Any]):
        """
        Initialize with reference data dictionary.
        
        Args:
            reference_data: Parsed reference data from JSON
        """
        self.data = reference_data
        self.version = reference_data.get('version', '7.0')
        self.files = reference_data.get('files', {})
        self.applications = reference_data.get('applications', {})
        self.validation_rules = reference_data.get('validation_rules', {})
        self.variants = reference_data.get('variants', [])
        self.package_variants = reference_data.get('package_variants', {})
        
    def get_file_spec(self, file_name: str) -> Optional[Dict[str, Any]]:
        """
        Get specification for a file by name.
        
        Args:
            file_name: Logical file name (e.g., 'EF_GID1')
            
        Returns:
            File specification dictionary or None if not found
        """
        return self.files.get(file_name)
    
    def get_file_by_id(self, file_id: str, parent: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Get file specification by file ID.
        
        Args:
            file_id: File identifier (hex, e.g., '6F3E')
            parent: Optional parent file ID for disambiguation
            
        Returns:
            File specification dictionary or None if not found
        """
        normalized_id = file_id.upper().replace('0X', '').replace(' ', '')
        
        for file_name, spec in self.files.items():
            spec_id = spec.get('file_id', '').upper().replace('0X', '').replace(' ', '')
            
            # Check main file_id
            if spec_id == normalized_id:
                if parent is None:
                    return spec
                # If parent specified, check it matches
                spec_parent = spec.get('parent', '').upper()
                if spec_parent == parent.upper():
                    return spec
            
            # Check variants
            id_variants = spec.get('file_id_variants', [])
            for variant_id in id_variants:
                variant_normalized = variant_id.upper().replace('0X', '').replace(' ', '')
                if variant_normalized == normalized_id:
                    if parent is None or spec.get('parent', '').upper() == parent.upper():
                        return spec
        
        return None
    
    def is_critical_file(self, file_name: str) -> bool:
        """
        Check if a file is marked as critical for validation.
        
        Args:
            file_name: Logical file name
            
        Returns:
            True if file is critical
        """
        return file_name in self.validation_rules.get('critical_files', [])
    
    def is_ff_content_file(self, file_name: str) -> bool:
        """
        Check if a file should have all-FF content (present but unassigned).
        
        Args:
            file_name: Logical file name
            
        Returns:
            True if file should contain all-FF content
        """
        return file_name in self.validation_rules.get('ff_content_means_present', [])
    
    def requires_record_access(self, file_name: str) -> bool:
        """
        Check if a file requires RECORD access mode (not BINARY).
        
        Args:
            file_name: Logical file name
            
        Returns:
            True if file requires RECORD access
        """
        return file_name in self.validation_rules.get('must_be_record_access', [])
    
    def is_sensitive_file(self, file_name: str) -> bool:
        """
        Check if a file contains sensitive data.
        
        Args:
            file_name: Logical file name
            
        Returns:
            True if file is sensitive
        """
        return file_name in self.validation_rules.get('sensitive_files', [])
    
    def get_application_spec(self, app_name: str) -> Optional[Dict[str, Any]]:
        """
        Get application specification.
        
        Args:
            app_name: Application name (e.g., 'USIM', 'ISIM')
            
        Returns:
            Application specification or None
        """
        return self.applications.get(app_name)
    
    def get_critical_files(self) -> List[str]:
        """
        Get list of critical file names.
        
        Returns:
            List of critical file names
        """
        return self.validation_rules.get('critical_files', [])
    
    def get_isim_requirements(self) -> Dict[str, Any]:
        """
        Get ISIM-specific validation requirements.
        
        Returns:
            ISIM requirements dictionary
        """
        return self.validation_rules.get('isim_requirements', {})
    
    def get_variant_info(self, variant_name: str) -> Optional[Dict[str, Any]]:
        """
        Get information about a package variant.
        
        Args:
            variant_name: Variant name (e.g., 'BER-TLV-RAM')
            
        Returns:
            Variant information or None
        """
        return self.package_variants.get(variant_name)
    
    def list_all_files(self) -> List[str]:
        """
        Get list of all file names in reference.
        
        Returns:
            List of file names
        """
        return list(self.files.keys())
    
    def get_common_confusions(self) -> List[Dict[str, Any]]:
        """
        Get list of common confusion points to watch for.
        
        Returns:
            List of confusion warning dictionaries
        """
        return self.validation_rules.get('common_confusions', [])


def load_reference(reference_path: Optional[str] = None) -> TS48Reference:
    """
    Load TS.48 v7 reference data.
    
    Args:
        reference_path: Optional custom path to reference JSON file.
                       If None, loads bundled reference data.
    
    Returns:
        TS48Reference object
        
    Raises:
        FileNotFoundError: If reference file not found
        json.JSONDecodeError: If reference file is invalid JSON
    """
    if reference_path is None:
        # Load bundled reference data
        # Determine path relative to this module
        module_dir = Path(__file__).parent
        reference_path = module_dir.parent / 'reference_data' / 'ts48_v7_reference.json'
    else:
        reference_path = Path(reference_path)
    
    if not reference_path.exists():
        raise FileNotFoundError(f"Reference data not found at: {reference_path}")
    
    with open(reference_path, 'r', encoding='utf-8') as f:
        reference_data = json.load(f)
    
    return TS48Reference(reference_data)


def validate_reference_self_consistency() -> List[str]:
    """
    Validate that the reference data itself is self-consistent.
    
    Returns:
        List of validation warnings/errors (empty if consistent)
    """
    issues = []
    
    try:
        ref = load_reference()
    except Exception as e:
        return [f"Failed to load reference data: {e}"]
    
    # Check critical files exist
    for critical_file in ref.get_critical_files():
        if critical_file not in ref.files:
            issues.append(f"Critical file '{critical_file}' not defined in files section")
    
    # Check applications referenced in files
    for file_name, spec in ref.files.items():
        parent = spec.get('parent')
        if parent and parent not in ['3F00', '7FD0', '7FFF', '7FB0']:
            # Check if parent exists
            parent_exists = any(
                f_spec.get('file_id') == parent 
                for f_spec in ref.files.values()
            )
            if not parent_exists:
                issues.append(f"File '{file_name}' references undefined parent '{parent}'")
    
    # Check ISIM requirements
    isim_reqs = ref.get_isim_requirements()
    if isim_reqs.get('aid'):
        isim_app = ref.get_application_spec('ISIM')
        if isim_app:
            if isim_app.get('aid') != isim_reqs.get('aid'):
                issues.append(
                    f"ISIM AID mismatch: requirements={isim_reqs.get('aid')}, "
                    f"application={isim_app.get('aid')}"
                )
    
    return issues


# Export public interface
__all__ = [
    'TS48Reference',
    'load_reference',
    'validate_reference_self_consistency',
]
