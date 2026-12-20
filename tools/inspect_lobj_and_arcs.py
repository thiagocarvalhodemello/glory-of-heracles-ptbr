"""Decode LOBJ files (like tittle_v2.e.LOB) and inspect BUI_DATA.arc / EOS_DATA.arc for text graphics."""
import struct
import os
import ndspy.rom
from PIL import Image

ROM_PATH = "Glory of Heracles (USA).nds"


def decode_pal16(b: bytes):
    return [((v & 31) << 3, ((v >> 5) & 31) << 3, ((v >> 10) & 31) << 3) for v in struct.unpack_from(f"<{len(b)//2}H", b, 0)]


def inspect_lobj(data: bytes, out_png: str):
    magic, off1, off2, off_pal, off_tiles, sz_tiles, u1, u2 = struct.unpack_from("<4sIIIIIII", data, 0)
    print(f"LOBJ {out_png}: off1={off1:#x} off2={off2:#x} off_pal={off_pal:#x} off_tiles={off_tiles:#x} sz_tiles={sz_tiles:#x} u1={u1:#x} u2={u2:#x}")
    pal = decode_pal16(data[off_pal:off_tiles])
    tiles = data[off_tiles : off_tiles + sz_tiles]
    # Dump all 4bpp 8x8 tiles as a 16-tile-wide sheet (or 32-tile-wide)
    ntiles = len(tiles) // 32
    wt = 16
    ht = (ntiles + wt - 1) // wt
    img = Image.new("RGBA", (wt * 8, ht * 8))
    px = img.load()
    for t in range(ntiles):
        tx, ty = (t % wt) * 8, (t // wt) * 8
        for y in range(8):
            for x in range(0, 8, 2):
                b = tiles[t * 32 + y * 4 + x // 2]
                c0, c1 = b & 0xf, (b >> 4) & 0xf
                p0 = pal[c0] if c0 < len(pal) else (255, 0, 255)
                p1 = pal[c1] if c1 < len(pal) else (255, 0, 255)
                px[tx + x, ty + y] = (*p0, 0 if c0 == 0 else 255)
                px[tx + x + 1, ty + y] = (*p1, 0 if c1 == 0 else 255)
    img.save(out_png)
    print(f"  Saved {out_png} ({ntiles} tiles)")


def main():
    os.makedirs("assets/original/inspect", exist_ok=True)
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    inspect_lobj(bytes(rom.getFileByName("data/tittle/tittle_v2.e.LOB")), "assets/original/inspect/tittle_v2.e.LOB.png")


if __name__ == "__main__":
    main()
