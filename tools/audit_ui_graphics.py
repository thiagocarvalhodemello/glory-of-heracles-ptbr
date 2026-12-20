"""Audit ALL 4bpp/8bpp UI graphics across EOS_DATA.arc, BUI_DATA.arc, and townmini_*.LOB.

Renders labeled contact sheets into assets/original/ui_audit/ so every single subfile
containing English UI text/buttons/headers can be identified with 100% certainty.
"""
import os
import struct
import sys
import ndspy.rom
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arc_tools import parse_arc

ROM_PATH = "Glory of Heracles (USA).nds"
OUT_DIR = "assets/original/ui_audit"

# High-contrast grayscale 16-color palette for clear visual inspection of ANY 4bpp tile bank
GRAY16 = [(i * 17, i * 17, i * 17) for i in range(16)]


def decode_4bpp_sheet(tile_bytes: bytes, wt: int = 16) -> Image.Image:
    ntiles = len(tile_bytes) // 32
    ht = max(1, (ntiles + wt - 1) // wt)
    img = Image.new("RGB", (wt * 8, ht * 8), (20, 20, 40))
    px = img.load()
    for t in range(ntiles):
        tx, ty = (t % wt) * 8, (t // wt) * 8
        base = t * 32
        for y in range(8):
            for x in range(0, 8, 2):
                b = tile_bytes[base + y * 4 + x // 2]
                c0, c1 = b & 0xF, (b >> 4) & 0xF
                if c0:
                    px[tx + x, ty + y] = GRAY16[c0]
                if c1:
                    px[tx + x + 1, ty + y] = GRAY16[c1]
    return img


def render_archive_contact_sheets(arc_name: str, data: bytes, tbl_off: int, names: dict[int, str]):
    _, entries = parse_arc(data, tbl_off)
    os.makedirs(OUT_DIR, exist_ok=True)
    # Collect candidate 4bpp tile banks (size >= 256, multiple of 32, exclude known text/palette/huge 49152 BG files)
    candidates = []
    for i, (off, sz, sub) in enumerate(entries):
        if sz < 256 or sz % 32 != 0:
            continue
        # Skip palettes (<= 512 bytes with BGR555 patterns), text subfiles, and 49152-byte full 8bpp BGs
        if sz in (256, 512, 49152):
            continue
        if arc_name == "EOS" and i in (2, 3):
            continue
        if arc_name == "BUI" and i in (38, 39, 40, 98, 148):
            continue
        # Skip *_RL.bin compressed BGs and *.a/.sdp/.icb
        nm = names.get(i, f"sub_{i:03d}")
        if nm.endswith(("_RL.bin", ".a", ".sdp", ".icb", ".pal")):
            continue
        candidates.append((i, nm, sub))

    print(f"{arc_name}: {len(candidates)} candidate tile subfiles")
    # Pack into pages of ~16 subfiles per contact sheet (4 columns wide, each cell 160px wide)
    page = 0
    idx = 0
    while idx < len(candidates):
        batch = candidates[idx : idx + 12]
        idx += 12
        # Build vertical strips in 3 columns
        cols = 3
        cell_w = 136
        # Compute height of each sheet
        sheets = []
        for i, nm, sub in batch:
            nt = len(sub) // 32
            wt = 16
            im = decode_4bpp_sheet(sub[: min(len(sub), 32 * 256)], wt=wt)  # cap preview height at 256 tiles (128px)
            sheets.append((i, nm, nt, im))

        rows = (len(sheets) + cols - 1) // cols
        row_heights = []
        for r in range(rows):
            row_items = sheets[r * cols : (r + 1) * cols]
            row_heights.append(max(im.height for _, _, _, im in row_items) + 18)

        total_h = sum(row_heights) + 8
        canvas = Image.new("RGB", (cols * cell_w + 8, total_h), (10, 10, 20))
        draw = ImageDraw.Draw(canvas)
        y_cur = 4
        for r in range(rows):
            for c in range(cols):
                k = r * cols + c
                if k >= len(sheets):
                    continue
                si, nm, nt, im = sheets[k]
                x0 = 4 + c * cell_w
                draw.text((x0 + 2, y_cur), f"[{si}] {nm[:18]} ({nt}t)", fill=(255, 230, 80))
                canvas.paste(im, (x0 + 2, y_cur + 14))
            y_cur += row_heights[r]

        out_p = os.path.join(OUT_DIR, f"{arc_name}_page{page}.png")
        canvas.save(out_p)
        print(f"  Saved {out_p} ({len(sheets)} items)")
        page += 1


def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)

    # Parse BUI filename table from sub[148]
    bui = bytes(rom.getFileByName("data/bui/BUI_DATA.arc"))
    _, bui_entries = parse_arc(bui, 0x28)
    tail_txt = bui_entries[148][2].decode("ascii", errors="replace").replace("\x00", "\n")
    lines = [l for l in tail_txt.splitlines() if l.strip()]
    # Lines starting at index 4 correspond to subfiles 0..145 (check alignment)
    bui_names = {}
    for idx, line in enumerate(lines[4:]):
        fn = line.split(",")[0].strip()
        if fn:
            bui_names[idx] = fn

    eos = bytes(rom.getFileByName("data/flash/EOS_DATA.arc"))
    render_archive_contact_sheets("EOS", eos, 0x20, {})
    render_archive_contact_sheets("BUI", bui, 0x28, bui_names)

    # Also render townmini_1..4.LOB
    for nm in ["townmini_1.LOB", "townmini_2.LOB", "townmini_3.LOB", "townmini_4.LOB"]:
        lob = bytes(rom.getFileByName("data/townmap/" + nm))
        magic, off_pal, off_spr, off_oam, off_tiles, sz_tiles, u1, u2 = struct.unpack_from("<4sIIIIIII", lob, 0)
        if magic == b"LOBJ":
            im = decode_4bpp_sheet(lob[off_tiles : off_tiles + sz_tiles], wt=16)
            im.save(os.path.join(OUT_DIR, nm + ".png"))
            print(f"  Saved {nm}.png ({sz_tiles//32} tiles)")


if __name__ == "__main__":
    main()
