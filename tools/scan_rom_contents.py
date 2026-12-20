"""Scan all text, archive, and graphic candidates in Glory of Heracles (USA).nds."""
import struct
import ndspy.rom

ROM_PATH = "Glory of Heracles (USA).nds"

def dump_arc(rom, path):
    d = bytes(rom.getFileByName(path))
    print(f"=== ARC {path} ({len(d)} bytes) ===")
    hdr_sz, u1, cnt = struct.unpack_from("<IHH", d, 4)
    print(f"  hdr_sz={hdr_sz:#x}, u1={u1}, cnt={cnt}")
    if hdr_sz < len(d) and cnt < 500:
        for i in range(min(cnt, 30)):
            off, sz, flag = struct.unpack_from("<III", d, 0x20 + i * 12)
            head = d[off:off+24]
            txt = "".join(chr(b) if 32 <= b < 127 else "." for b in head)
            print(f"    [{i:2d}] off={off:#08x} sz={sz:6d} flag={flag:#x} | {head[:12].hex(' ')} | {txt}")

def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    for p in ["data/bui/UI_Mess.arc", "data/bui/BUI_DATA.arc", "data/flash/EOS_DATA.arc", "data/effect/recipe.arc", "data/serene/fcmd.arc"]:
        dump_arc(rom, p)

    # Check DataDictionary.eng, staffroll.eng, monsdata_e.bin, scbk0000.bin
    for p in ["data/flash/DataDictionary.eng", "data/flash/staffroll.eng", "data/serene/monsdata_e.bin", "data/scripts/scbk0000.bin"]:
        d = bytes(rom.getFileByName(p))
        print(f"\n=== {p} ({len(d)} bytes) ===")
        print("  head:", d[:32].hex(" "))

    # Check ARM9 references to .eng / .dic / .txt / .arc
    arm9 = bytes(rom.arm9)
    for kw in [b"SCEDIC", b"scedic", b"tofu", b"btltxt", b"DataDictionary", b"staffroll", b"itemdata", b"monsdata", b"UI_Mess", b"BUI_DATA", b"EOS_DATA", b"recipe"]:
        pos = arm9.find(kw)
        if pos != -1:
            end = arm9.find(b"\x00", pos)
            start = pos
            while start > 0 and 32 <= arm9[start-1] < 127:
                start -= 1
            print(f"ARM9 ref {kw!r}: {arm9[start:end]!r}")
        else:
            print(f"ARM9 ref {kw!r}: NOT FOUND")

if __name__ == "__main__":
    main()
