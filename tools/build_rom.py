"""Build the fully translated Glory of Heracles (USA) [PT-BR].nds ROM.

Reinserts:
  1. ARM9 8x12 font patch (Ã, Õ, ã, õ at 0xB9..0xBC) via tools/font_ptbr.py
  2. ARM9 location names (translations/arm9_locations.tsv)
  3. ARM9 pointer strings (translations/arm9_ptrs.tsv)
  4. data/scripts/SCEDIC.eng (translations/scedic.tsv)
  5. data/serene/itemdata.eng (translations/itemdata.tsv)
  6. data/flash/DataDictionary.eng (translations/datadictionary.tsv)
  7. data/flash/staffroll.eng (translations/staffroll.tsv)
  8. data/serene/monsdata_e.bin (translations/monsdata.tsv)
  9. Patched UI/Title/GameOver graphics & credits ("Traduções: TheNobre") via tools/patch_graphics.py
"""
import os
import struct
import sys
import ndspy.rom

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arc_tools import parse_arc, rebuild_arc, rebuild_word_table_subfile
from extract_extra_texts import get_bui_sub_specs, get_eos_sub_specs, get_ui_mess_spec
from font_ptbr import encode_ptbr_string, patch_arm9_font
from patch_graphics import patch_all_graphics
from patch_ui_archives import patch_arm9_ui_graphics, patch_bui_ui_graphics, patch_eos_ui_graphics
from validate_tsv import unescape_tsv

ROM_IN = "Glory of Heracles (USA).nds"
ROM_OUT = "build/Glory of Heracles (USA) [PT-BR].nds"
BANNER_TITLE_PTBR = "Glory of Heracles\nTradução: PT-BR\nTraduções: TheNobre"


def nds_crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc >> 1) ^ 0xA001) if (crc & 1) else (crc >> 1)
    return crc


def patch_icon_banner(orig_banner: bytes, title_text: str = BANNER_TITLE_PTBR) -> bytes:
    """Update all 6 NDS banner language title slots (0x240..0x840) and recalculate CRC-16."""
    banner = bytearray(orig_banner)
    encoded = title_text.encode("utf-16le")
    if len(encoded) > 0x100:
        raise ValueError(f"Banner title too long ({len(encoded)} bytes > 256)")
    slot = encoded + b"\x00" * (0x100 - len(encoded))
    for lang_idx in range(6):
        off = 0x240 + lang_idx * 0x100
        if off + 0x100 <= len(banner):
            banner[off : off + 0x100] = slot
    crc = nds_crc16(bytes(banner[0x20:0x840]))
    struct.pack_into("<H", banner, 2, crc)
    return bytes(banner)


def load_tsv_map(path: str) -> dict[str, tuple[str, str, str]]:
    """Return {id: (context, max_bytes, translation_unescaped)} from a 5-column TSV."""
    rows = {}
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    for idx, line in enumerate(lines[1:], start=2):
        parts = line.split("\t")
        if len(parts) != 5:
            raise ValueError(f"{path}:{idx}: expected 5 columns, got {len(parts)}")
        rid, ctx, maxb, orig_esc, trans_esc = parts
        if orig_esc.strip() and not trans_esc.strip():
            raise ValueError(f"{path}:{idx} (id={rid}): untranslated row!")
        rows[rid] = (ctx, maxb, unescape_tsv(trans_esc))
    return rows


def build_scedic(orig_bytes: bytes, tsv_map: dict[str, tuple[str, str, str]]) -> bytes:
    cnt = struct.unpack_from("<I", orig_bytes, 0)[0]
    hdr_size = 4 + (cnt + 1) * 4
    offs = []
    pool = bytearray()
    for i in range(cnt):
        offs.append(hdr_size + len(pool))
        rid = str(i)
        if rid in tsv_map:
            enc = encode_ptbr_string(tsv_map[rid][2])
            pool.extend(enc)
        pool.append(0)
    # Sentinel offset right after last string's NUL, plus 1 trailing NUL (matches original exactly)
    offs.append(hdr_size + len(pool))
    pool.append(0)
    return struct.pack("<I", cnt) + struct.pack(f"<{cnt + 1}I", *offs) + bytes(pool)


def build_table11(orig_bytes: bytes, tsv_map: dict[str, tuple[str, str, str]]) -> bytes:
    cnt = struct.unpack_from("<I", orig_bytes, 0)[0]
    total_slots = cnt * 11
    hdr_size = 4 + (total_slots + 1) * 4
    offs = []
    pool = bytearray()
    for i in range(cnt):
        for s in range(11):
            offs.append(hdr_size + len(pool))
            rid = f"{i}.{s}"
            enc = encode_ptbr_string(tsv_map[rid][2]) if rid in tsv_map else b""
            if s == 0:
                if len(enc) > 61:
                    raise ValueError(f"table11 slot {rid}: {len(enc)} bytes > 61 max for fixed 62-byte slot 0")
                pool.extend(enc)
                pool.extend(b"\x00" * (62 - len(enc)))
            else:
                pool.extend(enc)
                pool.append(0)
    # Sentinel offset right after last slot's NUL, plus 2 trailing NULs (matches original)
    offs.append(hdr_size + len(pool))
    pool.extend(b"\x00\x00")
    return struct.pack("<I", cnt) + struct.pack(f"<{total_slots + 1}I", *offs) + bytes(pool)


def build_itemdata(orig_bytes: bytes, tsv_map: dict[str, tuple[str, str, str]]) -> bytes:
    cnt, _old_sz = struct.unpack_from("<II", orig_bytes, 0)
    offs = []
    pool = bytearray()
    for i in range(cnt):
        for s in (0, 1):
            if len(pool) > 65535:
                raise OverflowError(f"itemdata.eng pool offset {len(pool)} exceeds uint16 max (65535)!")
            offs.append(len(pool))
            rid = f"{i}.{s}"
            if rid in tsv_map:
                enc = encode_ptbr_string(tsv_map[rid][2])
                pool.extend(enc)
            pool.append(0)
    assert len(pool) <= 65535, f"itemdata.eng pool size {len(pool)} exceeds uint16 limit!"
    return struct.pack("<II", cnt, len(pool)) + struct.pack(f"<{cnt * 2}H", *offs) + bytes(pool)


def patch_monsdata(orig_bytes: bytes, tsv_map: dict[str, tuple[str, str, str]]) -> bytes:
    out = bytearray(orig_bytes)
    cnt = struct.unpack_from("<I", out, 0)[0]
    for i in range(cnt):
        off = 4 + i * 316 + 296
        if off >= len(out):
            break
        rid = str(i)
        if rid not in tsv_map:
            continue
        avail = min(20, len(out) - off)
        enc = encode_ptbr_string(tsv_map[rid][2])
        if len(enc) > avail - 1:
            raise ValueError(f"monsdata id={rid}: {len(enc)} bytes > {avail - 1}")
        out[off : off + avail] = enc + b"\x00" * (avail - len(enc))
    return bytes(out)


def patch_arm9_locations(arm9: bytearray, tsv_map: dict[str, tuple[str, str, str]]):
    start = 0xF76BC
    stride = 36
    patched = 0
    for rid, (ctx, maxb, trans) in tsv_map.items():
        idx = int(rid)
        off = start + idx * stride
        enc = encode_ptbr_string(trans)
        if len(enc) > 31:
            raise ValueError(f"arm9_locations id={rid}: {len(enc)} bytes > 31")
        arm9[off : off + 32] = enc + b"\x00" * (32 - len(enc))
        patched += 1
    return patched


def patch_arm9_worldmap(arm9: bytearray, tsv_map: dict[str, tuple[str, str, str]]):
    start = 0xF12D0
    stride = 36
    patched = 0
    for rid, (ctx, maxb, trans) in tsv_map.items():
        idx = int(rid)
        off = start + idx * stride
        enc = encode_ptbr_string(trans)
        if len(enc) > 31:
            raise ValueError(f"arm9_worldmap id={rid}: {len(enc)} bytes > 31")
        arm9[off : off + 32] = enc + b"\x00" * (32 - len(enc))
        patched += 1
    return patched


def group_sub_translations(tsv_map: dict[str, tuple[str, str, str]]) -> dict[int, dict[int, str]]:
    """Group '{sub_idx}.{ptr_idx}' TSV keys into {sub_idx: {ptr_idx: translation}}."""
    grouped: dict[int, dict[int, str]] = {}
    for rid, (_, _, trans) in tsv_map.items():
        sub_s, ptr_s = rid.split(".")
        grouped.setdefault(int(sub_s), {})[int(ptr_s)] = trans
    return grouped


ARM9_RECORDS_PTBR: dict[int, str] = {
    0x135220: "Arrastar 1",
    0x135240: "Arrastar 2",
    0x135260: "Arrastar 3",
    0x135280: "Numerais 1",
    0x1352A0: "Numerais 2",
    0x1352C0: "Numerais 3",
    0x135340: "Na Mosca 1",
    0x135360: "Na Mosca 2",
    0x135380: "Na Mosca 3",
    0x1353A0: "Batedor 1",
    0x1353C0: "Batedor 2",
    0x1353E0: "Batedor 3",
    0x135460: "Trava Mental 1",
    0x135480: "Roleta 1",
    0x1354A0: "Traçador 1",
    0x1354C0: "Imitador 1",
    0x135580: "Tiro Certeiro 1",
    0x1355A0: "Linha de Força 1",
    0x1355C0: "Soltura Precisa 1",
    0x1356A0: "Impacto Máximo 1",
    0x1356C0: "Dose Dupla 1",
    0x1356E0: "Dose Tripla 1",
    0x1357E0: "Gota de Éter 1",
    0x135800: "Esferas Velozes 1",
    0x1359A0: "Eris (Adulta)",
    0x1359C0: "Axios (Fundido)",
    0x1359E0: "Ninfa da Terra",
    0x135A00: "Ninfa da Água",
    0x135A20: "Ninfa do Vento",
}


def patch_arm9_records(arm9: bytearray) -> int:
    """Patch fixed 28-byte Records/Practice minigame & party strings at ARM9 0x135220..0x135a20."""
    for off, trans in ARM9_RECORDS_PTBR.items():
        enc = encode_ptbr_string(trans)
        if len(enc) > 27:
            raise ValueError(f"arm9_record {off:#x}: {len(enc)} bytes > 27")
        arm9[off : off + 28] = enc + b"\x00" * (28 - len(enc))
    return len(ARM9_RECORDS_PTBR)


def patch_arm9_ptrs(arm9: bytearray, tsv_map: dict[str, tuple[str, str, str]]):
    patched = 0
    for rid, (ctx, maxb, trans) in tsv_map.items():
        toff = int(rid, 16)
        mb = int(maxb)
        enc = encode_ptbr_string(trans)
        if len(enc) > mb:
            raise ValueError(f"arm9_ptrs id={rid}: {len(enc)} bytes > max_bytes {mb}: {trans!r}")
        # Write encoded bytes + NUL terminator, zero-padding up to mb + 1
        arm9[toff : toff + mb + 1] = enc + b"\x00" * (mb + 1 - len(enc))
        patched += 1
    return patched


def build():
    print(f"Loading {ROM_IN}...")
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_IN)
    arm9 = bytearray(rom.arm9)

    # 1. Font patch
    patch_arm9_font(arm9)
    print("  [OK] Patched ARM9 8x12 font (Ã, Õ, ã, õ at 0xB9..0xBC)")

    # 2. ARM9 locations & world map regions
    loc_map = load_tsv_map("translations/arm9_locations.tsv")
    n_loc = patch_arm9_locations(arm9, loc_map)
    print(f"  [OK] Patched {n_loc} ARM9 location names")

    wm_map = load_tsv_map("translations/arm9_worldmap.tsv")
    n_wm = patch_arm9_worldmap(arm9, wm_map)
    print(f"  [OK] Patched {n_wm} ARM9 world map region names")

    # 3. ARM9 pointer strings & records/practice table
    ptr_map = load_tsv_map("translations/arm9_ptrs.tsv")
    n_ptr = patch_arm9_ptrs(arm9, ptr_map)
    print(f"  [OK] Patched {n_ptr} ARM9 pointer strings")

    n_rec = patch_arm9_records(arm9)
    print(f"  [OK] Patched {n_rec} ARM9 Records/Practice minigame & party names")

    # 3b. ARM9 embedded field pause menu, battle log & dialogue Yes/No graphics
    patch_arm9_ui_graphics(arm9, preview_dir="assets/translated/ui")
    print("  [OK] Patched ARM9 embedded UI buttons (Field Menu, Battle Log/Advice, Dialogue Sim/Não)")

    rom.arm9 = bytes(arm9)

    # 4. SCEDIC.eng
    scedic_map = load_tsv_map("translations/scedic.tsv")
    scedic_orig = bytes(rom.getFileByName("data/scripts/SCEDIC.eng"))
    scedic_new = build_scedic(scedic_orig, scedic_map)
    rom.setFileByName("data/scripts/SCEDIC.eng", scedic_new)
    print(f"  [OK] Rebuilt data/scripts/SCEDIC.eng ({len(scedic_orig)} -> {len(scedic_new)} bytes, {len(scedic_map)} strings)")

    # 5. itemdata.eng
    item_map = load_tsv_map("translations/itemdata.tsv")
    item_orig = bytes(rom.getFileByName("data/serene/itemdata.eng"))
    item_new = build_itemdata(item_orig, item_map)
    rom.setFileByName("data/serene/itemdata.eng", item_new)
    print(f"  [OK] Rebuilt data/serene/itemdata.eng ({len(item_orig)} -> {len(item_new)} bytes, {len(item_map)} strings)")

    # 6. DataDictionary.eng
    dict_map = load_tsv_map("translations/datadictionary.tsv")
    dict_orig = bytes(rom.getFileByName("data/flash/DataDictionary.eng"))
    dict_new = build_table11(dict_orig, dict_map)
    rom.setFileByName("data/flash/DataDictionary.eng", dict_new)
    print(f"  [OK] Rebuilt data/flash/DataDictionary.eng ({len(dict_orig)} -> {len(dict_new)} bytes, {len(dict_map)} strings)")

    # 7. staffroll.eng
    staff_map = load_tsv_map("translations/staffroll.tsv")
    staff_orig = bytes(rom.getFileByName("data/flash/staffroll.eng"))
    staff_new = build_table11(staff_orig, staff_map)
    rom.setFileByName("data/flash/staffroll.eng", staff_new)
    print(f"  [OK] Rebuilt data/flash/staffroll.eng ({len(staff_orig)} -> {len(staff_new)} bytes, {len(staff_map)} strings)")

    # 8. monsdata_e.bin
    mons_map = load_tsv_map("translations/monsdata.tsv")
    mons_orig = bytes(rom.getFileByName("data/serene/monsdata_e.bin"))
    mons_new = patch_monsdata(mons_orig, mons_map)
    rom.setFileByName("data/serene/monsdata_e.bin", mons_new)
    print(f"  [OK] Patched data/serene/monsdata_e.bin ({len(mons_map)} monster names)")

    # 9. Graphics & title credits
    gfx_done = patch_all_graphics(rom, save_previews=True)
    print(f"  [OK] Patched graphics: {', '.join(gfx_done)}")

    # 9b. UI_Mess.arc (options, battle, shop, collection UI strings)
    uim_orig = bytes(rom.getFileByName("data/bui/UI_Mess.arc"))
    _, uim_entries = parse_arc(uim_orig, 0x20)
    uim_sub = uim_entries[0][2]
    uim_ptrs, uim_ps, uim_pe = get_ui_mess_spec(uim_sub)
    uim_trans = group_sub_translations(load_tsv_map("translations/ui_mess.tsv"))[0]
    uim_new_sub = rebuild_word_table_subfile(uim_sub, uim_ptrs, uim_ps, uim_pe, uim_trans)
    uim_new = rebuild_arc(uim_orig, 0x20, {0: uim_new_sub})
    rom.setFileByName("data/bui/UI_Mess.arc", uim_new)
    print(f"  [OK] Rebuilt data/bui/UI_Mess.arc ({len(uim_orig)} -> {len(uim_new)} bytes, {len(uim_trans)} strings)")

    # 9c. EOS_DATA.arc (texts sub[2,3] + UI graphics sub[13,19,20,21,109,110,112])
    eos_orig = bytes(rom.getFileByName("data/flash/EOS_DATA.arc"))
    _, eos_entries = parse_arc(eos_orig, 0x20)
    eos_repls = patch_eos_ui_graphics(eos_entries, preview_dir="assets/translated/ui")
    eos_trans_by_sub = group_sub_translations(load_tsv_map("translations/eos_texts.tsv"))
    for sub_idx, ptrs, ps, pe, tail_ptrs, extra_nul in get_eos_sub_specs(eos_entries):
        eos_repls[sub_idx] = rebuild_word_table_subfile(
            eos_entries[sub_idx][2], ptrs, ps, pe, eos_trans_by_sub[sub_idx], tail_ptrs, extra_nul=extra_nul
        )
    eos_new = rebuild_arc(eos_orig, 0x20, eos_repls)
    rom.setFileByName("data/flash/EOS_DATA.arc", eos_new)
    print(f"  [OK] Rebuilt data/flash/EOS_DATA.arc ({len(eos_orig)} -> {len(eos_new)} bytes, 2 text + 7 UI graphic subfiles)")

    # 9d. BUI_DATA.arc (tutorials & external texts sub[38..40,98] + UI graphics sub[65,88,89,107,110,119,122,134,141,142])
    bui_orig = bytes(rom.getFileByName("data/bui/BUI_DATA.arc"))
    _, bui_entries = parse_arc(bui_orig, 0x28)
    bui_repls, s98_tilemap_patches = patch_bui_ui_graphics(bui_entries, preview_dir="assets/translated/ui")
    bui_trans_by_sub = group_sub_translations(load_tsv_map("translations/bui_texts.tsv"))
    for sub_idx, ptrs, ps, pe, tail_ptrs, extra_nul in get_bui_sub_specs(bui_entries):
        sub_src = bui_entries[sub_idx][2]
        if sub_idx == 98 and s98_tilemap_patches:
            sub_mod = bytearray(sub_src)
            for off, val in s98_tilemap_patches.items():
                struct.pack_into("<H", sub_mod, off, val)
            sub_src = bytes(sub_mod)
        bui_repls[sub_idx] = rebuild_word_table_subfile(
            sub_src, ptrs, ps, pe, bui_trans_by_sub[sub_idx], tail_ptrs, extra_nul=extra_nul
        )
    bui_new = rebuild_arc(bui_orig, 0x28, bui_repls)
    rom.setFileByName("data/bui/BUI_DATA.arc", bui_new)
    print(f"  [OK] Rebuilt data/bui/BUI_DATA.arc ({len(bui_orig)} -> {len(bui_new)} bytes, 4 text + 10 UI graphic subfiles + {len(s98_tilemap_patches)} s98 tilemap patches)")

    # 10. NDS Icon/Banner (translated title & credits + recalculated CRC-16)
    rom.iconBanner = patch_icon_banner(bytes(rom.iconBanner))
    crc = struct.unpack_from("<H", rom.iconBanner, 2)[0]
    print(f"  [OK] Patched NDS icon/banner (6/6 languages, CRC16={crc:#06x})")

    os.makedirs(os.path.dirname(ROM_OUT), exist_ok=True)
    rom.saveToFile(ROM_OUT)
    print(f"\nSaved patched ROM -> {ROM_OUT} ({os.path.getsize(ROM_OUT):,} bytes)")


if __name__ == "__main__":
    build()
