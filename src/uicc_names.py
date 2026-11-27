"""
Well-known file names, application AID prefixes and helpers for canonical paths.

Canonical paths are the comparison key across card scans, dumps and SAIP packages:
``MF``, ``MF/2F00``, ``MF/7F10/6F3A``, ``ADF.USIM/6F3E``, ``ADF.USIM/5FC0/4F01``, ``ADF.ISIM/6F02``.
An ADF is named by its application rather than its file ID, because the ADF file ID
differs between packages (7FD0 in SAIP, 7FFF as the "current ADF" alias on cards).
"""

from typing import Dict, Optional

# RID + application code prefixes (ETSI TS 101 220 / 3GPP2).
APP_AID_PREFIXES = {
    'USIM': 'A0000000871002',
    'ISIM': 'A0000000871004',
    'CSIM': 'A0000003431002',
}

ISD_R_AID = 'A0000005591010FFFFFFFF8900000100'

ADF_FILE_IDS = {'USIM': '7FD0', 'ISIM': '7FB0', 'CSIM': '7FC0'}

MF_FILES = {
    '2F00': 'EF_DIR', '2F05': 'EF_PL', '2F06': 'EF_ARR', '2F08': 'EF_UMPC', '2FE2': 'EF_ICCID',
    '7F10': 'DF_TELECOM', '7F20': 'DF_GSM', '7F21': 'DF_DCS1800', '7F25': 'DF_CDMA',
}

TELECOM_FILES = {
    '6F06': 'EF_ARR', '6F3A': 'EF_ADN', '6F3B': 'EF_FDN', '6F3C': 'EF_SMS', '6F40': 'EF_MSISDN',
    '6F42': 'EF_SMSP', '6F43': 'EF_SMSS', '6F44': 'EF_LND', '6F47': 'EF_SMSR', '6F49': 'EF_SDN',
    '6F4A': 'EF_EXT1', '6F4B': 'EF_EXT2', '6F4C': 'EF_EXT3', '6F4D': 'EF_BDN', '6F4E': 'EF_EXT4',
    '6F54': 'EF_SUME', '6FE0': 'EF_ICE_DN', '6FE1': 'EF_ICE_FF', '6FE5': 'EF_PSISMSC',
    '5F3A': 'DF_PHONEBOOK', '5F3B': 'DF_MULTIMEDIA', '5F3C': 'DF_MMSS', '5F50': 'DF_GRAPHICS',
}

USIM_FILES = {
    '6F05': 'EF_LI', '6F06': 'EF_ARR', '6F07': 'EF_IMSI', '6F08': 'EF_Keys', '6F09': 'EF_KeysPS',
    '6F2C': 'EF_DCK', '6F31': 'EF_HPPLMN', '6F32': 'EF_CNL', '6F37': 'EF_ACMmax', '6F38': 'EF_UST',
    '6F39': 'EF_ACM', '6F3B': 'EF_FDN', '6F3C': 'EF_SMS', '6F3E': 'EF_GID1', '6F3F': 'EF_GID2',
    '6F40': 'EF_MSISDN', '6F41': 'EF_PUCT', '6F42': 'EF_SMSP', '6F43': 'EF_SMSS', '6F45': 'EF_CBMI',
    '6F46': 'EF_SPN', '6F47': 'EF_SMSR', '6F48': 'EF_CBMID', '6F49': 'EF_SDN', '6F4B': 'EF_EXT2',
    '6F4C': 'EF_EXT3', '6F4D': 'EF_BDN', '6F4E': 'EF_EXT5', '6F4F': 'EF_CCP2', '6F50': 'EF_CBMIR',
    '6F55': 'EF_EXT4', '6F56': 'EF_EST', '6F57': 'EF_ACL', '6F58': 'EF_CMI', '6F5B': 'EF_START-HFN',
    '6F5C': 'EF_THRESHOLD', '6F60': 'EF_PLMNwAcT', '6F61': 'EF_OPLMNwAcT', '6F62': 'EF_HPLMNwAcT',
    '6F73': 'EF_PSLOCI', '6F78': 'EF_ACC', '6F7B': 'EF_FPLMN', '6F7E': 'EF_LOCI', '6F80': 'EF_ICI',
    '6F81': 'EF_OCI', '6F82': 'EF_ICT', '6F83': 'EF_OCT', '6FAD': 'EF_AD', '6FB1': 'EF_VGCS',
    '6FB5': 'EF_eMLPP', '6FB6': 'EF_AAeM', '6FB7': 'EF_ECC', '6FC3': 'EF_HiddenKey',
    '6FC4': 'EF_NETPAR', '6FC5': 'EF_PNN', '6FC6': 'EF_OPL', '6FC7': 'EF_MBDN', '6FC8': 'EF_EXT6',
    '6FC9': 'EF_MBI', '6FCA': 'EF_MWIS', '6FCB': 'EF_CFIS', '6FCD': 'EF_SPDI', '6FCE': 'EF_MMSN',
    '6FD9': 'EF_EHPLMN', '6FDB': 'EF_EHPLMNPI', '6FDC': 'EF_LRPLMNSI', '6FDD': 'EF_NAFKCA',
    '6FDE': 'EF_SPNI', '6FDF': 'EF_PNNI', '6FE2': 'EF_NCP-IP', '6FE3': 'EF_EPSLOCI',
    '6FE4': 'EF_EPSNSC', '6FE6': 'EF_UFC', '6FE8': 'EF_NASCONFIG', '6FEC': 'EF_PWS',
    '5F3B': 'DF_GSM-ACCESS', '5FC0': 'DF_5GS', '5FD0': 'DF_SAIP', '5FE0': 'DF_SNPN',
    '5FF0': 'DF_5G_ProSe', '5F50': 'DF_HNB', '5F70': 'DF_SoLSA', '5F40': 'DF_WLAN',
}

ISIM_FILES = {
    '6F02': 'EF_IMPI', '6F03': 'EF_DOMAIN', '6F04': 'EF_IMPU', '6F06': 'EF_ARR', '6F07': 'EF_IST',
    '6F09': 'EF_P-CSCF', '6F3C': 'EF_SMS', '6F42': 'EF_SMSP', '6F43': 'EF_SMSS', '6F47': 'EF_SMSR',
    '6FAD': 'EF_AD', '6FD5': 'EF_GBABP', '6FD7': 'EF_GBANL', '6FDD': 'EF_NAFKCA', '6FE7': 'EF_UICCIARI',
}

CSIM_FILES = {
    '6F06': 'EF_ARR', '6F21': 'EF_CallCount', '6F22': 'EF_IMSI_M', '6F23': 'EF_IMSI_T', '6F24': 'EF_TMSI',
    '6F25': 'EF_AH', '6F26': 'EF_AOP', '6F27': 'EF_ALOC', '6F28': 'EF_CDMAHOME', '6F29': 'EF_ZNREGI',
    '6F2A': 'EF_SNREGI', '6F2B': 'EF_DISTREGI', '6F2C': 'EF_ACCOLC', '6F2D': 'EF_TERM', '6F2E': 'EF_SSCI',
    '6F2F': 'EF_ACP', '6F30': 'EF_PRL', '6F31': 'EF_RUIMID', '6F32': 'EF_CSIM_ST', '6F33': 'EF_SPC',
    '6F34': 'EF_OTAPASPC', '6F35': 'EF_NAMLOCK', '6F36': 'EF_OTA', '6F37': 'EF_SP', '6F38': 'EF_ESN_MEID_ME',
    '6F3A': 'EF_LI', '6F42': 'EF_USGIND', '6F43': 'EF_AD', '6F45': 'EF_MAXPRL', '6F46': 'EF_SPCS',
    '6F55': 'EF_MECRP', '6F70': 'EF_HOME_TAG', '6F71': 'EF_GROUP_TAG', '6F72': 'EF_SPECIFIC_TAG',
    '6F73': 'EF_CALL_PROMPT',
}

SUB_DF_FILES = {
    'DF_GSM-ACCESS': {'4F20': 'EF_Kc', '4F52': 'EF_KcGPRS', '4F63': 'EF_CPBCCH', '4F64': 'EF_InvScan'},
    'DF_5GS': {
        '4F01': 'EF_5GS3GPPLOCI', '4F02': 'EF_5GSN3GPPLOCI', '4F03': 'EF_5GS3GPPNSC',
        '4F04': 'EF_5GSN3GPPNSC', '4F05': 'EF_5GAUTHKEYS', '4F06': 'EF_UAC_AIC',
        '4F07': 'EF_SUCI_Calc_Info', '4F08': 'EF_OPL5G', '4F09': 'EF_SUPI_NAI', '4F0A': 'EF_Routing_Indicator',
    },
    'DF_PHONEBOOK': {'4F30': 'EF_PBR', '4F22': 'EF_PSC', '4F23': 'EF_CC', '4F24': 'EF_PUID'},
    'DF_GRAPHICS': {'4F20': 'EF_IMG', '4F01': 'EF_LAUNCH_SCWS'},
}

# Key material. Content is shown as [REDACTED] and compared only as match / mismatch.
SENSITIVE_PATH_SUFFIXES = {
    'ADF.USIM/6F08', 'ADF.USIM/6F09', 'ADF.USIM/6FE4', 'ADF.USIM/5F3B/4F20', 'ADF.USIM/5F3B/4F52',
    'ADF.USIM/5FC0/4F03', 'ADF.USIM/5FC0/4F04', 'ADF.USIM/5FC0/4F05', 'MF/7F20/6F20', 'MF/7F20/6F52',
}


def app_for_aid(aid: Optional[str]) -> Optional[str]:
    """USIM / ISIM / CSIM from an AID, by RID + application code."""
    if not aid:
        return None
    aid = aid.upper()
    for name, prefix in APP_AID_PREFIXES.items():
        if aid.startswith(prefix):
            return name
    if aid.startswith('A0000005591010FFFFFFFF89'):
        return 'ISD-R'
    return None


def file_name_for(key: str) -> str:
    """Best-known name for a canonical path, or '' when unknown."""
    parts = key.split('/')
    if not parts:
        return ''
    if len(parts) == 1:
        return parts[0].replace('.', '_') if parts[0].startswith(('ADF', 'MF')) else ''
    fid = parts[-1]
    root = parts[0]
    if len(parts) == 2:
        if root == 'MF':
            return MF_FILES.get(fid, '')
        if root == 'ADF.USIM':
            return USIM_FILES.get(fid, '')
        if root == 'ADF.ISIM':
            return ISIM_FILES.get(fid, '')
        if root == 'ADF.CSIM':
            return CSIM_FILES.get(fid, '')
        return ''
    if root == 'MF' and parts[1] == '7F10':
        if len(parts) == 3:
            return TELECOM_FILES.get(fid, '')
        sub = TELECOM_FILES.get(parts[2], '')
        return SUB_DF_FILES.get(sub, {}).get(fid, '')
    if root == 'ADF.USIM' and len(parts) == 3:
        sub = USIM_FILES.get(parts[1], '')
        return SUB_DF_FILES.get(sub, {}).get(fid, '')
    return ''


def known_children(key: str):
    """(EF ids, DF ids) the catalog scan probes under a DF or ADF."""
    if key == 'MF':
        table = MF_FILES
    elif key == 'MF/7F10':
        table = TELECOM_FILES
    elif key == 'ADF.USIM':
        table = USIM_FILES
    elif key == 'ADF.ISIM':
        table = ISIM_FILES
    elif key == 'ADF.CSIM':
        table = CSIM_FILES
    else:
        table = SUB_DF_FILES.get(file_name_for(key), {})
    efs = [fid for fid in table if fid[:2] not in ('7F', '5F')]
    dfs = [fid for fid in table if fid[:2] in ('7F', '5F')]
    return efs, dfs


def is_sensitive_key(key: str) -> bool:
    return any(key.upper().endswith(suffix.upper()) for suffix in SENSITIVE_PATH_SUFFIXES)


def canonical_key(record: Dict) -> str:
    """Derive a canonical path for a file record from dumps that only carry parent/file_id."""
    if record.get('key'):
        return record['key']
    fid = str(record.get('file_id') or '').upper()
    parent = str(record.get('parent') or '').upper()
    app = str(record.get('application') or '').upper()
    ftype = str(record.get('type') or '').upper()
    if fid == '3F00' or ftype == 'MF':
        return 'MF'
    if ftype == 'ADF' and app in ADF_FILE_IDS:
        return f'ADF.{app}'
    if app in ('USIM', 'ISIM', 'CSIM') or parent in ('7FD0', '7FFF', '7FB0', '7FC0'):
        if not app:
            app = {'7FD0': 'USIM', '7FFF': 'USIM', '7FB0': 'ISIM', '7FC0': 'CSIM'}[parent]
        if parent and parent not in ('7FD0', '7FFF', '7FB0', '7FC0', '3F00'):
            return f'ADF.{app}/{parent}/{fid}'
        return f'ADF.{app}/{fid}'
    if parent in ('', '3F00'):
        return f'MF/{fid}'
    return f'MF/{parent}/{fid}'
