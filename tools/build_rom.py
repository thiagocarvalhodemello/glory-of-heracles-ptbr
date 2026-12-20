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
from font_ptbr import encode_ptbr_string, patch_arm9_font
from patch_graphics import patch_all_graphics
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

    # 2. ARM9 locations
    loc_map = load_tsv_map("translations/arm9_locations.tsv")
    n_loc = patch_arm9_locations(arm9, loc_map)
    print(f"  [OK] Patched {n_loc} ARM9 location names")

    # 3. ARM9 pointer strings
    ptr_map = load_tsv_map("translations/arm9_ptrs.tsv")
    n_ptr = patch_arm9_ptrs(arm9, ptr_map)
    print(f"  [OK] Patched {n_ptr} ARM9 pointer strings")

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

    # 10. NDS Icon/Banner (translated title & credits + recalculated CRC-16)
    rom.iconBanner = patch_icon_banner(bytes(rom.iconBanner))
    crc = struct.unpack_from("<H", rom.iconBanner, 2)[0]
    print(f"  [OK] Patched NDS icon/banner (6/6 languages, CRC16={crc:#06x})")

    os.makedirs(os.path.dirname(ROM_OUT), exist_ok=True)
    rom.saveToFile(ROM_OUT)
    print(f"\nSaved patched ROM -> {ROM_OUT} ({os.path.getsize(ROM_OUT):,} bytes)")


if __name__ == "__main__":
    build()
