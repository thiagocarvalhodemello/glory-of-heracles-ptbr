"""Analyze font archives (hg12x12b.arc, hg12x12.arc, bgfont.cgx) and ARM9 font/text routines."""
import struct
import ndspy.rom

ROM_PATH = "Glory of Heracles (USA).nds"

def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    arm9 = bytes(rom.arm9)
    ram_base = rom.arm9RamAddress
    print(f"ARM9: len={len(arm9):#x}, ram_base={ram_base:#x}")

    # Find references to all font-related strings
    for pat in [b"data/serene/hg12x12b.arc", b"data/serene/hg12x12.arc", b"HG-FONT TABLE", b"HG-FONT", b"FONT8x12", b"data/wmp/bgfont.cgx"]:
        off = arm9.find(pat)
        if off == -1:
            print(f"String {pat!r}: NOT FOUND")
            continue
        addr = ram_base + off
        print(f"String {pat!r} at file={off:#x} RAM={addr:#x}")
        packed = struct.pack("<I", addr)
        pos = 0
        while True:
            i = arm9.find(packed, pos)
            if i == -1:
                break
            print(f"  -> ref at file={i:#x} RAM={ram_base+i:#x}")
            pos = i + 4

    # Inspect hg12x12b.arc sub[0], sub[1], sub[2] thoroughly
    d = bytes(rom.getFileByName("data/serene/hg12x12b.arc"))
    off0, sz0 = struct.unpack_from("<II", d, 0x20)
    off1, sz1 = struct.unpack_from("<II", d, 0x20 + 12)
    off2, sz2 = struct.unpack_from("<II", d, 0x20 + 24)
    print(f"\nhg12x12b.arc: sub0=({off0:#x},{sz0}), sub1=({off1:#x},{sz1}), sub2=({off2:#x},{sz2})")
    entries = struct.unpack_from(f"<{sz0//2}H", d, off0)
    pairs = [(entries[i], entries[i+1]) for i in range(0, len(entries), 2)]
    print(f"  sub0 entries: {len(pairs)}, max glyph idx: {max(p[1] for p in pairs)}")
    # Print first 120 SJIS codes in sub0
    print("  First 40 pairs:", [(hex(c), idx) for c, idx in pairs[:40]])
    # Check 0x82xx entries
    s82 = [(hex(c), idx) for c, idx in pairs if 0x8200 <= c <= 0x82ff]
    print(f"  0x82xx ({len(s82)}):", s82[:30])

    # Check if there is an ASCII bitmap font in ARM9 or anywhere in ROM!
    # Look for a contiguous 1bpp/4bpp ASCII font or width table
    # Check bytes around RAM 0x020a82c4 (file 0xa82c4)
    print("\n--- Literal pool around 0xa82c4 ---")
    for o in range(0xa82a0, 0xa8340, 4):
        v = struct.unpack_from("<I", arm9, o)[0]
        print(f"  {ram_base+o:#010x}: {v:#010x}")

    # Also search for 0x81 / 0x9f / 0xe0 / 0xfc Shift-JIS checks in ARM9 near 0xa8000..0xb0000
    # and search for ALL references to the globals stored near 0xa82c4!
    # Wait: let's see what RAM addresses are referenced in the literal pool at 0xa82a0..0xa8340!
    print("\n--- Looking for bgfont.cgx structure ---")
    bgf = bytes(rom.getFileByName("data/wmp/bgfont.cgx"))
    print(f"bgfont.cgx len={len(bgf)}, first 32 bytes: {bgf[:32].hex(' ')}")

if __name__ == "__main__":
    main()
