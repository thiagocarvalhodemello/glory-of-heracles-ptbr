"""Extract all remaining hidden text tables (ARM9 world map, UI_Mess.arc, EOS_DATA.arc, BUI_DATA.arc)
and verify 100% bit-exact round-trip reconstruction of all 3 archives with original English strings.
"""
import os
import struct
import sys
import ndspy.rom

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arc_tools import (
    extract_word_table_strings,
    find_tutorial_ptr_indices,
    parse_arc,
    rebuild_arc,
    rebuild_word_table_subfile,
)
from extract_all_texts import escape_tsv, write_tsv
from font_ptbr import decode_game_bytes

ROM_PATH = "Glory of Heracles (USA).nds"
OUT_DIR = "translations"


def get_ui_mess_spec(sub: bytes):
    pool_start = 0x0948
    pool_end = len(sub)
    ptrs = []
    for k in range(1, 287):
        v = struct.unpack_from("<H", sub, k * 2)[0] * 2
        if pool_start <= v < pool_end:
            ptrs.append(k)
    return ptrs, pool_start, pool_end


def get_eos_sub_specs(eos_entries):
    # sub[2]: u16[71..94], pool 0x5eee..u16[3]*2, tail ptrs u16[3..6]
    sub2 = eos_entries[2][2]
    pool_end2 = struct.unpack_from("<H", sub2, 6)[0] * 2
    spec2 = (2, list(range(71, 95)), 0x5EEE, pool_end2, [3, 4, 5, 6], False)

    # sub[3]: u16[80..155], pool 0x6c8a..u16[3]*2, tail ptrs u16[3..6]
    sub3 = eos_entries[3][2]
    pool_end3 = struct.unpack_from("<H", sub3, 6)[0] * 2
    spec3 = (3, list(range(80, 156)), 0x6C8A, pool_end3, [3, 4, 5, 6], False)
    return [spec2, spec3]


def get_bui_sub_specs(bui_entries):
    specs = []
    # Tutorials: sub[38] (pool 0x5f0..0x13ca), sub[39] (0x590..end), sub[40] (0x670..end)
    for sub_idx, pstart, pend in [
        (38, 0x05F0, 0x13CA),
        (39, 0x0590, len(bui_entries[39][2])),
        (40, 0x0670, len(bui_entries[40][2])),
    ]:
        sub = bui_entries[sub_idx][2]
        ptrs = find_tutorial_ptr_indices(sub, pstart, pend)
        specs.append((sub_idx, ptrs, pstart, pend, [], True))
    # External data: sub[98], u16[102] + u16[106..137], pool 0x8348..end
    sub98 = bui_entries[98][2]
    specs.append((98, list(range(106, 138)) + [102], 0x8348, len(sub98), [], False))
    return specs


def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)

    # 1. ARM9 world map region names (@ 0xf12d0, stride 36, 19 non-blank entries)
    arm9 = bytes(rom.arm9)
    wm_rows = []
    for i in range(19):
        off = 0xF12D0 + i * 36
        chunk = arm9[off : off + 32]
        end = chunk.find(b"\x00")
        raw = chunk[:end] if end != -1 else chunk
        wm_rows.append((str(i), f"wmap@{off:#x}", "31", decode_game_bytes(raw)))
    write_tsv(os.path.join(OUT_DIR, "arm9_worldmap.tsv"), wm_rows)

    # 2. UI_Mess.arc
    uim = bytes(rom.getFileByName("data/bui/UI_Mess.arc"))
    _, uim_entries = parse_arc(uim, 0x20)
    uim_sub = uim_entries[0][2]
    uim_ptrs, uim_ps, uim_pe = get_ui_mess_spec(uim_sub)
    uim_extracted = extract_word_table_strings(uim_sub, uim_ptrs, uim_ps, uim_pe)
    uim_rows = [(f"0.{k}", f"uimess@{boff:#x}", "", txt) for k, boff, txt in uim_extracted]
    write_tsv(os.path.join(OUT_DIR, "ui_mess.tsv"), uim_rows)

    # Bit-exact round-trip check for UI_Mess.arc
    rebuilt_uim_sub = rebuild_word_table_subfile(
        uim_sub, uim_ptrs, uim_ps, uim_pe, {k: txt for k, _, txt in uim_extracted}
    )
    rebuilt_uim = rebuild_arc(uim, 0x20, {0: rebuilt_uim_sub})
    print(f"  UI_Mess.arc round-trip: orig={len(uim)} rebuilt={len(rebuilt_uim)} BIT-IDENTICAL={uim == rebuilt_uim}")

    # 3. EOS_DATA.arc (sub[2], sub[3])
    eos = bytes(rom.getFileByName("data/flash/EOS_DATA.arc"))
    _, eos_entries = parse_arc(eos, 0x20)
    eos_rows = []
    eos_repls = {}
    for sub_idx, ptrs, ps, pe, tail_ptrs, extra_nul in get_eos_sub_specs(eos_entries):
        sub = eos_entries[sub_idx][2]
        ext = extract_word_table_strings(sub, ptrs, ps, pe)
        for k, boff, txt in ext:
            eos_rows.append((f"{sub_idx}.{k}", f"eos_s{sub_idx}@{boff:#x}", "", txt))
        rebuilt_sub = rebuild_word_table_subfile(sub, ptrs, ps, pe, {k: txt for k, _, txt in ext}, tail_ptrs, extra_nul=extra_nul)
        print(f"  EOS sub[{sub_idx}] round-trip: orig={len(sub)} rebuilt={len(rebuilt_sub)} BIT-IDENTICAL={sub == rebuilt_sub}")
        eos_repls[sub_idx] = rebuilt_sub
    write_tsv(os.path.join(OUT_DIR, "eos_texts.tsv"), eos_rows)
    rebuilt_eos = rebuild_arc(eos, 0x20, eos_repls)
    print(f"  EOS_DATA.arc round-trip: orig={len(eos)} rebuilt={len(rebuilt_eos)} BIT-IDENTICAL={eos == rebuilt_eos}")

    # 4. BUI_DATA.arc (sub[38], sub[39], sub[40], sub[98])
    bui = bytes(rom.getFileByName("data/bui/BUI_DATA.arc"))
    _, bui_entries = parse_arc(bui, 0x28)
    bui_rows = []
    bui_repls = {}
    for sub_idx, ptrs, ps, pe, tail_ptrs, extra_nul in get_bui_sub_specs(bui_entries):
        sub = bui_entries[sub_idx][2]
        ext = extract_word_table_strings(sub, ptrs, ps, pe)
        for k, boff, txt in ext:
            bui_rows.append((f"{sub_idx}.{k}", f"bui_s{sub_idx}@{boff:#x}", "", txt))
        rebuilt_sub = rebuild_word_table_subfile(sub, ptrs, ps, pe, {k: txt for k, _, txt in ext}, tail_ptrs, extra_nul=extra_nul)
        print(f"  BUI sub[{sub_idx}] round-trip: orig={len(sub)} rebuilt={len(rebuilt_sub)} BIT-IDENTICAL={sub == rebuilt_sub}")
        bui_repls[sub_idx] = rebuilt_sub
    write_tsv(os.path.join(OUT_DIR, "bui_texts.tsv"), bui_rows)
    rebuilt_bui = rebuild_arc(bui, 0x28, bui_repls)
    print(f"  BUI_DATA.arc round-trip: orig={len(bui)} rebuilt={len(rebuilt_bui)} BIT-IDENTICAL={bui == rebuilt_bui}")


if __name__ == "__main__":
    main()
