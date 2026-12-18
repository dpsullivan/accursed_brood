"""Shared Breath of Fire III text decoding and defensive FIRST.EMI help-text extraction.

Verified against US ``BOF3_1.1`` ("Ginseng"). US ``BOF3_1.0`` ("Vodka Shot") is not
yet validated; ``extract_first_emi_help_strings`` validates table structure and
sentinel entries defensively and degrades cleanly if a table cannot be verified.
"""

from __future__ import annotations

import struct
from typing import Any, Dict, List, Mapping, Optional, Tuple

FIRST_EMI_HELP_TABLE_V11_OFFSET = 0x3CE94
FIRST_EMI_TARGET_ADDR = 0x8001A000
FIRST_EMI_TARGET_TYPE = 0x08

# Custom non-ASCII glyph mappings verified across all 455 BOF3_1.1 FIRST.EMI help strings.
BOF3_HELP_CHARMAP: Dict[int, str] = {
    0x3A: "(",
    0x3B: ")",
    0x3C: ",",
    0x3D: "-",
    0x3E: ".",
    0x40: ":",
    0x5C: "?",
    0x5D: "!",
    0x81: "\u00d7",  # multiplication sign '×' (e.g. Pwr×2)
    0x8B: "+",
    0x8D: "&",
    0x8E: "'",
    0x8F: ":",
    0x91: ",",
    0x93: "%",
    0xFF: " ",
}

# Ability names use a slightly different subset (literal '-' / ':' etc. are rare, 0x3D is '-').
BOF3_NAME_CHARMAP: Dict[int, str] = {
    0x3D: "-",
    0x8B: "+",
    0x8D: "&",
    0x8E: "'",
    0x8F: ":",
    0xFF: " ",
}

_SENTINEL_CHECKS: Tuple[Tuple[int, str], ...] = (
    (0x0D0, "heal"),
    (0x0E6, "flame"),
)

ITEM_HELP_SENTINELS: Tuple[Tuple[int, str], ...] = (
    (0x001, "hp"),
    (0x019, "power"),
    (0x033, "pwr"),
    (0x077, "def"),
)


def has_item_help_sentinels(strings: Mapping[int, str]) -> bool:
    """Return True when ``strings`` contains verified item/equipment help entries."""
    if not strings:
        return False
    for idx, expected_sub in ITEM_HELP_SENTINELS:
        text = str(strings.get(idx, "")).lower()
        if expected_sub not in text:
            return False
    return True


def _raw_field(obj: Any, attr: str, *, vanilla: bool) -> Any:
    old_data = getattr(obj, "old_data", None)
    if vanilla and isinstance(old_data, Mapping) and attr in old_data:
        return old_data[attr]
    return getattr(obj, attr, None)


def extract_item_help_id(obj: Any, item_type: int, *, vanilla: bool = False) -> int:
    """Extract the 16-bit ``FIRST.EMI`` help-text ID from an Item/Gear TableObject.

    Verified byte mappings in US ``BOF3_1.1`` ``BIN/ETC/GAME.EMI``:
      - ``0`` (``ItemObject``): ``unknown[1..2]`` LE uint16
      - ``1`` (``WeaponObject``): ``unknown3[1..2]`` LE uint16
      - ``2`` (``ArmorObject``): ``unknown2[1..2]`` LE uint16
      - ``3`` (``AccessoryObject``): ``unknown2[0..1]`` LE uint16
      - ``4`` (``KeyItemObject``): ``unknown[0..1]`` LE uint16
    """
    explicit = _raw_field(obj, "description_id", vanilla=vanilla)
    if isinstance(explicit, int) and not isinstance(explicit, bool):
        return explicit & 0xFFFF

    if item_type == 0:
        seq = _raw_field(obj, "unknown", vanilla=vanilla)
        offset = 1
    elif item_type == 1:
        seq = _raw_field(obj, "unknown3", vanilla=vanilla)
        offset = 1
    elif item_type == 2:
        seq = _raw_field(obj, "unknown2", vanilla=vanilla)
        offset = 1
    elif item_type == 3:
        seq = _raw_field(obj, "unknown2", vanilla=vanilla)
        offset = 0
    elif item_type == 4:
        seq = _raw_field(obj, "unknown", vanilla=vanilla)
        offset = 0
    else:
        return 0

    if not seq or len(seq) < offset + 2:
        return 0
    try:
        lo = int(seq[offset]) & 0xFF
        hi = int(seq[offset + 1]) & 0xFF
    except (TypeError, ValueError, IndexError):
        return 0
    return lo | (hi << 8)


def resolve_item_help_text(
    obj: Any,
    item_type: int,
    help_strings: Mapping[int, str],
    *,
    vanilla: bool = False,
) -> Tuple[Optional[str], Optional[str]]:
    """Resolve ``(description_id_hex, description_text)`` for an item/equipment object."""
    raw_id = extract_item_help_id(obj, item_type, vanilla=vanilla)
    if not raw_id:
        return None, None
    desc_id = f"0x{raw_id:04X}"
    idx = raw_id & 0x0FFF
    text = str(help_strings.get(idx, "")).strip() if help_strings else ""
    return desc_id, (text or None)


def decode_bof3_help_str(raw: bytes) -> str:
    """Decode a null-terminated BoF3 ``FIRST.EMI`` help-text byte string cleanly."""
    if not raw:
        return ""
    out: List[str] = []
    i = 0
    length = len(raw)
    while i < length:
        b = raw[i]
        if b == 0x00:
            break
        # Color/control sequences (rare in help text, present in other BoF3 strings)
        if b == 0x05 and i + 1 < length:
            i += 2
            continue
        if b in (0x01, 0x06):
            if b == 0x01:
                out.append(" ")
            i += 1
            continue
        if b in BOF3_HELP_CHARMAP:
            out.append(BOF3_HELP_CHARMAP[b])
        elif 0x20 <= b < 0x7F:
            out.append(chr(b))
        # Ignore unknown control bytes rather than emitting garbled glyphs
        i += 1
    return " ".join("".join(out).split()).strip()


def decode_bof3_name(raw: bytes) -> str:
    """Decode a fixed-width BoF3 ability/item/character name byte slice."""
    if not raw:
        return ""
    out: List[str] = []
    for b in raw:
        if b == 0x00:
            break
        if b in BOF3_NAME_CHARMAP:
            out.append(BOF3_NAME_CHARMAP[b])
        elif 0x20 <= b < 0x7F:
            out.append(chr(b))
    return "".join(out).strip()


def parse_emi_subentries(blob: bytes) -> List[Dict[str, int]]:
    """Parse an EMI container header into sector-aligned sub-entry bounds.

    Returns an empty list if ``blob`` does not look like a valid EMI archive.
    """
    if not blob or len(blob) < 0x800:
        return []
    count = struct.unpack_from("<I", blob, 0)[0]
    if count == 0 or count > 120 or 16 + count * 16 > 0x800:
        return []

    entries: List[Dict[str, int]] = []
    pos = 0x800
    for idx in range(count):
        sz, addr, typ, unk = struct.unpack_from("<4I", blob, 16 + idx * 16)
        if sz == 0 or pos + sz > len(blob):
            return []
        entries.append(
            {
                "index": idx,
                "offset": pos,
                "size": sz,
                "end": pos + sz,
                "addr": addr,
                "type": typ,
                "unk": unk,
            }
        )
        pos += ((sz + 0x7FF) // 0x800) * 0x800
    return entries


def _validate_help_table(
    blob: bytes, tbl_off: int, max_end: int
) -> Optional[List[int]]:
    """Validate that ``tbl_off`` starts a monotonic uint16 LE help-text pointer table."""
    if tbl_off < 0 or tbl_off + 4 > max_end:
        return None
    first_ptr = struct.unpack_from("<H", blob, tbl_off)[0]
    if first_ptr < 600 or first_ptr > 4096 or (first_ptr % 2) != 0:
        return None
    if tbl_off + first_ptr >= max_end:
        return None

    count = first_ptr // 2
    ptrs = list(struct.unpack_from(f"<{count}H", blob, tbl_off))
    for i in range(count - 1):
        if ptrs[i] > ptrs[i + 1]:
            return None
    if ptrs[-1] > (max_end - tbl_off):
        return None

    for sentinel_idx, expected_sub in _SENTINEL_CHECKS:
        if sentinel_idx >= count:
            return None
        str_start = tbl_off + ptrs[sentinel_idx]
        if str_start >= max_end:
            return None
        nul_pos = blob.find(b"\x00", str_start, max_end)
        if nul_pos < 0:
            return None
        decoded = decode_bof3_help_str(blob[str_start:nul_pos]).lower()
        if expected_sub not in decoded:
            return None

    return ptrs


def _extract_from_table(
    blob: bytes, tbl_off: int, ptrs: List[int], max_end: int
) -> Dict[int, str]:
    strings: Dict[int, str] = {}
    for idx, rel in enumerate(ptrs):
        start = tbl_off + rel
        if start >= max_end:
            continue
        nul_pos = blob.find(b"\x00", start, max_end)
        if nul_pos < 0:
            nul_pos = max_end
        strings[idx] = decode_bof3_help_str(blob[start:nul_pos])
    return strings


def extract_first_emi_help_strings(
    first_emi_blob: Optional[bytes],
) -> Tuple[Dict[int, str], Dict[str, Any]]:
    """Defensively locate and decode the ``FIRST.EMI`` help-text pointer table.

    Never raises on malformed, truncated, or unvalidated ROM revisions; instead
    returns an empty mapping and ``meta["found"] = False``.
    """
    if not first_emi_blob:
        return {}, {
            "found": False,
            "table_offset": None,
            "entry_count": 0,
            "status": "unavailable",
        }

    blob = bytes(first_emi_blob)
    subentries = parse_emi_subentries(blob)

    # Fast path: verified BOF3_1.1 offset
    if subentries:
        for sub in subentries:
            if sub["offset"] <= FIRST_EMI_HELP_TABLE_V11_OFFSET < sub["end"]:
                ptrs = _validate_help_table(
                    blob, FIRST_EMI_HELP_TABLE_V11_OFFSET, sub["end"]
                )
                if ptrs is not None:
                    return _extract_from_table(
                        blob, FIRST_EMI_HELP_TABLE_V11_OFFSET, ptrs, sub["end"]
                    ), {
                        "found": True,
                        "table_offset": f"0x{FIRST_EMI_HELP_TABLE_V11_OFFSET:X}",
                        "entry_count": len(ptrs),
                        "status": "verified_offset",
                    }
    else:
        # Synthetic raw buffer (e.g. unit test without EMI container header)
        for cand in (FIRST_EMI_HELP_TABLE_V11_OFFSET, 0):
            ptrs = _validate_help_table(blob, cand, len(blob))
            if ptrs is not None:
                return _extract_from_table(blob, cand, ptrs, len(blob)), {
                    "found": True,
                    "table_offset": f"0x{cand:X}",
                    "entry_count": len(ptrs),
                    "status": "verified_offset",
                }

    # Structural scan across EMI sub-entries (supports shifted v1.0/other revisions)
    search_ranges: List[Tuple[int, int]] = []
    if subentries:
        prioritized = sorted(
            subentries,
            key=lambda s: (
                0 if (s["type"] == FIRST_EMI_TARGET_TYPE or s["addr"] == FIRST_EMI_TARGET_ADDR) else 1,
                s["index"],
            ),
        )
        for sub in prioritized:
            if sub["size"] >= 4096:
                search_ranges.append((sub["offset"], sub["end"]))
    else:
        search_ranges.append((0, len(blob)))

    for r_start, r_end in search_ranges:
        for cand in range(r_start, max(r_start, r_end - 600), 2):
            ptrs = _validate_help_table(blob, cand, r_end)
            if ptrs is not None:
                return _extract_from_table(blob, cand, ptrs, r_end), {
                    "found": True,
                    "table_offset": f"0x{cand:X}",
                    "entry_count": len(ptrs),
                    "status": "scanned_signature",
                }

    return {}, {
        "found": False,
        "table_offset": None,
        "entry_count": 0,
        "status": "signature_not_found",
    }
