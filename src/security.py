"""
Security module for handling sensitive profile fields.

This module ensures that secret keys and credentials are never exposed
in GUI, logs, or exported reports.
"""

from typing import Any, Dict, List, Set

# Sensitive field identifiers (case-insensitive)
SENSITIVE_FIELDS = {
    # Authentication keys
    'ki', 'k',
    'opc', 'op',
    
    # Administrative credentials
    'adm', 'adm1', 'adm2', 'adm3', 'adm4',
    'adm_key', 'admin_key',
    
    # PIN/PUK
    'pin', 'pin1', 'pin2',
    'puk', 'puk1', 'puk2',
    
    # Activation secrets
    'activation_code', 'activation',
    'qr_code', 'qr',
    'matchingid', 'matching_id',
    'confirmationcode', 'confirmation_code',
    'smdp_address_secret', 'secret',
}

# File IDs that may contain sensitive data (hex)
SENSITIVE_FILE_IDS = {
    '6F08',  # EF_Keys
    '6F09',  # EF_KeysPS
    '6F20',  # EF_Kc
    '6F52',  # EF_KcGPRS
    '6FE4',  # EF_EPSNSC (NAS security context)
}

# Field name patterns that indicate sensitive data
SENSITIVE_PATTERNS = [
    'key', 'pin', 'puk', 'adm', 'secret', 
    'password', 'credential', 'auth'
]


def is_sensitive_field(field_name: str) -> bool:
    """
    Check if a field name indicates sensitive data.
    
    Args:
        field_name: Name of the field to check
        
    Returns:
        True if the field should be treated as sensitive
    """
    if not field_name:
        return False
        
    field_lower = field_name.lower().strip()
    
    # Exact match
    if field_lower in SENSITIVE_FIELDS:
        return True
    
    # Pattern match
    for pattern in SENSITIVE_PATTERNS:
        if pattern in field_lower:
            return True
            
    return False


def redact_file_for_display(file_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Return a copy of a file record safe to show in the GUI or an export.

    Key files and any field whose name is a secret are replaced with
    ``[REDACTED]``. Ordinary file content, including all-FF empty files,
    is left intact.
    """
    if not isinstance(file_data, dict):
        return {}

    redacted = dict(file_data)
    file_id = str(redacted.get('file_id') or '')
    name = str(redacted.get('name') or redacted.get('description') or '')
    hide_body = bool(redacted.get('sensitive')) or is_sensitive_file(file_id) or is_sensitive_field(name)

    for key in list(redacted.keys()):
        if key in _RECORD_FIELDS:
            continue
        if is_sensitive_field(str(key)) or (hide_body and key in _BODY_FIELDS):
            redacted[key] = '[REDACTED]'
    return redacted


# File-record fields that describe the file, not its content; never redacted by name.
_RECORD_FIELDS = {'key', 'file_id', 'name', 'parent', 'path', 'application', 'type', 'structure',
                  'length', 'record_size', 'num_records', 'read_status', 'sw', 'channel',
                  'access_type', 'aid', 'sensitive', 'content_note', 'notes', 'description'}
_BODY_FIELDS = {'content', 'content_hex', 'records', 'records_hex', 'fcp_hex'}


def is_sensitive_file(file_id: str) -> bool:
    """
    Check if a file ID typically contains sensitive data.
    
    Args:
        file_id: File identifier (hex string, with or without 0x prefix)
        
    Returns:
        True if the file typically contains sensitive data
    """
    if not file_id:
        return False
        
    # Normalize file ID
    normalized = file_id.upper().replace('0X', '').replace(' ', '')
    return normalized in SENSITIVE_FILE_IDS


def redact_value(value: Any, field_name: str = "") -> str:
    """
    Redact a sensitive value for display or export.
    
    Args:
        value: The value to potentially redact
        field_name: Name of the field (for sensitivity check)
        
    Returns:
        "[REDACTED]" if sensitive, otherwise string representation
    """
    if is_sensitive_field(field_name):
        return "[REDACTED]"
    return str(value)


def redact_comparison_result(field_name: str, expected: Any, actual: Any) -> Dict[str, str]:
    """
    Create a redacted comparison result for sensitive fields.
    
    Args:
        field_name: Name of the field being compared
        expected: Expected value from reference
        actual: Actual value from profile
        
    Returns:
        Dictionary with redacted comparison result
    """
    if is_sensitive_field(field_name):
        # For sensitive fields, only report match status
        matches = (expected == actual) if (expected is not None and actual is not None) else None
        
        if matches is None:
            status = "not_provided"
        elif matches:
            status = "match"
        else:
            status = "mismatch"
            
        return {
            'field': field_name,
            'expected': '[REDACTED]',
            'actual': '[REDACTED]',
            'status': status,
            'is_sensitive': True
        }
    else:
        # Non-sensitive fields show full values
        matches = expected == actual
        return {
            'field': field_name,
            'expected': str(expected) if expected is not None else "N/A",
            'actual': str(actual) if actual is not None else "N/A",
            'status': 'match' if matches else 'mismatch',
            'is_sensitive': False
        }


def sanitize_dict(data: Dict[str, Any], recursive: bool = True) -> Dict[str, Any]:
    """
    Sanitize a dictionary by redacting sensitive fields.
    
    Args:
        data: Dictionary to sanitize
        recursive: Whether to recursively sanitize nested dictionaries
        
    Returns:
        Sanitized copy of the dictionary
    """
    sanitized = {}
    
    for key, value in data.items():
        if is_sensitive_field(key):
            sanitized[key] = '[REDACTED]'
        elif recursive and isinstance(value, dict):
            sanitized[key] = sanitize_dict(value, recursive=True)
        elif recursive and isinstance(value, list):
            sanitized[key] = [
                sanitize_dict(item, recursive=True) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            sanitized[key] = value
            
    return sanitized


def get_display_value(value: Any, field_name: str = "", max_length: int = 100) -> str:
    """
    Get a safe display value for GUI or reporting.
    
    Args:
        value: The value to display
        field_name: Name of the field
        max_length: Maximum length before truncation
        
    Returns:
        Safe string for display
    """
    if is_sensitive_field(field_name):
        return "[REDACTED]"
    
    str_value = str(value) if value is not None else "N/A"
    
    # Truncate if too long
    if len(str_value) > max_length:
        return str_value[:max_length-3] + "..."
        
    return str_value


def validate_no_secrets_exposed(text: str) -> List[str]:
    """
    Validate that a text output doesn't contain obvious secrets.
    
    This is a basic check for common secret patterns. Not comprehensive.
    
    Args:
        text: Text to check
        
    Returns:
        List of warnings if potential secrets found
    """
    warnings = []
    
    # Check for hex strings that might be keys (32 or 64 hex chars)
    import re
    
    # 128-bit or 256-bit keys (32 or 64 hex characters)
    key_pattern = r'\b[0-9A-Fa-f]{32}\b|\b[0-9A-Fa-f]{64}\b'
    matches = re.findall(key_pattern, text)
    
    if matches:
        # Filter out all-FF patterns which are empty/unassigned
        non_ff_matches = [m for m in matches if not all(c in 'Ff' for c in m)]
        if non_ff_matches:
            warnings.append(
                f"WARNING: Found {len(non_ff_matches)} potential key-like hex strings. "
                "Verify these are not sensitive values."
            )
    
    return warnings


# Export public interface
__all__ = [
    'is_sensitive_field',
    'is_sensitive_file',
    'redact_file_for_display',
    'redact_value',
    'redact_comparison_result',
    'sanitize_dict',
    'get_display_value',
    'validate_no_secrets_exposed',
    'SENSITIVE_FIELDS',
]
