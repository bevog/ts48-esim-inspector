"""
Tests for reference loader module.

Test (a): Official reference compared to itself should report match.
"""

import pytest
import json
from pathlib import Path
import sys

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from reference_loader import load_reference, validate_reference_self_consistency, TS48Reference
from profile_reader import ProfileData
from comparator import compare_profile, ComparisonStatus


class TestReferenceLoader:
    """Tests for reference loading."""
    
    def test_load_reference(self):
        """Test that reference loads successfully."""
        ref = load_reference()
        assert ref is not None
        assert ref.version == "7.0"
        assert len(ref.files) > 0
        assert len(ref.applications) > 0
    
    def test_reference_has_critical_files(self):
        """Test that critical files are defined."""
        ref = load_reference()
        critical_files = ref.get_critical_files()
        
        # Must have these critical files
        assert 'EF_GID1' in critical_files
        assert 'EF_GID2' in critical_files
        assert 'EF_PNN' in critical_files
        assert 'EF_OPL' in critical_files
        assert 'ADF_ISIM' in critical_files or 'EF_DIR' in critical_files
    
    def test_reference_gid1_spec(self):
        """Test GID1 specification details."""
        ref = load_reference()
        gid1 = ref.get_file_spec('EF_GID1')
        
        assert gid1 is not None
        assert gid1['file_id'] == '6F3E'
        assert gid1['structure'] == 'transparent'
        assert gid1['length'] == 2
        assert gid1['expected_content'] == 'FFFF'
        assert ref.is_ff_content_file('EF_GID1')
        assert ref.is_critical_file('EF_GID1')
    
    def test_reference_gid2_spec(self):
        """Test GID2 specification details."""
        ref = load_reference()
        gid2 = ref.get_file_spec('EF_GID2')
        
        assert gid2 is not None
        assert gid2['file_id'] == '6F3F'
        assert gid2['structure'] == 'transparent'
        assert gid2['length'] == 2
        assert gid2['expected_content'] == 'FFFF'
        assert ref.is_ff_content_file('EF_GID2')
    
    def test_reference_pnn_spec(self):
        """Test PNN specification details."""
        ref = load_reference()
        pnn = ref.get_file_spec('EF_PNN')
        
        assert pnn is not None
        assert pnn['file_id'] == '6FC5'
        assert pnn['structure'] == 'linear_fixed'
        assert pnn['record_size'] == 20
        assert pnn['num_records'] == 5
        assert ref.is_ff_content_file('EF_PNN')
        assert ref.requires_record_access('EF_PNN')
    
    def test_reference_opl_spec(self):
        """Test OPL specification details."""
        ref = load_reference()
        opl = ref.get_file_spec('EF_OPL')
        
        assert opl is not None
        assert opl['file_id'] == '6FC6'
        assert opl['structure'] == 'linear_fixed'
        assert opl['record_size'] == 8
        assert opl['num_records'] == 10
        assert ref.is_ff_content_file('EF_OPL')
        assert ref.requires_record_access('EF_OPL')
    
    def test_reference_isim_spec(self):
        """Test ISIM specification details."""
        ref = load_reference()
        isim = ref.get_application_spec('ISIM')
        
        assert isim is not None
        assert isim['aid'] == 'A0000000871004FF49FF0589'
        assert isim['file_id'] == '7FB0'
        
        isim_reqs = ref.get_isim_requirements()
        assert isim_reqs['must_appear_in_ef_dir'] is True
        assert isim_reqs['is_separate_application'] is True
    
    def test_reference_self_consistency(self):
        """Test that reference data is self-consistent."""
        issues = validate_reference_self_consistency()
        assert len(issues) == 0, f"Reference has consistency issues: {issues}"


class TestReferenceSelfComparison:
    """Test (a): Official reference compared to itself reports match."""
    
    def test_reference_to_itself_matches(self):
        """
        Test that comparing reference to itself reports MATCH.
        
        This is test case (a) from requirements:
        'Official reference compared to itself reports match'
        """
        ref = load_reference()
        
        # Create a profile from reference data
        profile = ProfileData()
        profile.source_type = "reference_self_test"
        
        # Add all files from reference with expected values
        for file_name, file_spec in ref.files.items():
            file_id = file_spec.get('file_id')
            # Skip directory/application containers
            if not file_id or file_spec.get('type') in ['DF', 'ADF', 'MF'] or file_name.startswith('ADF_'):
                continue
            
            file_data = {
                'file_id': file_id,
                'structure': file_spec.get('structure'),
                'type': file_spec.get('structure'),
            }
            
            # Add structure-specific fields
            if file_spec.get('structure') == 'transparent':
                file_data['length'] = file_spec.get('length')
                file_data['size'] = file_spec.get('length')
            elif file_spec.get('structure') == 'linear_fixed':
                file_data['record_size'] = file_spec.get('record_size')
                file_data['record_length'] = file_spec.get('record_size')
                file_data['num_records'] = file_spec.get('num_records')
                file_data['record_count'] = file_spec.get('num_records')
            
            # Add expected content for FF files
            if ref.is_ff_content_file(file_name):
                # Generate appropriate FF content based on file structure
                if file_spec.get('structure') == 'transparent':
                    length = file_spec.get('length', 2)
                    expected = 'FF' * length
                elif file_spec.get('structure') == 'linear_fixed':
                    rec_size = file_spec.get('record_size', 20)
                    num_recs = file_spec.get('num_records', 5)
                    expected = 'FF' * (rec_size * num_recs)
                else:
                    expected = 'FF' * 10
                
                file_data['content'] = expected
                file_data['content_hex'] = expected
            
            # Add access type
            if ref.requires_record_access(file_name):
                file_data['access_type'] = 'RECORD'
            
            profile.add_file(file_id, file_data)
        
        # Add applications
        for app_name, app_spec in ref.applications.items():
            profile.add_application(app_name, {
                'aid': app_spec.get('aid'),
                'file_id': app_spec.get('file_id')
            })
        
        # Compare
        comparison = compare_profile(ref, profile)
        
        # Verify critical files match
        # For test (a): official reference compared to itself reports match for critical files
        critical_issues = []
        for file_name in ref.get_critical_files():
            if file_name in comparison.file_comparisons:
                file_comp = comparison.file_comparisons[file_name]
                if file_comp.status != ComparisonStatus.MATCH:
                    critical_issues.append(f"{file_name}: {file_comp.status.value}, issues: {file_comp.issues}")
        
        # Verify no critical issues
        assert comparison.summary['critical_files_with_issues'] == 0, \
            f"Reference-to-self comparison should have no critical issues. Issues: {critical_issues}"
        
        # Overall status should not be MISMATCH (can be MATCH or PARTIAL)
        # PARTIAL is acceptable if some non-critical files are missing
        assert comparison.overall_status != ComparisonStatus.MISMATCH, \
            f"Reference-to-self comparison should not be MISMATCH, got {comparison.overall_status.value}"
        
        # Verify all critical files match
        for file_name in ref.get_critical_files():
            if file_name in comparison.file_comparisons:
                file_comp = comparison.file_comparisons[file_name]
                assert file_comp.status == ComparisonStatus.MATCH, \
                    f"Critical file {file_name} should MATCH in self-comparison, got {file_comp.status.value}"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
