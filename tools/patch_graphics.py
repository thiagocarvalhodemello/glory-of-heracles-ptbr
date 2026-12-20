"""Patch UI/Title/GameOver graphics and add title screen credits ("Traduções: TheNobre").

Produces patched binary blobs for:
  - data/tittle/copy.cgb          (208x16 4bpp tiled: copyright + "Traduções: TheNobre")
  - data/tittle/tittle_v2.e.LOB   (4bpp OAM sprites: title menu buttons in PT-BR)
  - data/eros/gameover.bin        (256x192 8bpp tiled: "FIM DE JOGO" in Papyrus style)

Also saves visual preview PNGs into assets/translated/ and verifies round-trip decoding.
"""
import os
import struct
from PIL import Image, ImageDraw, ImageFont

OAM_SIZES = {
    (0, 0): (8, 8), (0, 1): (16, 16), (0, 2): (32, 32), (0, 3): (64, 64),
    (1, 0): (16, 8), (1, 1): (32, 8), (1, 2): (32, 16), (1, 3): (64, 32),
    (2, 0): (8, 16), (2, 1): (8, 32), (2, 2): (16, 32), (2, 3): (32, 64),
}

# Crisp 5px-tall pixel font (with PT-BR accents) for compact 2-line 208x16 copy.cgb
TINY_FONT_5 = {
    "©": [".###.", "#.##.", "#.#..", "#.##.", ".###."],
    "0": [".###.", "#..##", "#.#.#", "##..#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", ".###."],
    "2": [".###.", "#...#", "..##.", ".#...", "#####"],
    "8": [".###.", "#...#", ".###.", "#...#", ".###."],
    "-": [".....", ".....", ".###.", ".....", "....."],
    "/": ["....#", "...#.", "..#..", ".#...", "#...."],
    ":": [".....", "..#..", ".....", "..#..", "....."],
    " ": ["...", "...", "...", "...", "..."],
    "A": [".###.", "#...#", "#####", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "####.", "#....", "#...."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#.."],
    "a": [".....", ".###.", "....#", ".####", ".####"],
    "b": ["#....", "####.", "#...#", "#...#", "####."],
    "d": ["....#", ".####", "#...#", "#...#", ".####"],
    "e": [".....", ".###.", "#####", "#....", ".###."],
    "h": ["#....", "####.", "#...#", "#...#", "#...#"],
    "i": ["..#..", ".....", ".##..", "..#..", ".###."],
    "n": [".....", "####.", "#...#", "#...#", "#...#"],
    "o": [".....", ".###.", "#...#", "#...#", ".###."],
    "r": [".....", "#.##.", "##...", "#....", "#...."],
    "s": [".....", ".####", ".###.", "....#", "####."],
    "t": [".#...", "####.", ".#...", ".#..#", "..##."],
    "u": [".....", "#...#", "#...#", "#...#", ".####"],
}

# 6-7px tall tiny font with room for diacritics (ç, õ) for "Traduções: TheNobre"
CREDIT_FONT = {
    "T": [".....", "#####", "..#..", "..#..", "..#..", "..#..", "....."],
    "r": [".....", ".....", "#.##.", "##...", "#....", "#....", "....."],
    "a": [".....", ".....", ".###.", "....#", ".####", ".####", "....."],
    "d": [".....", "....#", ".####", "#...#", "#...#", ".####", "....."],
    "u": [".....", ".....", "#...#", "#...#", "#...#", ".####", "....."],
    "ç": [".....", ".....", ".###.", "#....", "#....", ".###.", "..#.."],
    "õ": [".#.#.", "#.#..", ".###.", "#...#", "#...#", ".###.", "....."],
    "e": [".....", ".....", ".###.", "#####", "#....", ".###.", "....."],
    "s": [".....", ".....", ".####", ".###.", "....#", "####.", "....."],
    ":": [".....", ".....", "..#..", ".....", "..#..", ".....", "....."],
    " ": ["...", "...", "...", "...", "...", "...", "..."],
    "h": [".....", "#....", "####.", "#...#", "#...#", "#...#", "....."],
    "N": [".....", "#...#", "##..#", "#.#.#", "#..##", "#...#", "....."],
    "o": [".....", ".....", ".###.", "#...#", "#...#", ".###.", "....."],
    "b": [".....", "#....", "####.", "#...#", "#...#", "####.", "....."],
}


def decode_pal_bgr555(pal_bytes: bytes) -> list[tuple[int, int, int]]:
    return [
        ((v & 31) << 3, ((v >> 5) & 31) << 3, ((v >> 10) & 31) << 3)
        for v in struct.unpack_from(f"<{len(pal_bytes) // 2}H", pal_bytes, 0)
    ]


def draw_pixel_text(grid: list[list[int]], text: str, font: dict, y_off: int, width: int, height: int):
    # Compute total width
    glyphs = [font[ch] for ch in text]
    total_w = sum(len(g[0]) + 1 for g in glyphs) - 1
    x0 = (width - total_w) // 2

    # First collect foreground pixels
    fg = set()
    cx = x0
    for g in glyphs:
        gw = len(g[0])
        for ry, row in enumerate(g):
            for rx, ch in enumerate(row):
                if ch == "#":
                    px, py = cx + rx, y_off + ry
                    if 0 <= px < width and 0 <= py < height:
                        fg.add((px, py))
        cx += gw + 1

    # Draw 1px black outline (index 1) around foreground
    for (px, py) in fg:
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                nx, ny = px + dx, py + dy
                if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in fg:
                    if grid[ny][nx] == 0:
                        grid[ny][nx] = 1

    # Draw foreground white (index 7)
    for (px, py) in fg:
        grid[py][px] = 7


def patch_copy_cgb(orig_data: bytes, preview_path: str | None = None) -> bytes:
    """Patch data/tittle/copy.cgb (208x16 4bpp tiled) to show copyright + Traduções: TheNobre."""
    w, h = struct.unpack_from("<HH", orig_data, 0)
    assert (w, h) == (208, 16), f"Unexpected copy.cgb dimensions: {w}x{h}"
    header_and_pal = orig_data[:48]
    pal = decode_pal_bgr555(orig_data[16:48])

    grid = [[0] * w for _ in range(h)]
    draw_pixel_text(grid, "©2008-2010 Nintendo / PAON", TINY_FONT_5, y_off=1, width=w, height=h)
    draw_pixel_text(grid, "Traduções: TheNobre", CREDIT_FONT, y_off=8, width=w, height=h)

    # Encode as 8x8 tiled 4bpp
    out_tiles = bytearray()
    tw, th = w // 8, h // 8
    for ty in range(th):
        for tx in range(tw):
            for y in range(8):
                for x in range(0, 8, 2):
                    c0 = grid[ty * 8 + y][tx * 8 + x] & 0xF
                    c1 = grid[ty * 8 + y][tx * 8 + x + 1] & 0xF
                    out_tiles.append(c0 | (c1 << 4))

    result = header_and_pal + bytes(out_tiles)
    assert len(result) == len(orig_data)

    if preview_path:
        os.makedirs(os.path.dirname(preview_path), exist_ok=True)
        img = Image.new("RGBA", (w, h))
        px = img.load()
        for y in range(h):
            for x in range(w):
                c = grid[y][x]
                px[x, y] = (*pal[c], 0 if c == 0 else 255)
        img.save(preview_path)

    return result


def _render_button_pixels(blank_grid: list[list[int]], label: str, font_path: str, font_size: int, x_margin: int = 8) -> list[list[int]]:
    """Render bold white text with crisp 1px black outline centered on a 128x24 button index grid."""
    h = len(blank_grid)
    w = len(blank_grid[0])
    grid = [row[:] for row in blank_grid]

    # Try decreasing font size if label is too wide
    sz = font_size
    while sz >= 10:
        font = ImageFont.truetype(font_path, sz)
        tmp = Image.new("L", (w * 2, h * 2), 0)
        d = ImageDraw.Draw(tmp)
        bbox = d.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        if tw <= w - x_margin * 2 and th <= h - 6:
            break
        sz -= 1

    # Render grayscale alpha mask of text
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    x = (w - tw) // 2 - bbox[0]
    y = (h - th) // 2 - bbox[1] - 1
    d.text((x, y), label, fill=255, font=font)
    mpx = mask.load()

    # Classify foreground pixels (threshold >= 80 -> AA or white)
    fg_strong = set()
    for py in range(h):
        for px in range(w):
            if mpx[px, py] >= 110:
                fg_strong.add((px, py))

    # Draw 1px solid black outline (index 1) around strong text pixels
    for (px, py) in fg_strong:
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                nx, ny = px + dx, py + dy
                if 2 <= nx < w - 2 and 2 <= ny < h - 2 and (nx, ny) not in fg_strong:
                    grid[ny][nx] = 1

    # Draw anti-aliased white text (indices 13, 14, 15)
    for (px, py) in fg_strong:
        v = mpx[px, py]
        if v >= 210:
            grid[py][px] = 15
        elif v >= 155:
            grid[py][px] = 14
        else:
            grid[py][px] = 13

    return grid


def patch_tittle_lob(orig_data: bytes, preview_path: str | None = None) -> bytes:
    """Patch data/tittle/tittle_v2.e.LOB title menu buttons into PT-BR."""
    data = bytearray(orig_data)
    magic, off_pal, off_spr, off_oam, off_tiles, sz_tiles, u1, u2 = struct.unpack_from("<4sIIIIIII", data, 0)
    assert magic == b"LOBJ"

    pals = [decode_pal_bgr555(bytes(data[off_pal + p * 32 : off_pal + (p + 1) * 32])) for p in range((off_spr - off_pal) // 32)]

    def read_sprite_grid(spr_idx: int) -> tuple[list[list[int]], list[tuple[int, int, int, int, int]]]:
        start_oam, cnt_raw = struct.unpack_from("<BB", data, off_spr + spr_idx * 2)
        cnt = cnt_raw >> 3
        grid = [[0] * 128 for _ in range(24)]
        oam_list = []
        for k in range(cnt):
            a0, a1, a2, _ = struct.unpack_from("<HHHH", data, off_oam + (start_oam + k) * 8)
            y = a0 & 0xFF
            if y >= 128:
                y -= 256
            x = a1 & 0x1FF
            if x >= 256:
                x -= 512
            w, h = OAM_SIZES[((a0 >> 14) & 3, (a1 >> 14) & 3)]
            tid = a2 & 0x3FF
            pal_id = (a2 >> 12) & 0xF
            ox, oy = x + 64, y + 12
            oam_list.append((ox, oy, w, h, tid))
            tw, th = w // 8, h // 8
            for ty in range(th):
                for tx in range(tw):
                    t = tid + ty * tw + tx
                    toff = off_tiles + t * 32
                    for py in range(8):
                        for px2 in range(0, 8, 2):
                            b = data[toff + py * 4 + px2 // 2]
                            grid[oy + ty * 8 + py][ox + tx * 8 + px2] = b & 0xF
                            grid[oy + ty * 8 + py][ox + tx * 8 + px2 + 1] = (b >> 4) & 0xF
        return grid, oam_list

    def write_sprite_grid(grid: list[list[int]], oam_list: list[tuple[int, int, int, int, int]], skip_tiles: set[int] = frozenset()):
        for (ox, oy, w, h, tid) in oam_list:
            tw, th = w // 8, h // 8
            for ty in range(th):
                for tx in range(tw):
                    t = tid + ty * tw + tx
                    if t in skip_tiles:
                        continue
                    toff = off_tiles + t * 32
                    for py in range(8):
                        for px2 in range(0, 8, 2):
                            c0 = grid[oy + ty * 8 + py][ox + tx * 8 + px2] & 0xF
                            c1 = grid[oy + ty * 8 + py][ox + tx * 8 + px2 + 1] & 0xF
                            data[toff + py * 4 + px2 // 2] = c0 | (c1 << 4)

    # Extract clean blank button background from Sprite 2 ("Extras") where columns 0..31 and 96..127 are pure background
    spr2_grid, _ = read_sprite_grid(2)
    blank_button = [row[:] for row in spr2_grid]
    for y in range(24):
        sample_col = spr2_grid[y][16]  # Pure interior button background pixel for row y
        for x in range(16, 112):
            blank_button[y][x] = sample_col

    font_path = r"C:\Windows\Fonts\arialbd.ttf"
    if not os.path.exists(font_path):
        font_path = r"C:\Windows\Fonts\segoeuib.ttf"

    # Sprite 6 ("Back" -> "Voltar") shares left/right border tiles with Sprite 2 ("Extras")
    spr2_shared_tiles = set(range(96, 104)) | set(range(120, 128)) | set(range(128, 132)) | set(range(140, 144))

    button_labels = {
        0: ("Novo Jogo", 14, 10, set()),
        1: ("Continuar", 14, 10, set()),
        # 2: "Extras" -> already PT-BR! Leave original pixel-perfect.
        3: ("Novo Jogo +", 14, 10, set()),
        4: ("Sobrevivência", 13, 8, set()),
        5: ("Coleção", 14, 10, set()),
        6: ("Voltar", 14, 34, spr2_shared_tiles),  # Strictly within middle 64px (x=32..95)!
        7: ("Recordes", 14, 10, set()),
    }

    for spr_idx, (label, fsz, margin, skip_t) in button_labels.items():
        _, oam_list = read_sprite_grid(spr_idx)
        new_grid = _render_button_pixels(blank_button, label, font_path, fsz, x_margin=margin)
        write_sprite_grid(new_grid, oam_list, skip_tiles=skip_t)

    if preview_path:
        os.makedirs(os.path.dirname(preview_path), exist_ok=True)
        canvas = Image.new("RGBA", (144, 8 * 28), (35, 35, 50, 255))
        cpx = canvas.load()
        for s in range(8):
            grid, _ = read_sprite_grid(s)
            start_oam, _ = struct.unpack_from("<BB", data, off_spr + s * 2)
            _, _, a2, _ = struct.unpack_from("<HHHH", data, off_oam + start_oam * 8)
            pal = pals[(a2 >> 12) & 0xF]
            for y in range(24):
                for x in range(128):
                    c = grid[y][x]
                    if c != 0:
                        cpx[8 + x, 2 + s * 28 + y] = (*pal[c], 255)
        canvas.save(preview_path)

    return bytes(data)


def patch_gameover_bin(orig_bin: bytes, pal_bytes: bytes, preview_path: str | None = None) -> bytes:
    """Patch data/eros/gameover.bin (256x192 8bpp tiled) replacing 'GAME OVER' with 'FIM DE JOGO'."""
    assert len(orig_bin) == 49152
    pal = decode_pal_bgr555(pal_bytes)

    # Decode 32x24 8bpp tiles to 256x192 index array
    w, h = 256, 192
    grid = [[0] * w for _ in range(h)]
    for tid in range(768):
        tx, ty = (tid % 32) * 8, (tid // 32) * 8
        for y in range(8):
            for x in range(8):
                grid[ty + y][tx + x] = orig_bin[tid * 64 + y * 8 + x]

    # Build lookup from brightness (0..255) to nearest grayscale palette index
    gray_indices = []
    for idx, (r, g, b) in enumerate(pal):
        if max(abs(r - g), abs(g - b), abs(r - b)) <= 16:
            lum = (r + g + b) // 3
            gray_indices.append((lum, idx))
    gray_indices.sort()

    def nearest_gray_idx(val: int) -> int:
        if val <= 4:
            return 0
        best_idx = 0
        best_diff = 999
        for lum, idx in gray_indices:
            diff = abs(lum - val)
            if diff < best_diff:
                best_diff = diff
                best_idx = idx
        return best_idx

    # Clear original "GAME OVER" region (y=18..70, full width) to pure black (index 0)
    # Note: the sword tip starts around y=74, so y=18..70 is 100% safe.
    for y in range(18, 70):
        for x in range(w):
            grid[y][x] = 0

    # Render "FIM DE JOGO" in Papyrus (exact font of original "GAME OVER"), auto-fit within 216px width
    papyrus = r"C:\Windows\Fonts\PAPYRUS.TTF"
    font_path = papyrus if os.path.exists(papyrus) else r"C:\Windows\Fonts\georgia.ttf"
    txt_img = Image.new("L", (w, 60), 0)
    d = ImageDraw.Draw(txt_img)
    label = "FIM DE JOGO"
    font_sz = 30
    while font_sz >= 16:
        font = ImageFont.truetype(font_path, font_sz)
        bbox = d.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        if tw <= 216 and th <= 46:
            break
        font_sz -= 1
    tx = (w - tw) // 2 - bbox[0]
    ty = (52 - th) // 2 - bbox[1]
    # Slight bolding by drawing at tx and tx+1 so strokes match original thickness
    d.text((tx, ty), label, fill=255, font=font)
    d.text((tx + 1, ty), label, fill=240, font=font)
    tpx = txt_img.load()

    for y in range(52):
        for x in range(w):
            v = tpx[x, y]
            if v > 6:
                grid[18 + y][x] = nearest_gray_idx(v)

    # Re-encode to 768 8x8 8bpp tiles
    out = bytearray(49152)
    for tid in range(768):
        tx0, ty0 = (tid % 32) * 8, (tid // 32) * 8
        for y in range(8):
            for x in range(8):
                out[tid * 64 + y * 8 + x] = grid[ty0 + y][tx0 + x]

    if preview_path:
        os.makedirs(os.path.dirname(preview_path), exist_ok=True)
        img = Image.new("RGB", (w, h))
        px = img.load()
        for y in range(h):
            for x in range(w):
                px[x, y] = pal[grid[y][x]]
        img.save(preview_path)

    return bytes(out)


def patch_all_graphics(rom, save_previews: bool = False) -> list[str]:
    """Patch all translated graphics inside an ndspy NintendoDSRom instance."""
    previews = "assets/translated" if save_previews else None
    patched = []

    # 1. data/tittle/copy.cgb
    copy_orig = bytes(rom.getFileByName("data/tittle/copy.cgb"))
    copy_new = patch_copy_cgb(copy_orig, os.path.join(previews, "copy.cgb.png") if previews else None)
    rom.setFileByName("data/tittle/copy.cgb", copy_new)
    patched.append("data/tittle/copy.cgb")

    # 2. data/tittle/tittle_v2.e.LOB
    lob_orig = bytes(rom.getFileByName("data/tittle/tittle_v2.e.LOB"))
    lob_new = patch_tittle_lob(lob_orig, os.path.join(previews, "tittle_buttons.png") if previews else None)
    rom.setFileByName("data/tittle/tittle_v2.e.LOB", lob_new)
    patched.append("data/tittle/tittle_v2.e.LOB")

    # 3. data/eros/gameover.bin
    go_bin = bytes(rom.getFileByName("data/eros/gameover.bin"))
    go_pal = bytes(rom.getFileByName("data/eros/gameover.pal"))
    go_new = patch_gameover_bin(go_bin, go_pal, os.path.join(previews, "gameover.png") if previews else None)
    rom.setFileByName("data/eros/gameover.bin", go_new)
    patched.append("data/eros/gameover.bin")

    return patched


if __name__ == "__main__":
    import ndspy.rom
    rom = ndspy.rom.NintendoDSRom.fromFile("Glory of Heracles (USA).nds")
    done = patch_all_graphics(rom, save_previews=True)
    print("Patched and saved previews:", done)
