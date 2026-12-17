"""Pure-stdlib Breath of Fire III PSX monster sprite and animation extractor.

Decodes enemy sprites and multi-frame battle animations directly from a PSX
Mode 2/2352 ``.bin`` disc image into horizontal sprite-sheet PNGs and a
Companion Wiki manifest (``manifest.json`` + classic ``manifest.js``) under
``output/sprites/<rom_version>/``.

Usage:
    python -m genepool.bof3_sprites "roms/Breath of Fire III (v1.1) (Track 1).bin"
    python -m genepool.bof3_sprites "roms/Breath of Fire III (v1.1) (Track 1).bin" --force
"""

from __future__ import annotations

import argparse
from array import array
from collections import defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import re
import struct
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple
import zlib

from .bof3_text import extract_first_emi_help_strings
from .schema import REPO_ROOT

SPRITES_SCHEMA_VERSION = 1
DEFAULT_OUTPUT_DIR = REPO_ROOT / "output"

# PSX executable & area program addresses (verified on US SLUS-004.22)
EXE_SPRITE_SIZES_ADDR = 0x8017F53C
EXE_AREA_LOADS_ADDR = 0x8017F974
AREA_PROGRAM_BASE = 0x801F2C00
EXE_MAGIC = b"PS-X EXE"
EXE_TEXT_ADDR_OFF = 0x18
EXE_TEXT_START = 0x800
AREA_COUNT = 200

# PSX VRAM & palette arena constants
VRAM_WIDTH = 1024
VRAM_HEIGHT = 512
ARENA_BASE = 0x80033800
ARENA_BYTES = 0x4000
ARENA_WORDS = ARENA_BYTES // 2
ARENA_VRAM_ROW = 480
ARENA_ROW_WORDS = 256
RESET_CLEAR_START_ROW = 28
RESET_CLEAR_END_ROW = 32
UPLOAD_RECT_SIDE = 32
UPLOAD_RECT_WORDS = UPLOAD_RECT_SIDE * UPLOAD_RECT_SIDE
UPLOAD_RECT_BYTES = UPLOAD_RECT_WORDS * 2
UPLOAD_X_LIMIT = 1001
UPLOAD_Y_LIMIT = 501

# PS1 VSync(2) NTSC frame timing (~33.3667 ms per tick)
TICK_MS = 2002.0 / 60.0
JUMP_OPCODE = 0x80
MAX_BOSS_ANIMS = 10

SPRITE_SIZES_DEFAULT: Tuple[Tuple[int, int], ...] = tuple(
    (((i % 4) + 1) * 8, ((i // 4) + 1) * 8) for i in range(16)
)

# Record byte lengths for Area_RunSetupStream (indexed by high nibble of byte 0)
SETUP_RECORD_LENGTHS: Tuple[int, ...] = (
    0x11, 0x10, 0x13, 0x12, 0x11, 0x12, 0x10, 0x11,
    0x0C, 0x0D, 0x0E, 0x0E, 0x02, 0x04, 0x07, 0x00,
)

NORMAL_SLOT_LABELS: Dict[int, str] = {
    0: "Idle",
    1: "Idle (Back)",
    2: "Attack",
    3: "Attack (Back)",
    4: "Hurt",
    5: "Hurt (Back)",
    6: "Special",
    7: "Special (Back)",
}

_SAFE_ID_RE = re.compile(r"[^a-zA-Z0-9_.-]+")
_DUMMY_NAMES = frozenset({"", "nothing", "noting", "none"})
_SECTOR_STRIDE = 0x930
_SECTOR_USER_SIZE = 0x800
_MONSTER_CHAR_MAP: Dict[int, str] = {
    0x3D: "-",
    0x3E: ".",
    0x8B: "+",
    0x8D: "&",
    0x8E: "'",
    0x8F: ":",
    0xFF: " ",
}


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", str(text).strip().lower()).strip("_")
    return cleaned or "unknown"


def _safe_filename(token: str) -> str:
    cleaned = _SAFE_ID_RE.sub("_", str(token).strip())
    return cleaned.strip("._") or "unknown"


def _wrap_sprites_script(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    encoded = raw.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return (
        f"(function(){{var d={encoded};"
        "var w=window.__ACCURSED_BROOD_WIKI__=window.__ACCURSED_BROOD_WIKI__||{};"
        "if(typeof w.registerSprites==='function'){w.registerSprites(d);}"
        "else{w._queue=w._queue||[];w._queue.push(['registerSprites',d]);}"
        "})();\n"
    )


@dataclass(frozen=True)
class EmiEntry:
    index: int
    offset: int
    size: int
    addr: int
    first4: int
    file_type: int


@dataclass(frozen=True)
class EnemySlot:
    slot: int
    name: str
    level: int
    hp: int
    enemy_id: int
    scene_id: int


@dataclass(frozen=True)
class SceneRecord:
    scene_id: int
    clut_select: int
    texture_page: int
    texture_v: int
    texture_mode: int
    script_section: int


@dataclass(frozen=True)
class SpriteCell:
    size: int
    x: int
    y: int
    u: int
    v: int


@dataclass(frozen=True)
class Animation:
    steps: Tuple[Tuple[int, int], ...]
    frames: Tuple[Tuple[SpriteCell, ...], ...]


@dataclass(frozen=True)
class RenderedAnimation:
    width: int
    height: int
    frames: int
    steps: List[List[int]]
    loop_to: Optional[int]
    png_bytes: bytes


class PsxDiscReader:
    """Read-only ISO-9660/XA Mode 2/2352 disc reader (never writes temp files)."""

    def __init__(self, bin_path: Path | str, root_sector: int = 22) -> None:
        self.bin_path = Path(bin_path)
        self.root_sector = root_sector
        self._fp: Optional[Any] = None
        self._files: Optional[Dict[str, Tuple[int, int]]] = None

    def __enter__(self) -> "PsxDiscReader":
        self._fp = open(self.bin_path, "rb")
        self._files = self._parse_directory(self.root_sector)
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._fp is not None:
            self._fp.close()
            self._fp = None

    def _read_sectors(self, start_sector: int, max_size: Optional[int] = None) -> bytes:
        assert self._fp is not None
        out = bytearray()
        sec = start_sector
        while True:
            off = sec * _SECTOR_STRIDE
            self._fp.seek(off + 0x12)
            sub_bytes = self._fp.read(1)
            if not sub_bytes:
                break
            sub = sub_bytes[0]
            self._fp.seek(off + 0x18)
            block = self._fp.read(_SECTOR_USER_SIZE)
            if not block:
                break
            out.extend(block)
            if max_size is not None and len(out) >= max_size:
                break
            if (sub & 0x80) and (sub & 0x01):
                break
            sec += 1
        return bytes(out[:max_size] if max_size is not None else out)

    def _parse_directory(self, start_sector: int, prefix: str = "") -> Dict[str, Tuple[int, int]]:
        data = self._read_sectors(start_sector)
        res: Dict[str, Tuple[int, int]] = {}
        pos = 0
        while pos < len(data):
            sz = data[pos]
            if sz == 0:
                pos = ((pos // _SECTOR_USER_SIZE) + 1) * _SECTOR_USER_SIZE
                continue
            if pos + 33 > len(data):
                break
            tsec = struct.unpack_from("<I", data, pos + 2)[0]
            fsz = struct.unpack_from("<I", data, pos + 10)[0]
            flags = data[pos + 25]
            nlen = data[pos + 32]
            name = data[pos + 33 : pos + 33 + nlen].decode("ascii", "ignore")
            pos += sz
            if name in ("\x00", "\x01", ""):
                continue
            clean = name[:-2] if name.endswith(";1") else name
            full = f"{prefix}/{clean}" if prefix else clean
            if flags & 0x02:
                if tsec != start_sector:
                    res.update(self._parse_directory(tsec, full))
            else:
                res[full.upper()] = (tsec, fsz)
        return res

    @property
    def files(self) -> Dict[str, Tuple[int, int]]:
        if self._files is None:
            raise RuntimeError("PsxDiscReader must be used as a context manager")
        return self._files

    def read_file(self, path: str) -> Optional[bytes]:
        entry = self.files.get(path.upper().lstrip("/"))
        if entry is None:
            return None
        sec, fsz = entry
        return self._read_sectors(sec, max_size=fsz)

    def list_areas(self) -> List[str]:
        return sorted(
            p for p in self.files if "/AREA" in p and p.endswith(".EMI")
        )


def parse_emi_entries(blob: bytes) -> List[EmiEntry]:
    """Parse an EMI archive TOC into sector-aligned entries."""
    if not blob or len(blob) < 0x800:
        return []
    count = struct.unpack_from("<I", blob, 0)[0]
    if count == 0 or count > 120 or 16 + count * 16 > 0x800:
        return []
    entries: List[EmiEntry] = []
    pos = 0x800
    for idx in range(count):
        sz, addr, first4, f3 = struct.unpack_from("<4I", blob, 16 + idx * 16)
        if sz == 0 or pos + sz > len(blob):
            return []
        entries.append(
            EmiEntry(
                index=idx,
                offset=pos,
                size=sz,
                addr=addr,
                first4=first4,
                file_type=f3 & 0xFFFF,
            )
        )
        pos += ((sz + 0x7FF) // 0x800) * 0x800
    return entries


def decode_monster_name(raw: bytes) -> str:
    """Decode an 8-byte BoF3 monster name matching ``NameMixin.CHARSWAPS``."""
    if not raw:
        return ""
    out: List[str] = []
    for b in raw:
        if b == 0x00:
            break
        if b in _MONSTER_CHAR_MAP:
            out.append(_MONSTER_CHAR_MAP[b])
        elif 0x20 <= b < 0x7F:
            out.append(chr(b))
    return "".join(out).strip()


def parse_encounter_block(blob: bytes) -> Tuple[List[List[int]], List[EnemySlot]]:
    """Parse a 0x488-byte area encounter block (0x800E4000)."""
    if len(blob) < 0x488:
        return [], []
    formations = [list(blob[fi * 9 : fi * 9 + 9]) for fi in range(8)]
    enemies: List[EnemySlot] = []
    for slot in range(8):
        base = 0x48 + slot * 0x88
        rec = blob[base : base + 0x88]
        name = decode_monster_name(rec[:8])
        enemy_id = struct.unpack_from("<H", rec, 0x08)[0]
        level = rec[0x14]
        scene_id = struct.unpack_from("<H", rec, 0x16)[0]
        hp = struct.unpack_from("<H", rec, 0x20)[0]
        enemies.append(
            EnemySlot(
                slot=slot,
                name=name,
                level=level,
                hp=hp,
                enemy_id=enemy_id,
                scene_id=scene_id,
            )
        )
    return formations, enemies


def parse_scene_table(blob: bytes) -> Dict[int, SceneRecord]:
    """Parse a 0x800E3800 area actor-defs (scene) table."""
    if not blob or len(blob) < 4:
        return {}
    count = struct.unpack_from("<I", blob, 0)[0]
    if count > 255 or len(blob) != 4 + count * 8:
        return {}
    scenes: Dict[int, SceneRecord] = {}
    for idx in range(count):
        sid, clut_sel, tpage, tv, tmode, ssec = struct.unpack_from(
            "<HHBBBB", blob, 4 + idx * 8
        )
        scenes[sid] = SceneRecord(
            scene_id=sid,
            clut_select=clut_sel,
            texture_page=tpage,
            texture_v=tv,
            texture_mode=tmode,
            script_section=ssec,
        )
    return scenes


def decode_animation(blob: bytes, offset: int) -> Optional[Animation]:
    """Decode one actor animation stream at ``offset`` inside a script table."""
    if offset < 0 or offset + 2 > len(blob):
        return None
    frame_count = blob[offset]
    step_count = blob[offset + 1]
    table_off = offset + 2 + step_count * 2
    if table_off + frame_count * 2 > len(blob):
        return None
    steps = tuple(
        (blob[offset + 2 + i * 2], blob[offset + 3 + i * 2])
        for i in range(step_count)
    )
    frames: List[Tuple[SpriteCell, ...]] = []
    for fi in range(frame_count):
        rel = struct.unpack_from("<H", blob, table_off + fi * 2)[0]
        fstart = table_off + rel
        if fstart >= len(blob):
            return None
        cell_count = blob[fstart]
        if fstart + 1 + cell_count * 5 > len(blob):
            return None
        cells = tuple(
            SpriteCell(*struct.unpack_from("<BbbBB", blob, fstart + 1 + ci * 5))
            for ci in range(cell_count)
        )
        frames.append(cells)
    return Animation(steps=steps, frames=tuple(frames))


def parse_script_table(blob: bytes) -> List[List[Optional[Animation]]]:
    """Parse a 0x800D3800 area script table into sections of animation slots."""
    if not blob or len(blob) < 4:
        return []
    dir_size = struct.unpack_from("<I", blob, 0)[0]
    if dir_size < 4 or (dir_size % 4) != 0 or dir_size > len(blob):
        return []
    num_sections = dir_size // 4
    bases = struct.unpack_from(f"<{num_sections}I", blob, 0)
    sections: List[List[Optional[Animation]]] = []
    for sb in bases:
        if sb + 2 > len(blob):
            sections.append([])
            continue
        t0 = struct.unpack_from("<H", blob, sb)[0]
        if t0 < 2 or (t0 % 2) != 0 or sb + t0 > len(blob):
            sections.append([])
            continue
        num_slots = t0 // 2
        offs = struct.unpack_from(f"<{num_slots}H", blob, sb)
        sections.append([decode_animation(blob, sb + o) for o in offs])
    return sections


def walk_setup_stream_type7(prog_blob: bytes, start_off: int) -> Dict[int, List[int]]:
    """Walk an area setup stream and map ``type=7`` ``entry_id -> [scene_id, ...]``."""
    out: Dict[int, List[int]] = defaultdict(list)
    pos = start_off
    length = len(prog_blob)
    while 0 <= pos < length:
        b = prog_blob[pos]
        if b == 0xFF:
            break
        if b < 0xF0:
            rec_type = b >> 4
            rec_len = SETUP_RECORD_LENGTHS[rec_type]
            if rec_len == 0 or pos + rec_len > length:
                break
            if rec_type == 7:
                sid = (prog_blob[pos + 1] << 8) | prog_blob[pos + 2]
                entry_id = prog_blob[pos + 16]
                if sid not in out[entry_id]:
                    out[entry_id].append(sid)
            pos += rec_len
        elif b in (0xF0, 0xF1):
            pos += 3
        elif b in (0xF4, 0xF6, 0xF9):
            pos += 2
        elif b in (0xF5, 0xF7, 0xF8, 0xFA, 0xFD, 0xFE):
            pos += 1
        else:
            break
    return out


def resolve_boss_transform_scene(
    prog_blob: Optional[bytes],
    scenes: Dict[int, SceneRecord],
    initial_sid: int,
    used_direct: set[int],
) -> int:
    """Upgrade a ``type=7`` boss ``scene_id`` if a cutscene ``0xCB <sid_be>`` swaps into a battle form."""
    if not prog_blob:
        return initial_sid
    for sid, rec in scenes.items():
        if sid == initial_sid or sid in used_direct:
            continue
        if rec.texture_mode in (3, 4):
            pat = bytes((0xCB, (sid >> 8) & 0xFF, sid & 0xFF))
            if pat in prog_blob:
                return sid
    return initial_sid


def read_exe_tables(
    exe_bytes: Optional[bytes],
) -> Tuple[Tuple[Tuple[int, int], ...], Optional[Tuple[int, ...]]]:
    """Read ``g_SpriteSizes`` and ``g_AreaLoads`` defensively from ``SLUS_004.22``."""
    if not exe_bytes or len(exe_bytes) < EXE_TEXT_START or exe_bytes[:8] != EXE_MAGIC:
        return SPRITE_SIZES_DEFAULT, None

    text_addr = struct.unpack_from("<I", exe_bytes, EXE_TEXT_ADDR_OFF)[0]
    sprite_sizes = SPRITE_SIZES_DEFAULT
    ss_off = EXE_TEXT_START + (EXE_SPRITE_SIZES_ADDR - text_addr)
    if 0 <= ss_off and ss_off + 32 <= len(exe_bytes):
        cand = tuple(struct.unpack_from("<2B", exe_bytes, ss_off + i * 2) for i in range(16))
        if all(w in (8, 16, 24, 32) and h in (8, 16, 24, 32) for w, h in cand):
            sprite_sizes = cand

    area_loads: Optional[Tuple[int, ...]] = None
    al_off = EXE_TEXT_START + (EXE_AREA_LOADS_ADDR - text_addr)
    if 0 <= al_off and al_off + AREA_COUNT * 4 <= len(exe_bytes):
        ptrs = struct.unpack_from(f"<{AREA_COUNT}I", exe_bytes, al_off)
        valid_count = sum(1 for p in ptrs if AREA_PROGRAM_BASE <= p < 0x80200000)
        if valid_count >= 150:
            area_loads = ptrs

    return sprite_sizes, area_loads


class PsxVram:
    """Minimal PS1 1024x512 VRAM + 16 KB palette-arena simulator."""

    def __init__(self) -> None:
        self.words: array = array("H", [0]) * (VRAM_WIDTH * VRAM_HEIGHT)
        self.arena: array = array("H", [0]) * ARENA_WORDS

    def clone(self) -> "PsxVram":
        copy = PsxVram.__new__(PsxVram)
        copy.words = array("H", self.words)
        copy.arena = array("H", self.arena)
        return copy

    def load_emi(self, blob: bytes) -> None:
        for entry in parse_emi_entries(blob):
            payload = blob[entry.offset : entry.offset + entry.size]
            if entry.file_type == 3:
                self.upload_vram(entry.addr, payload)
            elif entry.file_type == 0:
                self.write_arena(entry.addr, payload)

    def upload_vram(self, load_arg: int, payload: bytes) -> None:
        col = (load_arg >> 24) & 0x3F
        row = (load_arg >> 16) & 0x1F
        per_row = (load_arg >> 8) & 0x3F
        if per_row == 0 or len(payload) < UPLOAD_RECT_BYTES:
            return
        num_rects = len(payload) // UPLOAD_RECT_BYTES
        for idx in range(num_rects):
            rx = (col + (idx % per_row)) * UPLOAD_RECT_SIDE
            ry = (row + (idx // per_row)) * UPLOAD_RECT_SIDE
            if rx >= UPLOAD_X_LIMIT or ry >= UPLOAD_Y_LIMIT:
                continue
            rect_words = array("H")
            rect_words.frombytes(payload[idx * UPLOAD_RECT_BYTES : (idx + 1) * UPLOAD_RECT_BYTES])
            clipped = min(UPLOAD_RECT_SIDE, VRAM_WIDTH - rx)
            max_rows = min(UPLOAD_RECT_SIDE, VRAM_HEIGHT - ry)
            for y in range(max_rows):
                dst = (ry + y) * VRAM_WIDTH + rx
                src = y * UPLOAD_RECT_SIDE
                self.words[dst : dst + clipped] = rect_words[src : src + clipped]

    def write_arena(self, ram: int, payload: bytes) -> None:
        if ram >= ARENA_BASE + ARENA_BYTES or ram + len(payload) <= ARENA_BASE:
            return
        even_len = len(payload) & ~1
        if even_len == 0:
            return
        pwords = array("H")
        pwords.frombytes(payload[:even_len])
        for idx, word in enumerate(pwords):
            addr = ram + idx * 2
            if addr < ARENA_BASE:
                continue
            aw = (addr - ARENA_BASE) // 2
            if aw >= ARENA_WORDS:
                break
            self.arena[aw] = word

    def reset_and_upload_palette(self) -> None:
        zero_start = RESET_CLEAR_START_ROW * ARENA_ROW_WORDS
        zero_end = RESET_CLEAR_END_ROW * ARENA_ROW_WORDS
        self.arena[zero_start:zero_end] = array("H", [0]) * (zero_end - zero_start)
        for row in range(32):
            dst = (ARENA_VRAM_ROW + row) * VRAM_WIDTH
            src = row * ARENA_ROW_WORDS
            self.words[dst : dst + ARENA_ROW_WORDS] = self.arena[src : src + ARENA_ROW_WORDS]


def clut_xy(clut_select: int, texture_mode: int, flags: int = 0) -> Tuple[int, int]:
    """Compute PS1 CLUT VRAM ``(x_word, y_row)`` matching ``Area_BuildClut``."""
    base = ARENA_VRAM_ROW + (16 if (flags & 0x04) else 0)
    sel = clut_select & 0xFF
    if texture_mode == 0:
        row, units = sel >> 4, sel & 0xF
    elif texture_mode == 1:
        row, units = sel, 0
    elif texture_mode == 2:
        row, units = sel >> 3, (sel & 0x7) * 2
    elif texture_mode == 3:
        row, units = sel >> 2, (sel & 0x3) * 4
    else:
        row, units = sel >> 1, (sel & 0x1) * 8
    return units * 16, base + row


def psx_color_to_rgba(word: int) -> Tuple[int, int, int, int]:
    """Convert PS1 16-bit BGR555 color word to RGBA (``0x0000`` transparent, ``0x8000`` opaque black)."""
    if word == 0:
        return (0, 0, 0, 0)
    r = (word & 0x1F) * 255 // 31
    g = ((word >> 5) & 0x1F) * 255 // 31
    b = ((word >> 10) & 0x1F) * 255 // 31
    return (r, g, b, 255)


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def encode_png(width: int, height: int, rgba: bytes) -> bytes:
    """Encode an RGBA pixel buffer as an 8-bit indexed PNG (<=256 colors) or RGBA PNG."""
    if width <= 0 or height <= 0 or len(rgba) != width * height * 4:
        raise ValueError(f"Invalid PNG dimensions/buffer: {width}x{height}, {len(rgba)} bytes")

    palette_index: Dict[Tuple[int, int, int, int], int] = {(0, 0, 0, 0): 0}
    palette_colors: List[Tuple[int, int, int, int]] = [(0, 0, 0, 0)]
    indices = bytearray(width * height)
    use_indexed = True

    mv = memoryview(rgba)
    for px_idx in range(width * height):
        o = px_idx * 4
        col = (mv[o], mv[o + 1], mv[o + 2], mv[o + 3])
        if col[3] == 0:
            col = (0, 0, 0, 0)
        idx = palette_index.get(col)
        if idx is None:
            if len(palette_colors) >= 256:
                use_indexed = False
                break
            idx = len(palette_colors)
            palette_index[col] = idx
            palette_colors.append(col)
        indices[px_idx] = idx

    chunks = [b"\x89PNG\r\n\x1a\n"]
    if use_indexed:
        chunks.append(_png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0)))
        plte = bytearray()
        trns = bytearray()
        for r, g, b, a in palette_colors:
            plte.extend((r, g, b))
            trns.append(a)
        chunks.append(_png_chunk(b"PLTE", bytes(plte)))
        chunks.append(_png_chunk(b"tRNS", bytes(trns)))
        raw = bytearray(height * (width + 1))
        for y in range(height):
            dst = y * (width + 1)
            raw[dst] = 0
            raw[dst + 1 : dst + 1 + width] = indices[y * width : (y + 1) * width]
        chunks.append(_png_chunk(b"IDAT", zlib.compress(bytes(raw), 6)))
    else:
        chunks.append(_png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)))
        stride = width * 4
        raw = bytearray(height * (stride + 1))
        for y in range(height):
            dst = y * (stride + 1)
            raw[dst] = 0
            raw[dst + 1 : dst + 1 + stride] = rgba[y * stride : (y + 1) * stride]
        chunks.append(_png_chunk(b"IDAT", zlib.compress(bytes(raw), 6)))

    chunks.append(_png_chunk(b"IEND", b""))
    return b"".join(chunks)


def _composite_frame(
    vram: PsxVram,
    scene: SceneRecord,
    cells: Sequence[SpriteCell],
    bounds: Tuple[int, int, int, int],
    sprite_sizes: Sequence[Tuple[int, int]],
) -> Tuple[bytearray, int]:
    bx0, by0, bx1, by1 = bounds
    width = bx1 - bx0
    height = by1 - by0
    rgba = bytearray(width * height * 4)
    page_x = (scene.texture_page % 16) << 6
    page_y = (scene.texture_page // 16) << 8
    is_4bpp = scene.texture_mode == 0
    cx, cy = clut_xy(scene.clut_select, scene.texture_mode)
    clut_base = cy * VRAM_WIDTH + cx
    vram_words = vram.words
    opaque_count = 0

    for cell in cells:
        cw, ch = sprite_sizes[cell.size & 0x0F]
        flipped = bool(cell.size & 0x80)
        for r in range(ch):
            py = cell.y + r - by0
            if py < 0 or py >= height:
                continue
            vv = (scene.texture_v + ((cell.v + r) & 0xFF)) & 0xFF
            row_off = (page_y + vv) * VRAM_WIDTH
            for c in range(cw):
                px = cell.x + c - bx0
                if px < 0 or px >= width:
                    continue
                step = (cw - 1 - c) if flipped else c
                uu = (cell.u + step) & 0xFF
                if is_4bpp:
                    word = vram_words[row_off + page_x + (uu >> 2)]
                    idx = (word >> ((uu & 3) * 4)) & 0x0F
                else:
                    word = vram_words[row_off + page_x + (uu >> 1)]
                    idx = (word >> ((uu & 1) * 8)) & 0xFF
                cw_val = vram_words[clut_base + idx]
                if cw_val != 0:
                    opaque_count += 1
                    pr, pg, pb, pa = psx_color_to_rgba(cw_val)
                    out_off = (py * width + px) * 4
                    rgba[out_off] = pr
                    rgba[out_off + 1] = pg
                    rgba[out_off + 2] = pb
                    rgba[out_off + 3] = pa
    return rgba, opaque_count


def render_animation_sheet(
    vram: PsxVram,
    scene: SceneRecord,
    anim: Animation,
    sprite_sizes: Sequence[Tuple[int, int]] = SPRITE_SIZES_DEFAULT,
) -> Optional[RenderedAnimation]:
    """Composite one ``Animation`` into a horizontally stitched trimmed PNG sprite sheet."""
    if not anim.frames:
        return None

    raw_steps: List[Tuple[int, int]] = []
    loop_to: Optional[int] = None
    for delay, frame_idx in anim.steps:
        if delay >= JUMP_OPCODE:
            if frame_idx < len(raw_steps):
                loop_to = int(frame_idx)
            break
        if 0 <= frame_idx < len(anim.frames):
            raw_steps.append((delay, frame_idx))

    if not raw_steps:
        raw_steps = [(8, 0)]

    unique_frame_ids: List[int] = []
    local_map: Dict[int, int] = {}
    for _, fi in raw_steps:
        if fi not in local_map:
            local_map[fi] = len(unique_frame_ids)
            unique_frame_ids.append(fi)

    bx0 = by0 = 10**9
    bx1 = by1 = -10**9
    for fi in unique_frame_ids:
        for cell in anim.frames[fi]:
            cw, ch = sprite_sizes[cell.size & 0x0F]
            bx0 = min(bx0, cell.x)
            by0 = min(by0, cell.y)
            bx1 = max(bx1, cell.x + cw)
            by1 = max(by1, cell.y + ch)
    if bx0 >= bx1 or by0 >= by1:
        return None

    raw_w = bx1 - bx0
    raw_h = by1 - by0
    frame_buffers: List[bytearray] = []
    total_opaque = 0
    for fi in unique_frame_ids:
        buf, opaque = _composite_frame(
            vram, scene, anim.frames[fi], (bx0, by0, bx1, by1), sprite_sizes
        )
        total_opaque += opaque
        frame_buffers.append(buf)
    if total_opaque == 0:
        return None

    # Compute common opaque bounding box across all frames to preserve anchor alignment
    min_x, min_y = raw_w, raw_h
    max_x, max_y = -1, -1
    for buf in frame_buffers:
        mv = memoryview(buf)
        for y in range(raw_h):
            row_base = y * raw_w * 4
            for x in range(raw_w):
                if mv[row_base + x * 4 + 3] != 0:
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
                    if y < min_y:
                        min_y = y
                    if y > max_y:
                        max_y = y
    if max_x < min_x or max_y < min_y:
        return None

    fw = max_x - min_x + 1
    fh = max_y - min_y + 1
    num_frames = len(frame_buffers)
    sheet_w = fw * num_frames
    sheet = bytearray(sheet_w * fh * 4)
    for fi, buf in enumerate(frame_buffers):
        for y in range(fh):
            src_off = ((min_y + y) * raw_w + min_x) * 4
            dst_off = (y * sheet_w + fi * fw) * 4
            sheet[dst_off : dst_off + fw * 4] = buf[src_off : src_off + fw * 4]

    steps_out: List[List[int]] = []
    for delay, fi in raw_steps:
        ticks = 256 if delay == 0 else delay
        duration_ms = max(16, int(round(ticks * TICK_MS)))
        steps_out.append([local_map[fi], duration_ms])

    return RenderedAnimation(
        width=fw,
        height=fh,
        frames=num_frames,
        steps=steps_out,
        loop_to=loop_to,
        png_bytes=encode_png(sheet_w, fh, bytes(sheet)),
    )


def detect_rom_version(read_file: Callable[[str], Optional[bytes]]) -> str:
    """Detect ``BOF3_1.1`` vs ``BOF3_1.0`` from ``BIN/ETC/FIRST.EMI`` help-table offset."""
    first_blob = read_file("BIN/ETC/FIRST.EMI")
    if first_blob:
        _, meta = extract_first_emi_help_strings(first_blob)
        if meta.get("found") and meta.get("status") == "verified_offset":
            return "BOF3_1.1"
        if meta.get("found") and meta.get("status") == "scanned_signature":
            return "BOF3_1.0"
    return "BOF3_1.1"


def _select_animation_slots(
    anims: Sequence[Optional[Animation]], *, is_boss: bool
) -> List[Tuple[int, str, Animation]]:
    """Deduplicate identical animations and select labeled slots for export."""
    selected: List[Tuple[int, str, Animation]] = []
    seen_sigs: set[Animation] = set()

    if not is_boss:
        for slot_idx, anim in enumerate(anims):
            if anim is None or anim in seen_sigs:
                continue
            seen_sigs.add(anim)
            label = NORMAL_SLOT_LABELS.get(slot_idx, f"Anim {slot_idx}")
            selected.append((slot_idx, label, anim))
        return selected

    # Bosses/story actors vary in slot layout; keep slot 0 first, then multi-frame slots
    candidates: List[Tuple[int, int, Animation]] = []
    for slot_idx, anim in enumerate(anims):
        if anim is None or anim in seen_sigs:
            continue
        seen_sigs.add(anim)
        unique_frames = len({fi for d, fi in anim.steps if d < JUMP_OPCODE and 0 <= fi < len(anim.frames)})
        candidates.append((slot_idx, unique_frames, anim))

    if not candidates:
        return []

    first_slot, first_uframes, first_anim = candidates[0]
    first_label = "Idle" if first_uframes > 1 else "Stance"
    selected.append((first_slot, first_label, first_anim))

    rest = candidates[1:]
    if len(candidates) > MAX_BOSS_ANIMS:
        rest.sort(key=lambda item: (0 if item[1] > 1 else 1, item[0]))
        rest = rest[: MAX_BOSS_ANIMS - 1]
        rest.sort(key=lambda item: item[0])

    for anim_num, (slot_idx, _, anim) in enumerate(rest, 1):
        selected.append((slot_idx, f"Anim {anim_num}", anim))

    return selected


def extract_monster_sprites(
    *,
    rom_path: Optional[Path | str] = None,
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
    rom_version: Optional[str] = None,
    force: bool = False,
    file_provider: Optional[Tuple[Callable[[str], Optional[bytes]], Iterable[str]]] = None,
) -> Dict[str, Any]:
    """Extract all monster sprites & animations from a BoF3 PSX ROM into ``output/sprites/``."""
    out_dir = Path(output_dir)

    def _run_with_reader(
        read_fn: Callable[[str], Optional[bytes]], area_paths: List[str]
    ) -> Dict[str, Any]:
        resolved_ver = str(rom_version or detect_rom_version(read_fn))
        sprite_dir = out_dir / "sprites" / _safe_filename(resolved_ver)
        manifest_json = sprite_dir / "manifest.json"
        manifest_js = sprite_dir / "manifest.js"

        if not force and manifest_json.exists():
            try:
                cached = json.loads(manifest_json.read_text(encoding="utf-8"))
                if (
                    isinstance(cached, dict)
                    and cached.get("schema_version") == SPRITES_SCHEMA_VERSION
                    and cached.get("rom_version") == resolved_ver
                    and cached.get("monsters")
                ):
                    if not manifest_js.exists():
                        manifest_js.write_text(_wrap_sprites_script(cached), encoding="utf-8")
                    return cached
            except (OSError, json.JSONDecodeError):
                pass

        first_blob = read_fn("BIN/ETC/FIRST.EMI")
        if not first_blob:
            raise FileNotFoundError("BIN/ETC/FIRST.EMI not found in disc image")

        base_vram = PsxVram()
        base_vram.load_emi(first_blob)
        base_vram.reset_and_upload_palette()

        sprite_sizes, area_loads = read_exe_tables(read_fn("SLUS_004.22"))

        # Pass 1: discover best (area_path, scene_id, source) for each canonical monster slug
        chosen: Dict[str, Tuple[str, int, str, str]] = {}
        for area in area_paths:
            blob = read_fn(area)
            if not blob:
                continue
            entries = parse_emi_entries(blob)
            enc_blob = scene_blob = prog_blob = None
            for e in entries:
                if e.file_type != 0:
                    continue
                if e.addr == 0x800E4000 and e.size == 0x488:
                    enc_blob = blob[e.offset : e.offset + e.size]
                elif e.addr == 0x800E3800:
                    scene_blob = blob[e.offset : e.offset + e.size]
                elif e.addr == AREA_PROGRAM_BASE:
                    prog_blob = blob[e.offset : e.offset + e.size]
            if not enc_blob or not scene_blob:
                continue

            scenes = parse_scene_table(scene_blob)
            if not scenes:
                continue

            formations, enemy_slots = parse_encounter_block(enc_blob)
            used_direct = {
                e.scene_id for e in enemy_slots if e.scene_id != 0xFFFF and e.scene_id in scenes
            }
            type7_map: Dict[int, List[int]] = {}
            area_match = re.search(r"AREA(\d+)\.EMI$", area, re.IGNORECASE)
            area_num = int(area_match.group(1)) if area_match else None
            if (
                area_loads is not None
                and area_num is not None
                and 0 <= area_num < len(area_loads)
                and prog_blob is not None
            ):
                al_ptr = area_loads[area_num]
                al_off = al_ptr - AREA_PROGRAM_BASE
                if 0 <= al_off <= len(prog_blob) - 4:
                    setup_ptr = struct.unpack_from("<I", prog_blob, al_off)[0]
                    setup_off = setup_ptr - AREA_PROGRAM_BASE
                    if 0 <= setup_off < len(prog_blob):
                        type7_map = walk_setup_stream_type7(prog_blob, setup_off)

            for enemy in enemy_slots:
                if not enemy.name or enemy.name.lower() in _DUMMY_NAMES:
                    continue
                if enemy.level == 0 and enemy.hp == 0:
                    continue
                mid = _slugify(enemy.name)
                if mid in chosen and chosen[mid][2] == "direct":
                    continue

                if enemy.scene_id in scenes:
                    chosen[mid] = (area, enemy.scene_id, "direct", enemy.name)
                elif enemy.scene_id == 0xFFFF and mid not in chosen and type7_map:
                    resolved_sid: Optional[int] = None
                    for form in formations:
                        for enc_idx in range(8):
                            if form[enc_idx] == enemy.slot and enc_idx in type7_map:
                                for cand in type7_map[enc_idx]:
                                    if cand in scenes:
                                        resolved_sid = cand
                                        break
                            if resolved_sid is not None:
                                break
                        if resolved_sid is not None:
                            break
                    if resolved_sid is not None:
                        resolved_sid = resolve_boss_transform_scene(
                            prog_blob, scenes, resolved_sid, used_direct
                        )
                        chosen[mid] = (area, resolved_sid, "type7", enemy.name)

        # Group by area so each AREA*.EMI is replayed into VRAM only once
        tasks_by_area: Dict[str, List[Tuple[str, int, str, str]]] = defaultdict(list)
        for mid, (area, sid, source, disp_name) in sorted(chosen.items()):
            tasks_by_area[area].append((mid, sid, source, disp_name))

        sprite_dir.mkdir(parents=True, exist_ok=True)
        rel_prefix = f"output/sprites/{_safe_filename(resolved_ver)}"
        monsters_out: Dict[str, Dict[str, Any]] = {}

        for area, tasks in sorted(tasks_by_area.items()):
            blob = read_fn(area)
            if not blob:
                continue
            area_vram = base_vram.clone()
            area_vram.load_emi(blob)
            area_vram.reset_and_upload_palette()

            scene_blob = script_blob = None
            for e in parse_emi_entries(blob):
                if e.file_type != 0:
                    continue
                if e.addr == 0x800E3800:
                    scene_blob = blob[e.offset : e.offset + e.size]
                elif e.addr == 0x800D3800:
                    script_blob = blob[e.offset : e.offset + e.size]
            if not scene_blob or not script_blob:
                continue

            scenes = parse_scene_table(scene_blob)
            sections = parse_script_table(script_blob)
            area_stem = Path(area).stem

            for mid, sid, source, disp_name in tasks:
                scene = scenes.get(sid)
                if scene is None or scene.script_section >= len(sections):
                    continue
                anims = sections[scene.script_section]
                picked = _select_animation_slots(anims, is_boss=(source == "type7"))
                exported_anims: List[Dict[str, Any]] = []

                for slot_idx, label, anim in picked:
                    rendered = render_animation_sheet(
                        area_vram, scene, anim, sprite_sizes=sprite_sizes
                    )
                    if rendered is None:
                        continue
                    png_name = f"{mid}_a{slot_idx}.png"
                    (sprite_dir / png_name).write_bytes(rendered.png_bytes)
                    exported_anims.append(
                        {
                            "slot": slot_idx,
                            "label": label,
                            "sheet": f"{rel_prefix}/{png_name}",
                            "width": rendered.width,
                            "height": rendered.height,
                            "frames": rendered.frames,
                            "steps": rendered.steps,
                            "loop_to": rendered.loop_to,
                        }
                    )

                if exported_anims:
                    monsters_out[mid] = {
                        "id": mid,
                        "name": disp_name,
                        "source": source,
                        "area": area_stem,
                        "scene_id": f"0x{sid:04X}",
                        "default_anim": 0,
                        "animations": exported_anims,
                    }

        manifest = {
            "schema_version": SPRITES_SCHEMA_VERSION,
            "rom_version": resolved_ver,
            "monster_count": len(monsters_out),
            "monsters": dict(sorted(monsters_out.items())),
        }
        manifest_json.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        manifest_js.write_text(_wrap_sprites_script(manifest), encoding="utf-8")
        return manifest

    if file_provider is not None:
        read_fn, area_iter = file_provider
        return _run_with_reader(read_fn, sorted(area_iter))

    if rom_path is None:
        raise ValueError("rom_path or file_provider is required")

    with PsxDiscReader(rom_path) as reader:
        return _run_with_reader(reader.read_file, reader.list_areas())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path, help="Path to BoF3 PSX Track 1 .bin image")
    parser.add_argument("--rom-version", default=None, help="Override ROM version tag (e.g. BOF3_1.1)")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--force", action="store_true", help="Re-extract even if cache exists")
    args = parser.parse_args()

    manifest = extract_monster_sprites(
        rom_path=args.rom,
        output_dir=args.output_dir,
        rom_version=args.rom_version,
        force=args.force,
    )
    from .companion_wiki import rebuild_seed_registry

    reg_path = rebuild_seed_registry(args.output_dir)
    total_anims = sum(len(m["animations"]) for m in manifest["monsters"].values())
    print(
        f"Extracted {manifest['monster_count']} monsters ({total_anims} animations) "
        f"for {manifest['rom_version']} -> {args.output_dir / 'sprites' / _safe_filename(manifest['rom_version'])}"
    )
    print(f"Updated registry: {reg_path}")


if __name__ == "__main__":
    main()
