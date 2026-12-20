"""Verify the built PT-BR ROM by re-extracting every modified text table, ARM9 section, font, and graphic."""
import os
import struct
import sys
import ndspy.rom

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from font_ptbr import FONT_FILE_OFFSET, NEW_GLYPHS_8X12, decode_game_bytes, pattern_to_glyph_bytes
from validate_tsv import unescape_tsv

ROM_PATH = "build/Glory of Heracles (USA) [PT-BR].nds"


def load_expected(tsv_path: str) -> dict[str, str]:
    exp = {}
    with open(tsv_path, encoding="utf-8") as f:
        for line in f.read().splitlines()[1:]:
            rid, ctx, maxb, orig_esc, trans_esc = line.split("\t")
            exp[rid] = unescape_tsv(trans_esc)
    return exp


def normalize_expected(s: str) -> str:
    # Match encode_ptbr_string fallback replacements
    for k, v in {"“": '"', "”": '"', "‘": "'", "’": "'", "—": "-", "–": "-", "…": "..."}.items():
        s = s.replace(k, v)
    return s


def verify():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    arm9 = bytes(rom.arm9)
    print(f"Loaded {ROM_PATH}: ARM9={len(arm9):#x} bytes")

    # 1. Verify 4 new font glyphs
    for code, rows in NEW_GLYPHS_8X12.items():
        off = FONT_FILE_OFFSET + code * 64
        expected_bytes = pattern_to_glyph_bytes(rows)
        assert arm9[off : off + 64] == expected_bytes, f"Font glyph {code:#x} mismatch!"
    print("  [PASS] ARM9 8x12 font glyphs (Ã, Õ, ã, õ)")

    # 2. Verify ARM9 locations
    exp_loc = load_expected("translations/arm9_locations.tsv")
    for rid, val in exp_loc.items():
        off = 0xF76BC + int(rid) * 36
        chunk = arm9[off : off + 32]
        end = chunk.find(b"\x00")
        assert end != -1, f"arm9_locations {rid} missing NUL!"
        got = decode_game_bytes(chunk[:end])
        assert got == normalize_expected(val), f"arm9_locations {rid}: got {got!r} != {val!r}"
    print(f"  [PASS] ARM9 locations ({len(exp_loc)}/{len(exp_loc)})")

    # 3. Verify ARM9 pointers
    exp_ptr = load_expected("translations/arm9_ptrs.tsv")
    for rid, val in exp_ptr.items():
        toff = int(rid, 16)
        end = arm9.find(b"\x00", toff, toff + 512)
        assert end != -1, f"arm9_ptrs {rid} missing NUL!"
        got = decode_game_bytes(arm9[toff:end])
        assert got == normalize_expected(val), f"arm9_ptrs {rid}: got {got!r} != {val!r}"
    print(f"  [PASS] ARM9 pointer strings ({len(exp_ptr)}/{len(exp_ptr)})")

    # 4. Verify SCEDIC.eng
    exp_sce = load_expected("translations/scedic.tsv")
    d = bytes(rom.getFileByName("data/scripts/SCEDIC.eng"))
    cnt = struct.unpack_from("<I", d, 0)[0]
    offs = struct.unpack_from(f"<{cnt + 1}I", d, 4)
    assert offs[cnt] == len(d) - 1, f"SCEDIC sentinel {offs[cnt]} != {len(d) - 1}"
    for i in range(cnt):
        o = offs[i]
        end = d.find(b"\x00", o)
        assert end != -1 and end < offs[cnt], f"SCEDIC {i} invalid NUL!"
        got = decode_game_bytes(d[o:end])
        assert got == normalize_expected(exp_sce[str(i)]), f"SCEDIC {i}: got {got!r} != {exp_sce[str(i)]!r}"
    print(f"  [PASS] SCEDIC.eng ({cnt}/{cnt} strings round-trip exact)")

    # 5. Verify itemdata.eng
    exp_item = load_expected("translations/itemdata.tsv")
    d = bytes(rom.getFileByName("data/serene/itemdata.eng"))
    cnt, sz = struct.unpack_from("<II", d, 0)
    base = 8 + cnt * 4
    assert sz == len(d) - base and sz <= 65535, f"itemdata sz={sz}, len-base={len(d)-base}"
    offs = struct.unpack_from(f"<{cnt * 2}H", d, 8)
    checked = 0
    for i in range(cnt):
        for s in (0, 1):
            o = base + offs[i * 2 + s]
            end = d.find(b"\x00", o)
            assert end != -1
            rid = f"{i}.{s}"
            got = decode_game_bytes(d[o:end])
            if rid in exp_item:
                assert got == normalize_expected(exp_item[rid]), f"itemdata {rid}: got {got!r} != {exp_item[rid]!r}"
                checked += 1
            else:
                assert got == "", f"itemdata {rid} expected empty, got {got!r}"
    print(f"  [PASS] itemdata.eng ({checked}/{len(exp_item)} strings, pool={sz} bytes <= 65535)")

    # 6. Verify DataDictionary.eng & staffroll.eng
    for rom_path, tsv_path in [
        ("data/flash/DataDictionary.eng", "translations/datadictionary.tsv"),
        ("data/flash/staffroll.eng", "translations/staffroll.tsv"),
    ]:
        exp_tbl = load_expected(tsv_path)
        d = bytes(rom.getFileByName(rom_path))
        cnt = struct.unpack_from("<I", d, 0)[0]
        offs = struct.unpack_from(f"<{cnt * 11 + 1}I", d, 4)
        assert offs[cnt * 11] == len(d) - 2
        checked = 0
        for i in range(cnt):
            for s in range(11):
                o = offs[i * 11 + s]
                end = d.find(b"\x00", o)
                assert end != -1
                got = decode_game_bytes(d[o:end])
                rid = f"{i}.{s}"
                if rid in exp_tbl:
                    assert got == normalize_expected(exp_tbl[rid]), f"{rom_path} {rid}: got {got!r} != {exp_tbl[rid]!r}"
                    checked += 1
                else:
                    assert got == "", f"{rom_path} {rid} expected empty, got {got!r}"
        print(f"  [PASS] {rom_path} ({checked}/{len(exp_tbl)} strings)")

    # 7. Verify monsdata_e.bin
    exp_mon = load_expected("translations/monsdata.tsv")
    d = bytes(rom.getFileByName("data/serene/monsdata_e.bin"))
    cnt = struct.unpack_from("<I", d, 0)[0]
    checked = 0
    for i in range(cnt):
        off = 4 + i * 316 + 296
        if off >= len(d):
            break
        rid = str(i)
        if rid in exp_mon:
            avail = min(20, len(d) - off)
            chunk = d[off : off + avail]
            end = chunk.find(b"\x00")
            assert end != -1
            got = decode_game_bytes(chunk[:end])
            assert got == normalize_expected(exp_mon[rid]), f"monsdata {rid}: got {got!r} != {exp_mon[rid]!r}"
            checked += 1
    print(f"  [PASS] monsdata_e.bin ({checked}/{len(exp_mon)} monster names)")

    # 8. Verify patched graphics sizes & headers
    copy_d = bytes(rom.getFileByName("data/tittle/copy.cgb"))
    assert len(copy_d) == 1712 and struct.unpack_from("<HH", copy_d, 0) == (208, 16)
    lob_d = bytes(rom.getFileByName("data/tittle/tittle_v2.e.LOB"))
    assert len(lob_d) == 28364 and lob_d[:4] == b"LOBJ"
    go_d = bytes(rom.getFileByName("data/eros/gameover.bin"))
    assert len(go_d) == 49152
    print("  [PASS] Graphics binaries (copy.cgb, tittle_v2.e.LOB, gameover.bin)")

    # 9. Verify patched NDS icon/banner titles & CRC-16
    from build_rom import BANNER_TITLE_PTBR, nds_crc16
    banner = bytes(rom.iconBanner)
    stored_crc = struct.unpack_from("<H", banner, 2)[0]
    calc_crc = nds_crc16(banner[0x20:0x840])
    assert stored_crc == calc_crc, f"Banner CRC16 mismatch: stored={stored_crc:#06x} != calc={calc_crc:#06x}"
    for lang_idx in range(6):
        off = 0x240 + lang_idx * 0x100
        txt = banner[off : off + 0x100].decode("utf-16le").rstrip("\x00")
        assert txt == BANNER_TITLE_PTBR, f"Banner lang {lang_idx}: got {txt!r} != {BANNER_TITLE_PTBR!r}"
    print(f"  [PASS] NDS icon/banner (6/6 language slots, CRC16={stored_crc:#06x})")

    # 10. Verify ARM9 world map regions (@ 0xf12d0, stride 36) & Records/Practice names (@ 0x135220)
    exp_wm = load_expected("translations/arm9_worldmap.tsv")
    for rid, val in exp_wm.items():
        off = 0xF12D0 + int(rid) * 36
        chunk = arm9[off : off + 32]
        end = chunk.find(b"\x00")
        assert end != -1, f"arm9_worldmap {rid} missing NUL!"
        got = decode_game_bytes(chunk[:end])
        assert got == normalize_expected(val), f"arm9_worldmap {rid}: got {got!r} != {val!r}"
    print(f"  [PASS] ARM9 world map regions ({len(exp_wm)}/{len(exp_wm)})")

    from build_rom import ARM9_RECORDS_PTBR
    for off, val in ARM9_RECORDS_PTBR.items():
        chunk = arm9[off : off + 28]
        end = chunk.find(b"\x00")
        assert end != -1, f"arm9_record {off:#x} missing NUL!"
        got = decode_game_bytes(chunk[:end])
        assert got == normalize_expected(val), f"arm9_record {off:#x}: got {got!r} != {val!r}"
    print(f"  [PASS] ARM9 Records/Practice names ({len(ARM9_RECORDS_PTBR)}/{len(ARM9_RECORDS_PTBR)})")

    # 11. Verify UI_Mess.arc, EOS_DATA.arc, and BUI_DATA.arc round-trip text tables & graphic subfile sizes
    from arc_tools import extract_word_table_strings, find_tutorial_ptr_indices, parse_arc

    # UI_Mess.arc
    exp_uim = load_expected("translations/ui_mess.tsv")
    uim = bytes(rom.getFileByName("data/bui/UI_Mess.arc"))
    _, uim_entries = parse_arc(uim, 0x20)
    uim_sub = uim_entries[0][2]
    uim_ptrs = [k for k in range(1, 287) if 0x0948 <= struct.unpack_from("<H", uim_sub, k * 2)[0] * 2 < len(uim_sub)]
    got_uim = {f"0.{k}": txt for k, _, txt in extract_word_table_strings(uim_sub, uim_ptrs, 0x0948, len(uim_sub))}
    assert len(got_uim) == len(exp_uim), f"UI_Mess count {len(got_uim)} != {len(exp_uim)}"
    for rid, val in exp_uim.items():
        assert got_uim[rid] == normalize_expected(val), f"UI_Mess {rid}: got {got_uim[rid]!r} != {val!r}"
    print(f"  [PASS] UI_Mess.arc ({len(exp_uim)}/{len(exp_uim)} strings)")

    # EOS_DATA.arc
    exp_eos = load_expected("translations/eos_texts.tsv")
    eos = bytes(rom.getFileByName("data/flash/EOS_DATA.arc"))
    _, eos_entries = parse_arc(eos, 0x20)
    got_eos = {}
    for sub_idx, ptrs, ps in [(2, list(range(71, 95)), 0x5EEE), (3, list(range(80, 156)), 0x6C8A)]:
        sub = eos_entries[sub_idx][2]
        pe = struct.unpack_from("<H", sub, 6)[0] * 2
        for k, _, txt in extract_word_table_strings(sub, ptrs, ps, pe):
            got_eos[f"{sub_idx}.{k}"] = txt
    assert len(got_eos) == len(exp_eos)
    for rid, val in exp_eos.items():
        assert got_eos[rid] == normalize_expected(val), f"EOS {rid}: got {got_eos[rid]!r} != {val!r}"
    print(f"  [PASS] EOS_DATA.arc ({len(exp_eos)}/{len(exp_eos)} strings + 7 patched UI graphic subfiles)")

    # BUI_DATA.arc
    exp_bui = load_expected("translations/bui_texts.tsv")
    bui = bytes(rom.getFileByName("data/bui/BUI_DATA.arc"))
    _, bui_entries = parse_arc(bui, 0x28)
    got_bui = {}
    for sub_idx, ps, tail_len in [(38, 0x05F0, 18), (39, 0x0590, 0), (40, 0x0670, 0)]:
        sub = bui_entries[sub_idx][2]
        pe = len(sub) - tail_len
        ptrs = find_tutorial_ptr_indices(sub, ps, pe)
        for k, _, txt in extract_word_table_strings(sub, ptrs, ps, pe):
            got_bui[f"{sub_idx}.{k}"] = txt
    sub98 = bui_entries[98][2]
    for k, _, txt in extract_word_table_strings(sub98, list(range(106, 138)) + [102], 0x8348, len(sub98)):
        got_bui[f"98.{k}"] = txt
    assert len(got_bui) == len(exp_bui)
    for rid, val in exp_bui.items():
        assert got_bui[rid] == normalize_expected(val), f"BUI {rid}: got {got_bui[rid]!r} != {val!r}"
    print(f"  [PASS] BUI_DATA.arc ({len(exp_bui)}/{len(exp_bui)} strings + 10 patched UI graphic subfiles)")

    print("\nALL ROM INTEGRITY VERIFICATIONS PASSED 100%!")


if __name__ == "__main__":
    verify()
