"""
Tests for profile comparator module.

Test (b): A missing PNN/OPL/GID/ISIM fixture reports those files/applications 
as missing, not as FF-empty matches.
"""

import pytest
from pathlib import Path
import sys

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

from reference_loader import load_reference
from profile_reader import ProfileData
from comparator import compare_profile, ComparisonStatus


class TestMissingFilesDetection:
    """
    Test (b): Missing PNN/OPL/GID/ISIM should be reported as MISSING,
    not as FF-empty matches.
    """
    
    def test_missing_gid1_detected(self):
        """Test that missing GID1 is detected as MISSING."""
        ref = load_reference()
        
        # Create profile WITHOUT GID1
        profile = ProfileData()
        profile.source_type = "test_missing_gid1"
        
        # Add some other files but not GID1
        profile.add_file('6F07', {  # EF_IMSI
            'file_id': '6F07',
            'structure': 'transparent',
            'length': 9
        })
        
        # Compare
        comparison = compare_profile(ref, profile)
        
        # Verify GID1 is reported as MISSING
        assert 'EF_GID1' in comparison.file_comparisons
        gid1_comp = comparison.file_comparisons['EF_GID1']
        assert gid1_comp.status == ComparisonStatus.MISSING, \
            f"Missing GID1 should be MISSING, not {gid1_comp.status.value}"
        assert gid1_comp.is_critical
        assert any('MISSING' in issue.upper() for issue in gid1_comp.issues)
    
    def test_missing_gid2_detected(self):
        """Test that missing GID2 is detected as MISSING."""
        ref = load_reference()
        
        profile = ProfileData()
        profile.source_type = "test_missing_gid2"
        
        # Add GID1 but not GID2
        profile.add_file('6F3E', {
            'file_id': '6F3E',
            'structure': 'transparent',
            'length': 2,
            'content': 'FFFF'
        })
        
        comparison = compare_profile(ref, profile)
        
        assert 'EF_GID2' in comparison.file_comparisons
        gid2_comp = comparison.file_comparisons['EF_GID2']
        assert gid2_comp.status == ComparisonStatus.MISSING
        assert gid2_comp.is_critical
    
    def test_missing_pnn_detected(self):
        """Test that missing PNN is detected as MISSING."""
        ref = load_reference()
        
        profile = ProfileData()
        profile.source_type = "test_missing_pnn"
        
        # Add GID files but not PNN
        profile.add_file('6F3E', {'file_id': '6F3E', 'structure': 'transparent', 'length': 2, 'content': 'FFFF'})
        profile.add_file('6F3F', {'file_id': '6F3F', 'structure': 'transparent', 'length': 2, 'content': 'FFFF'})
        
        comparison = compare_profile(ref, profile)
        
        assert 'EF_PNN' in comparison.file_comparisons
        pnn_comp = comparison.file_comparisons['EF_PNN']
        assert pnn_comp.status == ComparisonStatus.MISSING, \
            f"Missing PNN should be MISSING, not {pnn_comp.status.value}"
        assert pnn_comp.is_critical
    
    def test_missing_opl_detected(self):
        """Test that missing OPL is detected as MISSING."""
        ref = load_reference()
        
        profile = ProfileData()
        profile.source_type = "test_missing_opl"
        
        # Add PNN but not OPL
        profile.add_file('6FC5', {
            'file_id': '6FC5',
            'structure': 'linear_fixed',
            'record_size': 20,
            'num_records': 5,
            'content': 'FF' * 100
        })
        
        comparison = compare_profile(ref, profile)
        
        assert 'EF_OPL' in comparison.file_comparisons
        opl_comp = comparison.file_comparisons['EF_OPL']
        assert opl_comp.status == ComparisonStatus.MISSING
        assert opl_comp.is_critical
    
    def test_missing_isim_detected(self):
        """Test that missing ISIM application is detected."""
        ref = load_reference()
        
        profile = ProfileData()
        profile.source_type = "test_missing_isim"
        
        # Add USIM but not ISIM
        profile.add_application('USIM', {
            'aid': 'A0000000871002FF33FF0189',
            'file_id': '7FD0'
        })
        
        comparison = compare_profile(ref, profile)
        
        # Check application checks for ISIM
        assert 'ISIM' in comparison.application_checks
        isim_check = comparison.application_checks['ISIM']
        assert isim_check['status'] == 'missing', \
            f"Missing ISIM should be 'missing', not '{isim_check['status']}'"
        assert isim_check['found'] is False
        assert len(isim_check.get('issues', [])) > 0
    
    def test_all_critical_files_missing(self):
        """Test profile with all critical files missing."""
        ref = load_reference()
        
        # Empty profile
        profile = ProfileData()
        profile.source_type = "test_all_missing"
        
        comparison = compare_profile(ref, profile)
        
        # Overall status should be MISMATCH (not MATCH)
        assert comparison.overall_status != ComparisonStatus.MATCH
        
        # All critical files should be MISSING
        for critical_file in ref.get_critical_files():
            if critical_file in comparison.file_comparisons:
                file_comp = comparison.file_comparisons[critical_file]
                assert file_comp.status == ComparisonStatus.MISSING, \
                    f"{critical_file} should be MISSING in empty profile"
        
        # Critical issues count should be high
        assert comparison.summary['critical_files_with_issues'] > 0


class TestFFContentVsMissing:
    """Test distinction between FF content (present) and missing."""
    
    def test_gid1_ff_content_is_match(self):
        """Test that GID1 with FF content is MATCH (not missing)."""
        ref = load_reference()
        
        profile = ProfileData()
        profile.add_file('6F3E', {
            'file_id': '6F3E',
            'structure': 'transparent',
            'length': 2,
            'content': 'FFFF',  # Present with FF content
            'content_hex': 'FFFF'
        })
        
        comparison = compare_profile(ref, profile)
        
        gid1_comp = comparison.file_comparisons['EF_GID1']
        assert gid1_comp.status == ComparisonStatus.MATCH, \
            f"GID1 with FF content should MATCH, not {gid1_comp.status.value}"
        assert gid1_comp.checks.get('ff_content') == 'match'
    
    def test_gid1_non_ff_content_is_mismatch(self):
        """Test that GID1 with non-FF content is MISMATCH."""
        ref = load_reference()
        
        profile = ProfileData()
        profile.add_file('6F3E', {
            'file_id': '6F3E',
            'structure': 'transparent',
            'length': 2,
            'content': '1234',  # Non-FF content
            'content_hex': '1234'
        })
        
        comparison = compare_profile(ref, profile)
        
        gid1_comp = comparison.file_comparisons['EF_GID1']
        assert gid1_comp.status == ComparisonStatus.MISMATCH, \
            "GID1 with non-FF content should be MISMATCH"
        assert gid1_comp.checks.get('ff_content') == 'mismatch'
    
    def test_pnn_ff_records_is_match(self):
        """Test that PNN with all-FF records is MATCH."""
        ref = load_reference()
        
        profile = ProfileData()
        profile.add_file('6FC5', {
            'file_id': '6FC5',
            'structure': 'linear_fixed',
            'record_size': 20,
            'num_records': 5,
            'content': 'FF' * 100,  # 5 records x 20 bytes = 100 bytes, all FF
            'access_type': 'RECORD'
        })
        
        comparison = compare_profile(ref, profile)
        
        pnn_comp = comparison.file_comparisons['EF_PNN']
        assert pnn_comp.status == ComparisonStatus.MATCH, \
            f"PNN with FF records should MATCH, not {pnn_comp.status.value}"


class TestStructureMismatches:
    """Test detection of structure mismatches."""
    
    def test_gid1_wrong_length(self):
        """Test that GID1 with wrong length is detected."""
        ref = load_reference()
        
        profile = ProfileData()
        profile.add_file('6F3E', {
            'file_id': '6F3E',
            'structure': 'transparent',
            'length': 4,  # Should be 2
            'content': 'FFFFFFFF'
        })
        
        comparison = compare_profile(ref, profile)
        
        gid1_comp = comparison.file_comparisons['EF_GID1']
        assert gid1_comp.status == ComparisonStatus.MISMATCH
        assert gid1_comp.checks.get('length') == 'mismatch'
        assert any('length' in issue.lower() for issue in gid1_comp.issues)
    
    def test_pnn_wrong_record_size(self):
        """Test that PNN with wrong record size is detected."""
        ref = load_reference()
        
        profile = ProfileData()
        profile.add_file('6FC5', {
            'file_id': '6FC5',
            'structure': 'linear_fixed',
            'record_size': 10,  # Should be 20
            'num_records': 5,
            'content': 'FF' * 50
        })
        
        comparison = compare_profile(ref, profile)
        
        pnn_comp = comparison.file_comparisons['EF_PNN']
        assert pnn_comp.status == ComparisonStatus.MISMATCH
        assert pnn_comp.checks.get('record_size') == 'mismatch'
    
    def test_opl_wrong_record_count(self):
        """Test that OPL with wrong record count is detected."""
        ref = load_reference()
        
        profile = ProfileData()
        profile.add_file('6FC6', {
            'file_id': '6FC6',
            'structure': 'linear_fixed',
            'record_size': 8,
            'num_records': 5,  # Should be 10
            'content': 'FF' * 40
        })
        
        comparison = compare_profile(ref, profile)
        
        opl_comp = comparison.file_comparisons['EF_OPL']
        assert opl_comp.status == ComparisonStatus.MISMATCH
        assert opl_comp.checks.get('num_records') == 'mismatch'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
