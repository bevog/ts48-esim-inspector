"""Read-only card walk: files come back from the reader, secrets stay out of logs."""

import json
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from card_reader import (
    CardAuth,
    UiccReader,
    _encode_verify_payload,
    inventory_rows,
    normalize_auth,
    parse_adm_ref,
    read_profile_from_card,
)
from comparator import ComparisonStatus, compare_profile
from reference_loader import load_reference
from reporter import generate_inventory_report


USIM_AID = bytes.fromhex("A0000000871002FF33FF0189")
ISIM_AID = bytes.fromhex("A0000000871004FF49FF0589")
KEY_BYTES = bytes.fromhex("A5" * 16)


def _fcp_df(fid, aid=b""):
    body = bytes([0x82, 0x02, 0x78, 0x21, 0x83, 0x02, (fid >> 8) & 0xFF, fid & 0xFF])
    if aid:
        body += bytes([0x84, len(aid)]) + aid
    return bytes([0x62, len(body)]) + body


def _fcp_transparent(fid, size):
    body = bytes([
        0x82, 0x02, 0x41, 0x21,
        0x83, 0x02, (fid >> 8) & 0xFF, fid & 0xFF,
        0x80, 0x02, (size >> 8) & 0xFF, size & 0xFF,
    ])
    return bytes([0x62, len(body)]) + body


def _fcp_linear(fid, record_size, count):
    body = bytes([
        0x82, 0x05, 0x42, 0x21,
        (record_size >> 8) & 0xFF, record_size & 0xFF, count,
        0x83, 0x02, (fid >> 8) & 0xFF, fid & 0xFF,
    ])
    return bytes([0x62, len(body)]) + body


def _dir_record(aid, label):
    label_bytes = label.encode("ascii")
    inner = bytes([0x4F, len(aid)]) + aid + bytes([0x50, len(label_bytes)]) + label_bytes
    record = bytes([0x61, len(inner)]) + inner
    return record.ljust(48, b"\xff")


class FakeCard:
    """Small UICC used to prove the reader never sends a write."""

    # Files gated by VERIFY key ref (ETSI-style P2).
    PROTECTED = {
        ("USIM", 0x6F08): 0x01,  # PIN1
        ("ISIM", 0x6F07): 0x0A,  # ADM1
    }

    def __init__(self, *, accept_wrong: bool = False):
        self.seen = []
        self.verified = {}  # channel -> set of key refs
        self.accept_wrong = accept_wrong
        self.df = {0: "MF"}
        self.selected = {}
        self.files = self._files()

    def _files(self):
        pnn = b"\xff" * 20
        return {
            ("MF", 0x2FE2): ("transparent", b"\x98\x88\x10\x10\x10\x10\x10\x10\x10\x10"),
            ("MF", 0x2F00): ("linear", [_dir_record(USIM_AID, "USIM"), _dir_record(ISIM_AID, "ISIM")]),
            ("USIM", 0x6F3E): ("transparent", b"\xff\xff"),
            ("USIM", 0x6F3F): ("transparent", b"\xff\xff"),
            ("USIM", 0x6F07): ("transparent", b"\x08\x49\x10\x10\x10\x32\x54\x76\x98"),
            ("USIM", 0x6F08): ("transparent", KEY_BYTES),
            ("USIM", 0x6FC5): ("linear", [pnn for _ in range(5)]),
            ("ISIM", 0x6F02): ("transparent", b"\x80\x01\x61"),
            ("ISIM", 0x6F07): ("transparent", b"\xff"),
        }

    def transmit(self, apdu):
        apdu = [int(byte) & 0xFF for byte in apdu]
        self.seen.append(apdu)
        cla, ins, p1, p2 = apdu[:4]
        channel = cla & 0x03
        rest = apdu[4:]

        if ins == 0xA4:
            data = rest[1:1 + rest[0]] if rest else []
            return self._select(channel, p1, data)
        if ins == 0xB0:
            offset = (p1 << 8) | p2
            le = rest[0] if rest else 0
            return self._read_binary(channel, offset, le)
        if ins == 0xB2:
            le = rest[0] if rest else 0
            return self._read_record(channel, p1, le)
        if ins == 0x70:
            if p1 == 0x00:
                self.df[1] = "MF"
                return [0x01], 0x90, 0x00
            return [], 0x90, 0x00
        if ins == 0x20:
            return self._verify(channel, p1, p2, rest)
        if ins == 0xC0:
            return [], 0x90, 0x00
        return [], 0x6D, 0x00

    def _verify(self, channel, p1, p2, rest):
        if p1 != 0x00 or p2 not in {0x01, 0x02, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E}:
            return [], 0x6A, 0x86
        if not rest or rest[0] != 0x08:
            return [], 0x67, 0x00
        if self.accept_wrong:
            return [], 0x63, 0xC2
        self.verified.setdefault(channel, set()).add(p2)
        return [], 0x90, 0x00

    def _select(self, channel, p1, data):
        if p1 == 0x04:
            aid = bytes(data)
            if aid == ISIM_AID and channel == 0:
                return [], 0x69, 0x85
            if aid == USIM_AID:
                self.df[channel] = "USIM"
                self.selected[channel] = None
                return list(_fcp_df(0x7FD0, aid)), 0x90, 0x00
            if aid == ISIM_AID:
                self.df[channel] = "ISIM"
                self.selected[channel] = None
                return list(_fcp_df(0x7FB0, aid)), 0x90, 0x00
            return [], 0x6A, 0x82

        if len(data) != 2:
            return [], 0x6A, 0x86
        fid = (data[0] << 8) | data[1]
        if fid == 0x3F00:
            self.df[channel] = "MF"
            self.selected[channel] = None
            return list(_fcp_df(0x3F00)), 0x90, 0x00
        if fid == 0x7F10 and self.df.get(channel) == "MF":
            return [], 0x6A, 0x82

        key = (self.df.get(channel, "MF"), fid)
        if key not in self.files:
            return [], 0x6A, 0x82
        self.selected[channel] = key
        kind, payload = self.files[key]
        if kind == "transparent":
            return list(_fcp_transparent(fid, len(payload))), 0x90, 0x00
        return list(_fcp_linear(fid, len(payload[0]), len(payload))), 0x90, 0x00

    def _read_binary(self, channel, offset, le):
        key = self.selected.get(channel)
        if not key or key not in self.files:
            return [], 0x69, 0x86
        needed = self.PROTECTED.get(key)
        if needed is not None and needed not in self.verified.get(channel, set()):
            return [], 0x69, 0x82
        kind, payload = self.files[key]
        if kind != "transparent":
            return [], 0x69, 0x81
        if offset > len(payload):
            return [], 0x6B, 0x00
        if le == 0:
            le = 256
        chunk = payload[offset:offset + le]
        return list(chunk), 0x90, 0x00

    def _read_record(self, channel, number, le):
        key = self.selected.get(channel)
        if not key or key not in self.files:
            return [], 0x69, 0x86
        kind, payload = self.files[key]
        if kind != "linear":
            return [], 0x69, 0x81
        if number < 1 or number > len(payload):
            return [], 0x6A, 0x83
        record = payload[number - 1]
        if le not in (0, len(record)):
            return [], 0x6C, len(record)
        return list(record), 0x90, 0x00


def test_card_read_retrieves_profile_and_never_writes():
    card = FakeCard()
    profile = read_profile_from_card(card, reference=load_reference(), pin="1234")

    forbidden = {0xD0, 0xD6, 0xDC, 0xE0, 0xE4, 0xE6, 0x24, 0x2C, 0x04, 0x44}
    sent = {apdu[1] for apdu in card.seen}
    assert sent.isdisjoint(forbidden)

    gid1 = profile.get_file("6F3E", parent="7FD0")
    assert gid1 is not None
    assert gid1["read_status"] == "ok"
    assert gid1["structure"] == "transparent"
    assert gid1["length"] == 2
    assert gid1["content_hex"] == "FFFF"

    pnn = profile.get_file("6FC5", parent="7FD0")
    assert pnn["structure"] == "linear_fixed"
    assert pnn["num_records"] == 5
    assert pnn["record_size"] == 20
    assert pnn["access_type"] == "RECORD"
    assert set(pnn["content_hex"]) == {"F"}

    # Absent OPL is missing, not an all-FF match.
    assert profile.get_file("6FC6", parent="7FD0") is None
    opl = next(item for item in profile.file_records if item["file_id"] == "6FC6")
    assert opl["read_status"] == "missing"

    isim = profile.get_application("ISIM")
    assert isim["selected"] is True
    assert isim["channel"] == 1
    assert isim["logical_channel_ok"] is True
    assert isim["in_ef_dir"] is True
    assert profile.get_file("6F02", parent="7FB0")["read_status"] == "ok"

    usim = profile.get_application("USIM")
    assert usim["channel"] == 0
    assert usim["in_ef_dir"] is True

    log = "\n".join(profile.raw_data["command_log"])
    assert "1234" not in log
    assert "12 34" not in log
    assert "data hidden" in log

    keys = profile.get_file("6F08", parent="7FD0")
    assert keys["content_hex"] == KEY_BYTES.hex().upper()
    exported = next(row for row in inventory_rows(profile) if row["File_ID"] == "6F08")
    assert exported["Content"] == "[REDACTED]"

    blob = json.dumps(profile.raw_data)
    assert "1234" not in blob
    assert KEY_BYTES.hex().upper() not in blob

    comparison = compare_profile(load_reference(), profile)
    assert comparison.get_file_comparison("EF_GID1").status == ComparisonStatus.MATCH
    assert comparison.get_file_comparison("EF_PNN").status == ComparisonStatus.MATCH
    assert comparison.get_file_comparison("EF_OPL").status == ComparisonStatus.MISSING


def test_reader_refuses_write_apdu():
    reader = UiccReader(FakeCard())
    with pytest.raises(RuntimeError):
        reader.tx([0x00, 0xD6, 0x00, 0x00, 0x01, 0xFF])


def test_inventory_export_redacts_key_file():
    profile = read_profile_from_card(FakeCard(), reference=load_reference(), pin="1234")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "inventory.csv"
        generate_inventory_report(profile, str(path))
        text = path.read_text(encoding="utf-8")
    assert "A5" * 16 not in text
    assert "[REDACTED]" in text
    assert "FFFF" in text


def test_encode_verify_payload_pin_and_adm():
    assert _encode_verify_payload("1234", kind="pin") == [0x12, 0x34, 0xFF, 0xFF]
    assert _encode_verify_payload("0123456789ABCDEF", kind="adm") == [
        0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xEF]
    with pytest.raises(ValueError):
        _encode_verify_payload("12", kind="pin")
    assert parse_adm_ref("0x0B") == 0x0B
    assert parse_adm_ref("0C") == 0x0C
    with pytest.raises(ValueError):
        parse_adm_ref("0x01")
    auth = normalize_auth(pin="1234", pin2="5678", adm="0123456789ABCDEF", adm_ref="0x0A")
    assert auth == CardAuth(pin="1234", pin2="5678", adm="0123456789ABCDEF", adm_ref=0x0A)


def test_adm_unlocks_adm_protected_file():
    card = FakeCard()
    profile = read_profile_from_card(
        card, reference=load_reference(), pin="1234", adm="0123456789ABCDEF", adm_ref="0x0A")
    keys = profile.get_file("6F08", parent="7FD0")
    assert keys["read_status"] == "ok"
    isim_imp = profile.get_file("6F07", parent="7FB0")
    assert isim_imp is not None
    assert isim_imp["read_status"] == "ok"
    assert isim_imp["content_hex"] == "FF"
    verify_apdus = [apdu for apdu in card.seen if apdu[1] == 0x20]
    refs = {apdu[3] for apdu in verify_apdus}
    assert 0x01 in refs and 0x0A in refs
    log = "\n".join(profile.raw_data["command_log"])
    assert "0123456789ABCDEF" not in log
    assert "data hidden" in log


def test_pin2_verify_is_sent_and_secrets_stay_hidden():
    card = FakeCard()
    profile = read_profile_from_card(card, reference=load_reference(), pin2="5678")
    verify_apdus = [apdu for apdu in card.seen if apdu[1] == 0x20]
    assert verify_apdus
    assert all(apdu[2] == 0x00 and apdu[3] == 0x02 for apdu in verify_apdus)
    blob = json.dumps(profile.raw_data)
    assert "5678" not in blob
    keys = profile.get_file("6F08", parent="7FD0")
    assert keys["read_status"] == "access_denied"


def test_failed_verify_leaves_protected_file_unread():
    card = FakeCard(accept_wrong=True)
    profile = read_profile_from_card(card, reference=load_reference(), pin="1234")
    keys = profile.get_file("6F08", parent="7FD0")
    assert keys["read_status"] == "access_denied"
    assert any("tries remaining" in note for note in profile.warnings)
