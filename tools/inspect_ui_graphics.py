"""Inspect LOBJ OAM layout in tittle_v2.e.LOB and scan BUI_DATA.arc / EOS_DATA.arc for text graphics."""
import struct
import os
import ndspy.rom
from PIL import Image

ROM_PATH = "Glory of Heracles (USA).nds"


def decode_pal16(b: bytes):
    return [((v & 31) << 3, ((v >> 5) & 31) << 3, ((v >> 10) & 31) << 3) for v in struct.unpack_from(f"<{len(b)//2}H", b, 0)]


def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    d = bytes(rom.getFileByName("data/tittle/tittle_v2.e.LOB"))
    magic, off1, off2, off_pal, off_tiles, sz_tiles, u1, u2 = struct.unpack_from("<4sIIIIIII", d, 0)
    print(f"tittle_v2.e.LOB: off1={off1:#x}..{off2:#x} ({(off2-off1)//4} entries?), off2={off2:#x}..{off_pal:#x} ({(off_pal-off2)//4}?)")
    print("off1 first 32 bytes:", d[off1:off1+32].hex(" "))
    print("off2 first 40 bytes:", d[off2:off2+40].hex(" "))

    # Check BUI_DATA.arc and EOS_DATA.arc subfile magics
    for arc_path in ["data/bui/BUI_DATA.arc", "data/flash/EOS_DATA.arc"]:
        ad = bytes(rom.getFileByName(arc_path))
        hdr_sz, u1, cnt = struct.unpack_from("<IHH", ad, 4)
        print(f"\n=== {arc_path} cnt={cnt} ===")
        # Wait: earlier we saw BUI_DATA.arc had AUID at offset 0? No, let's check subfile table
        for i in range(cnt):
            off, sz, flg = struct.unpack_from("<III", ad, 0x20 + i * 12)
            if sz > 0 and off < len(ad):
                head = ad[off:off+4]
                if head in (b"LOBJ", b"AUID") or sz > 4096:
                    print(f"  [{i:3d}] off={off:#07x} sz={sz:6d} flg={flg:#x} head={head!r}")


if __name__ == "__main__":
    main()
