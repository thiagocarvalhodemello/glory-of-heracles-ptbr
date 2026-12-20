"""Inspect graphic files in data/tittle, data/eros, data/effect, data/townmap."""
import struct
import os
import ndspy.rom
from PIL import Image

ROM_PATH = "Glory of Heracles (USA).nds"

def decode_bgr555_pal(pal_bytes):
    colors = []
    for i in range(0, len(pal_bytes), 2):
        v = struct.unpack_from("<H", pal_bytes, i)[0]
        r = (v & 0x1f) << 3
        g = ((v >> 5) & 0x1f) << 3
        b = ((v >> 10) & 0x1f) << 3
        colors.append((r, g, b))
    return colors

def decode_4bpp_tiles(tile_bytes, pal, width_tiles, height_tiles):
    img = Image.new("RGBA", (width_tiles * 8, height_tiles * 8))
    px = img.load()
    for t in range(min(width_tiles * height_tiles, len(tile_bytes) // 32)):
        tx = (t % width_tiles) * 8
        ty = (t // width_tiles) * 8
        for y in range(8):
            for x in range(0, 8, 2):
                b = tile_bytes[t * 32 + y * 4 + (x // 2)]
                c0 = b & 0x0f
                c1 = (b >> 4) & 0x0f
                px[tx + x, ty + y] = (*pal[c0], 0 if c0 == 0 else 255)
                px[tx + x + 1, ty + y] = (*pal[c1], 0 if c1 == 0 else 255)
    return img

def decode_8bpp_screen(tile_bytes, scr_bytes, pal, w_tiles=32, h_tiles=24):
    img = Image.new("RGB", (w_tiles * 8, h_tiles * 8))
    px = img.load()
    for idx in range(min(w_tiles * h_tiles, len(scr_bytes) // 2)):
        entry = struct.unpack_from("<H", scr_bytes, idx * 2)[0]
        tile_id = entry & 0x3ff
        hflip = (entry >> 10) & 1
        vflip = (entry >> 11) & 1
        tx = (idx % w_tiles) * 8
        ty = (idx // w_tiles) * 8
        if tile_id * 64 + 64 > len(tile_bytes):
            continue
        for y in range(8):
            sy = 7 - y if vflip else y
            for x in range(8):
                sx = 7 - x if hflip else x
                c = tile_bytes[tile_id * 64 + sy * 8 + sx]
                px[tx + x, ty + y] = pal[c] if c < len(pal) else (255, 0, 255)
    return img

def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    os.makedirs("assets/original/inspect", exist_ok=True)

    # 1. gameover
    go_bin = bytes(rom.getFileByName("data/eros/gameover.bin"))
    go_pal = decode_bgr555_pal(bytes(rom.getFileByName("data/eros/gameover.pal")))
    go_scr = bytes(rom.getFileByName("data/eros/gameover.scr"))
    img = decode_8bpp_screen(go_bin, go_scr, go_pal, 32, 24)
    img.save("assets/original/inspect/gameover.png")
    print("Saved gameover.png")

    # 2. Inspect headers of data/tittle/*
    for name in ["MOBICLIP.bin", "NINTENDO.bin", "PAON.bin", "copy.cgb", "tittle_v2.e.LOB", "ttl01_K5_02_hane02.cgb", "ttl_nuki_01_16c.cgb", "ttl_nuki_02_16c.cgb"]:
        d = bytes(rom.getFileByName("data/tittle/" + name))
        print(f"tittle/{name}: len={len(d)}, head={d[:32].hex(' ')}")

    # 3. Inspect headers of townmini_*.LOB
    for name in ["townmini_1.LOB", "townmini_2.LOB", "townmini_3.LOB", "townmini_4.LOB", "townmini_def.LOB"]:
        d = bytes(rom.getFileByName("data/townmap/" + name))
        print(f"townmap/{name}: len={len(d)}, head={d[:32].hex(' ')}")

if __name__ == "__main__":
    main()
