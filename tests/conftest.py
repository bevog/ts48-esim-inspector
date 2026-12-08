"""
Pytest configuration and fixtures for TS.48 v7 Profile Validator tests.
"""

import threading
from pathlib import Path
import sys

import pytest

# Add src to path for all tests
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))


@pytest.fixture(scope='module')
def server():
    """Local browser-GUI HTTP server for API / static UI tests."""
    from src import webapp

    def _reset_state():
        with webapp.STATE.lock:
            webapp.STATE.profile = None
            webapp.STATE.diff = None
            webapp.STATE.job = {'state': 'idle', 'log': [], 'error': ''}
            webapp.STATE.cancel.clear()
            webapp.STATE.uploads.clear()
            webapp.STATE.downloads.clear()

    _reset_state()
    srv = webapp.make_server(0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()
    _reset_state()


@pytest.fixture
def reference():
    """Load TS.48 reference for tests."""
    from reference_loader import load_reference
    return load_reference()


@pytest.fixture
def empty_profile():
    """Create an empty profile for testing."""
    from profile_reader import ProfileData
    profile = ProfileData()
    profile.source_type = "test_fixture"
    return profile


@pytest.fixture
def valid_profile(reference):
    """Create a valid profile matching TS.48 v7 for testing."""
    from profile_reader import ProfileData
    
    profile = ProfileData()
    profile.source_type = "test_valid_profile"
    
    # Add critical files with correct specifications
    profile.add_file('6F3E', {
        'file_id': '6F3E',
        'structure': 'transparent',
        'length': 2,
        'size': 2,
        'content': 'FFFF',
        'content_hex': 'FFFF'
    })
    
    profile.add_file('6F3F', {
        'file_id': '6F3F',
        'structure': 'transparent',
        'length': 2,
        'size': 2,
        'content': 'FFFF',
        'content_hex': 'FFFF'
    })
    
    profile.add_file('6FC5', {
        'file_id': '6FC5',
        'structure': 'linear_fixed',
        'record_size': 20,
        'record_length': 20,
        'num_records': 5,
        'record_count': 5,
        'content': 'FF' * 100,
        'access_type': 'RECORD'
    })
    
    profile.add_file('6FC6', {
        'file_id': '6FC6',
        'structure': 'linear_fixed',
        'record_size': 8,
        'record_length': 8,
        'num_records': 10,
        'record_count': 10,
        'content': 'FF' * 80,
        'access_type': 'RECORD'
    })
    
    profile.add_file('2F00', {
        'file_id': '2F00',
        'structure': 'linear_fixed',
        'record_size': 48,
        'num_records': 2
    })
    
    # Add applications
    profile.add_application('USIM', {
        'aid': 'A0000000871002FF33FF0189',
        'file_id': '7FD0'
    })
    
    profile.add_application('ISIM', {
        'aid': 'A0000000871004FF49FF0589',
        'file_id': '7FB0'
    })
    
    return profile
