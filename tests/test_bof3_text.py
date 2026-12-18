"""Zero-ROM unit tests for BoF3 text decoding, FIRST.EMI extraction, and Layer 3 mechanics."""

from __future__ import annotations

import json
import struct
import unittest
from pathlib import Path

from genepool.bof3_text import (
    FIRST_EMI_HELP_TABLE_V11_OFFSET,
    decode_bof3_help_str,
    decode_bof3_name,
    extract_first_emi_help_strings,
    extract_item_help_id,
    has_item_help_sentinels,
    resolve_item_help_text,
)


def _build_synthetic_help_table(overrides: dict[int, bytes] | None = None) -> bytes:
    """Build a valid 455-entry uint16 LE pointer table + null-terminated strings."""
    count = 455
    entries: dict[int, bytes] = {
        0x0D0: b"Heal\xfflight\xffwounds\xffon\xffone\xfftarget",
        0x0E6: b"Flame\xffattack\xffvs\xffone\xfftarget",
        0x0E3: b"Lower\xffone\xfftarget\x8es\xffAgil",
        0x0E2: b"Flame\x8dwind\xffattack\xffvs\xffone\xfftarget",
        0x10E: b"Holy\xffattack\xffvs\xffone\xfftarget\x91\xffPwr\x812",
    }
    if overrides:
        entries.update(overrides)

    str_blob = bytearray()
    ptrs: list[int] = []
    header_size = count * 2
    for idx in range(count):
        ptrs.append(header_size + len(str_blob))
        payload = entries.get(idx, b"Placeholder\xfftext")
        str_blob.extend(payload)
        str_blob.append(0x00)

    tbl = bytearray()
    for p in ptrs:
        tbl.extend(struct.pack("<H", p))
    tbl.extend(str_blob)
    return bytes(tbl)


def _wrap_in_emi_archive(sub11_payload: bytes, prefix_pad: int = 0) -> bytes:
    """Build a minimal 14-entry EMI archive with payload in sub-entry 11."""
    sub_count = 14
    header = bytearray(0x800)
    struct.pack_into("<I", header, 0, sub_count)

    body = bytearray()
    for i in range(sub_count):
        if i == 11:
            payload = (b"\x00" * prefix_pad) + sub11_payload
            addr = 0x8001A000
            typ = 0x08
        else:
            payload = b"\x11" * 16
            addr = 0x00000001
            typ = 0x00000000
        struct.pack_into("<4I", header, 16 + i * 16, len(payload), addr, typ, 0)
        aligned = ((len(payload) + 0x7FF) // 0x800) * 0x800
        body.extend(payload)
        body.extend(b"\x00" * (aligned - len(payload)))
    return bytes(header + body)


class TestBof3TextAndMechanics(unittest.TestCase):
    def test_decode_bof3_help_str_all_custom_bytes(self) -> None:
        raw = (
            b"Earthquake\x3aattack\xffvs\xffall\xfftargets\x3b\x91"
            b"\xffPwr\x812\xff\x8d\xff100\x93\xffuser\x8es\xffHP\x3d1\x3e\x5c\x5d\x00ignored"
        )
        decoded = decode_bof3_help_str(raw)
        self.assertEqual(
            decoded,
            "Earthquake(attack vs all targets), Pwr\u00d72 & 100% user's HP-1.?!",
        )
        self.assertEqual(decode_bof3_name(b"Mind\x8es\xffEye\x00\xff"), "Mind's Eye")

    def test_extract_first_emi_verified_offset_and_shifted_scan(self) -> None:
        tbl = _build_synthetic_help_table()

        # 1. Exact v1.1 offset inside raw buffer
        raw_v11 = (b"\x00" * FIRST_EMI_HELP_TABLE_V11_OFFSET) + tbl
        strings, meta = extract_first_emi_help_strings(raw_v11)
        self.assertTrue(meta["found"])
        self.assertEqual(meta["status"], "verified_offset")
        self.assertEqual(strings[0x0D0], "Heal light wounds on one target")
        self.assertEqual(strings[0x0E3], "Lower one target's Agil")
        self.assertEqual(strings[0x0E2], "Flame&wind attack vs one target")
        self.assertEqual(strings[0x10E], "Holy attack vs one target, Pwr\u00d72")

        # 2. Shifted EMI sub-entry (simulating an unvalidated/relocated revision)
        emi = _wrap_in_emi_archive(tbl, prefix_pad=0x220)
        strings_shifted, meta_shifted = extract_first_emi_help_strings(emi)
        self.assertTrue(meta_shifted["found"])
        self.assertEqual(meta_shifted["status"], "scanned_signature")
        self.assertEqual(strings_shifted[0x0E6], "Flame attack vs one target")

    def test_extract_first_emi_graceful_fallback(self) -> None:
        for bad in (None, b"", b"not an emi archive", b"\xff" * 4096):
            strings, meta = extract_first_emi_help_strings(bad)
            self.assertEqual(strings, {})
            self.assertFalse(meta["found"])

    def test_ability_mechanics_json_has_no_mutable_rom_fields(self) -> None:
        mech_path = Path(__file__).resolve().parent.parent / "data" / "ability_mechanics.json"
        self.assertTrue(mech_path.exists())
        payload = json.loads(mech_path.read_text(encoding="utf-8"))
        abilities = payload["abilities"]
        self.assertGreaterEqual(len(abilities), 120)

        forbidden_keys = {
            "ap", "cost", "power", "power_raw", "element", "elements",
            "target", "targeting", "usability", "examinable", "category",
            "learn_tier", "flags",
        }
        required_keys = {"formula_class", "formula", "scaling", "hits", "effects", "notes", "validated"}
        for slug, entry in abilities.items():
            self.assertTrue(required_keys.issubset(entry.keys()), f"{slug} missing required keys")
            overlap = forbidden_keys.intersection(entry.keys())
            self.assertFalse(overlap, f"{slug} duplicates mutable ROM keys: {overlap}")
            self.assertIsInstance(entry["effects"], list)

        self.assertEqual(abilities["blizzard"]["formula_eval"], "magic_int")
        self.assertIn("INT × Power / 100", abilities["blizzard"]["formula"])
        self.assertEqual(abilities["heal"]["formula_eval"], "magic_heal")
        self.assertEqual(abilities["slow"]["formula_eval"], "stat_debuff")
        self.assertEqual(abilities["might"]["formula_eval"], "stat_buff")
        self.assertIn("Auto-Crit", abilities["shadowwalk"]["formula"])
        self.assertIn("Current HP", abilities["kaiserbreath"]["formula"])

    def test_item_help_id_extraction_and_sentinels(self) -> None:
        class _StubObj:
            def __init__(self, **kwargs):
                self.old_data = dict(kwargs)
                for k, v in kwargs.items():
                    setattr(self, k, v)

        # Item (type 0): unknown[1..2] -> 0x4002
        item = _StubObj(unknown=[0x00, 0x02, 0x40])
        self.assertEqual(extract_item_help_id(item, 0), 0x4002)
        # Weapon (type 1): unknown3[1..2] -> 0x403B
        wpn = _StubObj(unknown3=[0x00, 0x3B, 0x40])
        self.assertEqual(extract_item_help_id(wpn, 1), 0x403B)
        # Armor (type 2): unknown2[1..2] -> 0x4077
        arm = _StubObj(unknown2=[0x00, 0x77, 0x40])
        self.assertEqual(extract_item_help_id(arm, 2), 0x4077)
        # Accessory (type 3): unknown2[0..1] -> 0x4019
        acc = _StubObj(unknown2=[0x19, 0x40])
        self.assertEqual(extract_item_help_id(acc, 3), 0x4019)
        # KeyItem (type 4): unknown[0..1] -> 0x41C5
        key = _StubObj(unknown=[0xC5, 0x41, 0x00, 0x00])
        self.assertEqual(extract_item_help_id(key, 4), 0x41C5)

        help_map = {
            0x001: "Restores 20HP",
            0x002: "Restores 40HP",
            0x019: "Raises Power",
            0x033: "Pwr4 Wgt1",
            0x03B: "Pwr38 Wgt4 Property: Flame",
            0x077: "Def2 Wgt3",
            0x1C5: "Unlimited use of Skill Notes",
        }
        self.assertTrue(has_item_help_sentinels(help_map))
        self.assertFalse(has_item_help_sentinels({0x001: "Restores 20HP"}))
        self.assertEqual(
            resolve_item_help_text(wpn, 1, help_map, vanilla=True),
            ("0x403B", "Pwr38 Wgt4 Property: Flame"),
        )
        self.assertEqual(
            resolve_item_help_text(key, 4, help_map, vanilla=True),
            ("0x41C5", "Unlimited use of Skill Notes"),
        )


if __name__ == "__main__":
    unittest.main()
