"""Zero-ROM unit tests for PS1 monster sprite & animation extraction.

Run on demand:
    python -m unittest tests/test_bof3_sprites.py -v
"""

from __future__ import annotations

import json
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from genepool.bof3_sprites import (
    AREA_PROGRAM_BASE,
    ARENA_BASE,
    ARENA_VRAM_ROW,
    EXE_AREA_LOADS_ADDR,
    EXE_SPRITE_SIZES_ADDR,
    EXE_TEXT_START,
    SPRITES_SCHEMA_VERSION,
    TICK_MS,
    PsxVram,
    clut_xy,
    decode_animation,
    decode_monster_name,
    decompress_emi_type1,
    encode_png,
    extract_monster_sprites,
    parse_scene_table,
    parse_script_table,
    psx_color_to_rgba,
    resolve_boss_transform_scene,
    unpack_bpl_tex_5bit,
    unpack_bpl_tex_lzss,
    walk_setup_stream_type7,
)
from genepool.companion_wiki import rebuild_seed_registry


def _parse_png_chunks(data: bytes):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    chunks = {}
    while pos < len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        tag = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        crc = struct.unpack_from(">I", data, pos + 8 + length)[0]
        assert (zlib.crc32(tag + payload) & 0xFFFFFFFF) == crc
        chunks[tag] = payload
        pos += 12 + length
    return chunks


def _build_emi(entries):
    """Build a valid sector-aligned EMI container from ``(addr, file_type, payload)`` tuples."""
    header = bytearray(0x800)
    struct.pack_into("<I", header, 0, len(entries))
    body = bytearray()
    for idx, (addr, file_type, payload) in enumerate(entries):
        padded_len = ((len(payload) + 0x7FF) // 0x800) * 0x800
        first4 = struct.unpack_from("<I", payload, 0)[0] if len(payload) >= 4 else 0
        struct.pack_into("<4I", header, 16 + idx * 16, len(payload), addr, first4, 0x2E2E0000 | file_type)
        body.extend(payload)
        body.extend(b"\x00" * (padded_len - len(payload)))
    return bytes(header + body)


def _encode_anim_bytes(steps, frames):
    out = bytearray([len(frames), len(steps)])
    for d, f in steps:
        out.extend([d, f])
    table_off = len(out)
    out.extend(b"\x00" * (len(frames) * 2))
    for fi, cells in enumerate(frames):
        rel = len(out) - table_off
        struct.pack_into("<H", out, table_off + fi * 2, rel)
        out.append(len(cells))
        for sz, x, y, u, v in cells:
            out.extend(struct.pack("<BbbBB", sz, x, y, u, v))
    return bytes(out)


def _build_script_table(sections):
    dir_size = len(sections) * 4
    buf = bytearray(dir_size)
    for si, anims in enumerate(sections):
        struct.pack_into("<I", buf, si * 4, len(buf))
        sec_base = len(buf)
        tbl_size = len(anims) * 2
        buf.extend(b"\x00" * tbl_size)
        for ai, anim_bytes in enumerate(anims):
            struct.pack_into("<H", buf, sec_base + ai * 2, len(buf) - sec_base)
            buf.extend(anim_bytes)
    return bytes(buf)


def _build_synthetic_exe(area0_setup_addr: int) -> bytes:
    text_addr = 0x80096800
    exe_size = EXE_TEXT_START + (EXE_AREA_LOADS_ADDR + 200 * 4 - text_addr) + 0x100
    exe = bytearray(exe_size)
    exe[:8] = b"PS-X EXE"
    struct.pack_into("<I", exe, 0x18, text_addr)
    ss_off = EXE_TEXT_START + (EXE_SPRITE_SIZES_ADDR - text_addr)
    for i in range(16):
        struct.pack_into("<2B", exe, ss_off + i * 2, ((i % 4) + 1) * 8, ((i // 4) + 1) * 8)
    al_off = EXE_TEXT_START + (EXE_AREA_LOADS_ADDR - text_addr)
    for area_idx in range(200):
        ptr = area0_setup_addr if area_idx == 0 else AREA_PROGRAM_BASE + 0x100
        struct.pack_into("<I", exe, al_off + area_idx * 4, ptr)
    return bytes(exe)


class SpriteCodecTests(unittest.TestCase):
    def test_png_encoder_indexed_and_rgba_fallback(self):
        # 2x2 indexed PNG with transparent (0,0,0,0) and opaque pixels
        rgba_small = bytes([
            0, 0, 0, 0, 255, 0, 0, 255,
            0, 255, 0, 255, 0, 0, 255, 255,
        ])
        png_idx = encode_png(2, 2, rgba_small)
        chunks = _parse_png_chunks(png_idx)
        w, h, depth, ctype = struct.unpack_from(">IIBB", chunks[b"IHDR"], 0)
        self.assertEqual((w, h, depth, ctype), (2, 2, 8, 3))
        self.assertIn(b"PLTE", chunks)
        self.assertEqual(chunks[b"tRNS"][0], 0)
        raw = zlib.decompress(chunks[b"IDAT"])
        self.assertEqual(raw, bytes([0, 0, 1, 0, 2, 3]))

        # >256 unique colors triggers RGBA fallback (color_type=6)
        many = bytearray()
        for i in range(300):
            many.extend((i & 0xFF, (i >> 2) & 0xFF, (i * 7) & 0xFF, 255))
        png_rgba = encode_png(300, 1, bytes(many))
        chunks_rgba = _parse_png_chunks(png_rgba)
        w2, h2, depth2, ctype2 = struct.unpack_from(">IIBB", chunks_rgba[b"IHDR"], 0)
        self.assertEqual((w2, h2, depth2, ctype2), (300, 1, 8, 6))
        self.assertNotIn(b"PLTE", chunks_rgba)

    def test_vram_upload_bounds_and_palette_reset(self):
        vram = PsxVram()
        # 1 rectangle at column 2 (x=64), row 3 (y=96), chunks_per_row=1
        rect = struct.pack("<1024H", *([0x1234] * 1024))
        vram.upload_vram((2 << 24) | (3 << 16) | (1 << 8), rect)
        self.assertEqual(vram.words[96 * 1024 + 64], 0x1234)
        self.assertEqual(vram.words[127 * 1024 + 95], 0x1234)

        # Out-of-bounds rectangle (col=32 -> x=1024 >= 1001) is skipped
        bad_rect = struct.pack("<1024H", *([0x7FFF] * 1024))
        vram.upload_vram((32 << 24) | (0 << 16) | (1 << 8), bad_rect)
        self.assertEqual(vram.words[0 * 1024 + 1023], 0)

        # Arena palette write + reset_and_upload_palette (clears rows 28..31)
        vram.write_arena(ARENA_BASE + 2 * 0x200, struct.pack("<4H", 0, 0x7C00, 0x8000, 0x03E0))
        vram.write_arena(ARENA_BASE + 29 * 0x200, struct.pack("<2H", 0x1111, 0x2222))
        vram.reset_and_upload_palette()
        self.assertEqual(vram.words[(ARENA_VRAM_ROW + 2) * 1024 + 1], 0x7C00)
        self.assertEqual(vram.words[(ARENA_VRAM_ROW + 29) * 1024 + 0], 0)

    def test_clut_xy_and_psx_color(self):
        self.assertEqual(clut_xy(0x23, 0), (3 * 16, ARENA_VRAM_ROW + 2))
        self.assertEqual(clut_xy(0x05, 1), (0, ARENA_VRAM_ROW + 5))
        self.assertEqual(clut_xy(0x83, 2), (3 * 2 * 16, ARENA_VRAM_ROW + (0x83 >> 3)))
        self.assertEqual(clut_xy(0x41, 3), (1 * 4 * 16, ARENA_VRAM_ROW + (0x41 >> 2)))
        self.assertEqual(clut_xy(0x11, 4), (1 * 8 * 16, ARENA_VRAM_ROW + (0x11 >> 1)))

        self.assertEqual(psx_color_to_rgba(0x0000), (0, 0, 0, 0))
        # STP bit 0x8000 is opaque black in battle sprites
        self.assertEqual(psx_color_to_rgba(0x8000), (0, 0, 0, 255))
        self.assertEqual(psx_color_to_rgba(0x001F), (255, 0, 0, 255))
        self.assertEqual(psx_color_to_rgba(0x7C00), (0, 0, 255, 255))

    def test_script_scene_and_setup_stream_decoders(self):
        anim_bytes = _encode_anim_bytes(
            steps=[(3, 0), (0, 1), (0x80, 0)],
            frames=[
                [(0, -4, -8, 0, 0)],
                [(1, -8, -8, 16, 0)],
            ],
        )
        anim = decode_animation(anim_bytes, 0)
        self.assertIsNotNone(anim)
        assert anim is not None
        self.assertEqual(len(anim.steps), 3)
        self.assertEqual(anim.steps[2], (0x80, 0))
        self.assertEqual(anim.frames[1][0].u, 16)

        script_blob = _build_script_table([[anim_bytes]])
        sections = parse_script_table(script_blob)
        self.assertEqual(len(sections), 1)
        self.assertEqual(len(sections[0]), 1)
        self.assertEqual(sections[0][0], anim)

        scene_blob = struct.pack("<I", 1) + struct.pack("<HHBBBB", 0x0042, 0x0080, 7, 0, 2, 0)
        scenes = parse_scene_table(scene_blob)
        self.assertEqual(scenes[0x0042].texture_page, 7)

        # Setup stream with F0 branch + type=7 boss actor record + FF end
        rec7 = bytearray(0x11)
        rec7[0] = 0x70
        rec7[1] = 0x02
        rec7[2] = 0xC3  # big-endian scene_id 0x02C3
        rec7[16] = 0x00  # entry_id 0
        stream = bytes([0xF0, 0x01, 0x02]) + bytes(rec7) + bytes([0xFE, 0xFF])
        t7 = walk_setup_stream_type7(stream, 0)
        self.assertEqual(t7, {0: [0x02C3]})

        # Boss cutscene transform resolution (0xCB <sid_be> -> mode 3/4 unused scene)
        boss_scenes = parse_scene_table(
            struct.pack("<I", 3)
            + struct.pack("<HHBBBB", 0x02C3, 0x0040, 7, 0, 3, 0)
            + struct.pack("<HHBBBB", 0x0271, 0x0080, 9, 0, 2, 1)
            + struct.pack("<HHBBBB", 0x02E1, 0x0081, 11, 0, 3, 2)
        )
        prog_with_cb = b"\x00\x52\xcb\x02\xc3\x00"
        self.assertEqual(
            resolve_boss_transform_scene(prog_with_cb, boss_scenes, 0x0271, {0x02E1}),
            0x02C3,
        )
        self.assertEqual(
            resolve_boss_transform_scene(b"\x00\x00\x00", boss_scenes, 0x0271, {0x02E1}),
            0x0271,
        )

        self.assertEqual(decode_monster_name(b"D>Lord\x00\x00"), "D.Lord")
        self.assertEqual(decode_monster_name(b"Goo\xffKing"), "Goo King")

    def test_end_to_end_synthetic_extraction_and_registry(self):
        # Build synthetic AREA000 with one normal enemy ("Curr", scene_id=0x0019)
        # and one type=7 boss ("D>Lord", scene_id=0xFFFF in formation 7 slot 0 -> entry_id 0)
        # Palette at arena row 16 (clut_sel 0x0080 with mode 2 -> row 480+16, col 0):
        pal_row = bytearray(512)
        struct.pack_into("<2H", pal_row, 2, 0x001F, 0x03E0)  # color 1 = red, color 2 = green

        # Texture at page 7 (x=7*64=448 -> col=448/32=14, y=0 -> row=0), 8bpp texels:
        # 8x8 tile at (u=0..7, v=0..7) filled with index 1; (u=8..15, v=0..7) filled with index 2
        tex_words = bytearray(2048)
        for y in range(8):
            for x_word in range(4):
                # 2 pixels per word in 8bpp: index 1 = 0x0101
                struct.pack_into("<H", tex_words, (y * 32 + x_word) * 2, 0x0101)
            for x_word in range(4, 8):
                struct.pack_into("<H", tex_words, (y * 32 + x_word) * 2, 0x0202)

        # Encounter block (0x488 bytes)
        enc = bytearray(0x488)
        # Formation 0: slot 0 at enc_idx 1; Formation 7: slot 1 at enc_idx 0
        enc[0 * 9 : 1 * 9] = bytes([0xFF, 0x00] + [0xFF] * 7)
        enc[7 * 9 : 8 * 9] = bytes([0x01] + [0xFF] * 8)

        # Enemy slot 0: Curr (direct scene_id 0x0019)
        s0 = 0x48 + 0 * 0x88
        enc[s0 : s0 + 4] = b"Curr"
        enc[s0 + 0x14] = 3
        struct.pack_into("<H", enc, s0 + 0x16, 0x0019)
        struct.pack_into("<H", enc, s0 + 0x20, 23)

        # Enemy slot 1: D>Lord (boss scene_id 0xFFFF -> resolved via type=7 entry_id 0)
        s1 = 0x48 + 1 * 0x88
        enc[s1 : s1 + 6] = b"D>Lord"
        enc[s1 + 0x14] = 50
        struct.pack_into("<H", enc, s1 + 0x16, 0xFFFF)
        struct.pack_into("<H", enc, s1 + 0x20, 9999)

        # Scene table with 2 records
        scene_tbl = (
            struct.pack("<I", 2)
            + struct.pack("<HHBBBB", 0x0019, 0x0080, 7, 0, 2, 0)
            + struct.pack("<HHBBBB", 0x02C3, 0x0080, 7, 0, 2, 1)
        )

        # Script table with 2 sections
        anim_curr = _encode_anim_bytes(
            steps=[(2, 0), (0, 1), (0x80, 0)],
            frames=[[(0, 0, 0, 0, 0)], [(0, 0, 0, 8, 0)]],
        )
        anim_dlord = _encode_anim_bytes(
            steps=[(4, 0)],
            frames=[[(0, -4, -4, 8, 0)]],
        )
        script_tbl = _build_script_table([[anim_curr], [anim_dlord]])

        # Area program at 0x801F2C00: AreaLoad[0] points to setup stream at +0x10
        prog = bytearray(0x40)
        struct.pack_into("<I", prog, 0x00, AREA_PROGRAM_BASE + 0x10)
        rec7 = bytearray(0x11)
        rec7[0] = 0x70
        rec7[1] = 0x02
        rec7[2] = 0xC3
        rec7[16] = 0x00
        prog[0x10 : 0x10 + 0x11] = rec7
        prog[0x21] = 0xFF

        area0 = _build_emi([
            (ARENA_BASE + 16 * 0x200, 0, bytes(pal_row)),
            ((14 << 24) | (0 << 16) | (1 << 8), 3, bytes(tex_words)),
            (0x800E4000, 0, bytes(enc)),
            (0x800E3800, 0, scene_tbl),
            (0x800D3800, 0, script_tbl),
            (AREA_PROGRAM_BASE, 0, bytes(prog)),
        ])
        first_emi = _build_emi([(0x8001A000, 0x08, b"\x00" * 64)])
        exe_bytes = _build_synthetic_exe(AREA_PROGRAM_BASE)

        vfs = {
            "SLUS_004.22": exe_bytes,
            "BIN/ETC/FIRST.EMI": first_emi,
            "BIN/WORLD00/AREA000.EMI": area0,
        }

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "output"
            manifest = extract_monster_sprites(
                output_dir=out_dir,
                rom_version="BOF3_1.1",
                file_provider=(vfs.get, ["BIN/WORLD00/AREA000.EMI"]),
            )
            self.assertEqual(manifest["schema_version"], SPRITES_SCHEMA_VERSION)
            self.assertEqual(manifest["monster_count"], 2)
            self.assertIn("curr", manifest["monsters"])
            self.assertIn("d_lord", manifest["monsters"])

            curr = manifest["monsters"]["curr"]
            self.assertEqual(curr["source"], "direct")
            self.assertEqual(len(curr["animations"]), 1)
            a0 = curr["animations"][0]
            self.assertEqual((a0["width"], a0["height"], a0["frames"]), (8, 8, 2))
            self.assertEqual(
                a0["steps"],
                [[0, int(round(2 * TICK_MS))], [1, int(round(256 * TICK_MS))]],
            )
            self.assertEqual(a0["loop_to"], 0)
            png_path = Path(tmp) / a0["sheet"]
            self.assertTrue(png_path.exists())
            _parse_png_chunks(png_path.read_bytes())

            dlord = manifest["monsters"]["d_lord"]
            self.assertEqual(dlord["source"], "type7")
            self.assertEqual(dlord["scene_id"], "0x02C3")
            self.assertEqual(dlord["animations"][0]["label"], "Stance")

            # Cache reuse when force=False (even with empty file provider)
            cached = extract_monster_sprites(
                output_dir=out_dir,
                rom_version="BOF3_1.1",
                force=False,
                file_provider=(lambda _: None, []),
            )
            self.assertEqual(cached, manifest)

            # Registry discovery picks up output/sprites/BOF3_1.1/manifest.js
            manifest_js = out_dir / "sprites" / "BOF3_1.1" / "manifest.js"
            manifest_js.unlink()
            reg_path = rebuild_seed_registry(out_dir)
            self.assertTrue(manifest_js.exists())
            reg_text = reg_path.read_text(encoding="utf-8")
            self.assertIn('"sprites":{"BOF3_1.1":"output/sprites/BOF3_1.1/manifest.js"}', reg_text)

    def test_party_sprite_codecs_and_synthetic_bplchar_extraction(self):
        # 1. Test 5-bit packing (3 pixels per uint16)
        packed = struct.pack("<2H", (3 << 10) | (2 << 5) | 1, (6 << 10) | (5 << 5) | 4)
        self.assertEqual(list(unpack_bpl_tex_5bit(packed, 3, 1)), [1, 2, 3, 4, 5, 6])

        # 2. Test 512-byte ring LZSS (literal run of 4 bytes)
        lz_tex = bytes([0x0F, 1, 2, 3, 4])
        self.assertEqual(list(unpack_bpl_tex_lzss(lz_tex, 4)), [1, 2, 3, 4])

        # 3. Test EMI type=1 compression stream (literal run + backreference + 0xFF end)
        raw_payload = b"ABCDABCD"
        # literal count=4 -> byte = 0x20 - 4 = 0x1C; backreference len=4 (0x01), dist=4 -> b=(7<<5)|1=0xE1, b2=0xFC
        comp = struct.pack("<I", len(raw_payload)) + bytes([0xFF, 0xFF, 0x1C]) + b"ABCD" + bytes([0xE1, 0xFC, 0xFF])
        self.assertEqual(decompress_emi_type1(comp), raw_payload)

        # 4. Build synthetic BPLD012.EMI with 3 character blocks (slot 0=ryu child, 1=nina child, 2=garr)
        def _make_char_block(color_word: int) -> bytes:
            # 1 texture (w=4 -> stride=8, h=8, flags=1), 1 palette (32 colors), 1 anim, 6 actions
            tex_pix = bytearray()
            # 8x8 = 64 pixels -> 22 uint16 words of all pixel index 1
            word = (1 << 10) | (1 << 5) | 1
            for _ in range(22):
                tex_pix.extend(struct.pack("<H", word))
            tex_hdr = struct.pack("<HHII", 4, 8, 1, 0)[:8]  # 8-byte header for flags=1
            tex_tbl = struct.pack("<I", 4) + tex_hdr + bytes(tex_pix)

            pal_words = [0] * 32
            pal_words[1] = color_word
            pal_tbl = struct.pack("<I", 4) + struct.pack("<32H", *pal_words)

            anim_bytes = _encode_anim_bytes(steps=[(3, 0)], frames=[[(0, 0, 0, 0, 0)]])
            anim_tbl = struct.pack("<H", 2) + anim_bytes

            # Actions 0..5 all point to tex 0, anim 0, flip 0 (except action 5 -> flip 1)
            act_tbl = bytearray()
            for ai in range(6):
                act_tbl.extend([0, 0, 1 if ai == 5 else 0])
            act_tbl.extend([0xFF, 0xFF, 0xFF])

            off0 = 16
            off1 = off0 + len(tex_tbl)
            off2 = off1 + len(pal_tbl)
            off3 = off2 + len(anim_tbl)
            return struct.pack("<4I", off0, off1, off2, off3) + tex_tbl + pal_tbl + anim_tbl + bytes(act_tbl)

        c0 = _make_char_block(0x001F)  # red
        c1 = _make_char_block(0x03E0)  # green
        c2 = _make_char_block(0x7C00)  # blue
        o0 = 12
        o1 = o0 + len(c0)
        o2 = o1 + len(c1)
        combined = struct.pack("<3I", o0, o1, o2) + c0 + c1 + c2
        # Encode combined purely as EMI type=1 literal blocks (15 bytes max per 0x11 token, or 0x10 + len-16)
        comp_stream = bytearray(struct.pack("<I", len(combined)) + bytes([0xFF, 0xFF]))
        pos = 0
        while pos < len(combined):
            chunk = combined[pos : pos + 255]
            if len(chunk) >= 16:
                comp_stream.append(0x10)
                comp_stream.append(len(chunk) - 16)
            else:
                comp_stream.append(0x20 - len(chunk))
            comp_stream.extend(chunk)
            pos += len(chunk)
        comp_stream.append(0xFF)
        bpld012 = _build_emi([(0x8003B800, 1, bytes(comp_stream))])

        first_emi = _build_emi([(0x8001A000, 0x08, b"\x00" * 64)])
        vfs = {
            "SLUS_004.22": _build_synthetic_exe(AREA_PROGRAM_BASE),
            "BIN/ETC/FIRST.EMI": first_emi,
            "BIN/BPLCHAR/BPLD012.EMI": bpld012,
        }

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "output"
            # Seed a stale v1 manifest first to verify automatic v1 -> v2 cache upgrade
            sdir = out_dir / "sprites" / "BOF3_1.1"
            sdir.mkdir(parents=True, exist_ok=True)
            (sdir / "manifest.json").write_text(
                json.dumps({"schema_version": 1, "rom_version": "BOF3_1.1", "monsters": {"old": {}}}),
                encoding="utf-8",
            )

            manifest = extract_monster_sprites(
                output_dir=out_dir,
                rom_version="BOF3_1.1",
                file_provider=(vfs.get, []),
            )
            self.assertEqual(manifest["schema_version"], SPRITES_SCHEMA_VERSION)
            self.assertEqual(manifest["party_count"], 3)
            self.assertIn("ryu", manifest["party"])
            self.assertIn("nina", manifest["party"])
            self.assertIn("garr", manifest["party"])
            ryu_idle = manifest["party"]["ryu"]["forms"]["child"]["animations"][0]
            self.assertEqual(ryu_idle["label"], "Idle")
            self.assertTrue((Path(tmp) / ryu_idle["sheet"]).exists())
            _parse_png_chunks((Path(tmp) / ryu_idle["sheet"]).read_bytes())


if __name__ == "__main__":
    unittest.main()
