"""Patch all English UI graphic sheets across ARM9, EOS_DATA.arc, and BUI_DATA.arc into PT-BR.

Preserves exact binary sizes, tile dimensions, 4bpp nibble palette indices, and original
button borders/gradients. Generates before/after preview PNGs in assets/translated/ui/.
"""
import os
import struct
import sys
from PIL import Image, ImageDraw, ImageFont

FONT_NARROW_BOLD = r"C:\Windows\Fonts\ARIALNB.TTF"
FONT_BOLD = r"C:\Windows\Fonts\arialbd.ttf"
GRAY16 = [(i * 17, i * 17, i * 17) for i in range(16)]


def get_font_path(condensed: bool = True) -> str:
    if condensed and os.path.exists(FONT_NARROW_BOLD):
        return FONT_NARROW_BOLD
    return FONT_BOLD


def read_tile_grid(buf: bytes | bytearray, tile_rows: list[list[int]], base_byte: int = 0) -> list[list[int]]:
    """Decode a 2D rectangle of 4bpp 8x8 tiles specified by tile_rows[ry][rx] -> tile index."""
    ht = len(tile_rows)
    wt = len(tile_rows[0])
    grid = [[0] * (wt * 8) for _ in range(ht * 8)]
    for ty, row in enumerate(tile_rows):
        for tx, tid in enumerate(row):
            off = base_byte + tid * 32
            for py in range(8):
                for px2 in range(0, 8, 2):
                    b = buf[off + py * 4 + px2 // 2]
                    grid[ty * 8 + py][tx * 8 + px2] = b & 0xF
                    grid[ty * 8 + py][tx * 8 + px2 + 1] = (b >> 4) & 0xF
    return grid


def write_tile_grid(buf: bytearray, tile_rows: list[list[int]], grid: list[list[int]], base_byte: int = 0):
    """Encode a 2D pixel index grid back into the specified 4bpp 8x8 tiles in buf."""
    for ty, row in enumerate(tile_rows):
        for tx, tid in enumerate(row):
            off = base_byte + tid * 32
            for py in range(8):
                for px2 in range(0, 8, 2):
                    c0 = grid[ty * 8 + py][tx * 8 + px2] & 0xF
                    c1 = grid[ty * 8 + py][tx * 8 + px2 + 1] & 0xF
                    buf[off + py * 4 + px2 // 2] = c0 | (c1 << 4)


def grid_to_image(grid: list[list[int]]) -> Image.Image:
    h, w = len(grid), len(grid[0])
    img = Image.new("RGB", (w, h), (15, 15, 35))
    px = img.load()
    for y in range(h):
        for x in range(w):
            c = grid[y][x]
            if c:
                px[x, y] = GRAY16[c]
    return img


def wipe_from_col(grid: list[list[int]], sample_x: int, x0: int, x1: int, y0: int, y1: int):
    """Fill rectangular interior [x0..x1) x [y0..y1) with the clean background column at sample_x."""
    for y in range(y0, y1):
        val = grid[y][sample_x]
        for x in range(x0, x1):
            grid[y][x] = val


def wipe_matching(grid: list[list[int]], bg_grid: list[list[int]], x0: int, x1: int, y0: int, y1: int):
    """Copy rectangular interior [x0..x1) x [y0..y1) from bg_grid."""
    for y in range(y0, y1):
        for x in range(x0, x1):
            grid[y][x] = bg_grid[y][x]


def draw_text_on_grid(
    grid: list[list[int]],
    label: str,
    fill_idx: int,
    outline_idx: int | None,
    x0: int,
    x1: int,
    y0: int,
    y1: int,
    max_font_sz: int = 13,
    condensed: bool = True,
    y_nudge: int = 0,
    align: str = "center",
):
    """Render crisp pixel text (auto-fitted to [x0..x1) x [y0..y1)) with optional 1px outline."""
    h, w = len(grid), len(grid[0])
    box_w = x1 - x0
    box_h = y1 - y0
    pad_o = 1 if outline_idx is not None else 0
    avail_w = max(4, box_w - pad_o * 2)
    avail_h = max(4, box_h - pad_o * 2)

    fpath = get_font_path(condensed)
    tmp = Image.new("L", (w * 3, h * 3), 0)
    td = ImageDraw.Draw(tmp)

    sz = max_font_sz
    font = ImageFont.truetype(fpath, sz)
    bbox = td.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    while sz > 8 and (tw > avail_w or th > avail_h):
        sz -= 1
        font = ImageFont.truetype(fpath, sz)
        bbox = td.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]

    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    if align == "left":
        tx = x0 + pad_o - bbox[0]
    else:
        tx = x0 + (box_w - tw) // 2 - bbox[0]
    ty = y0 + (box_h - th) // 2 - bbox[1] + y_nudge
    md.text((tx, ty), label, fill=255, font=font)
    mpx = mask.load()

    # Use clean binary threshold so 4bpp pixel art stays sharp without thinning stems
    fg = set()
    for py in range(y0, y1):
        for px in range(x0, x1):
            if mpx[px, py] >= 105:
                fg.add((px, py))

    if outline_idx is not None:
        for (px, py) in fg:
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx, ny = px + dx, py + dy
                    if x0 <= nx < x1 and y0 <= ny < y1 and (nx, ny) not in fg:
                        grid[ny][nx] = outline_idx

    for (px, py) in fg:
        grid[py][px] = fill_idx


def save_before_after(preview_path: str, pairs: list[tuple[str, list[list[int]], list[list[int]]]]):
    """Save a crisp side-by-side BEFORE | AFTER visual comparison sheet."""
    os.makedirs(os.path.dirname(preview_path), exist_ok=True)
    max_w = max(len(b[0]) for _, b, _ in pairs)
    row_h = max(len(b) for _, b, _ in pairs) + 6
    total_w = max_w * 2 + 120
    total_h = len(pairs) * row_h + 8
    canvas = Image.new("RGB", (total_w, total_h), (10, 10, 22))
    dr = ImageDraw.Draw(canvas)
    for i, (lbl, g_bef, g_aft) in enumerate(pairs):
        y = 4 + i * row_h
        canvas.paste(grid_to_image(g_bef), (4, y))
        canvas.paste(grid_to_image(g_aft), (max_w + 12, y))
        dr.text((max_w * 2 + 20, y + 2), lbl, fill=(255, 225, 90))
    canvas.save(preview_path)


# ---------------------------------------------------------------------------
# 1. ARM9 Embedded Field Pause Menu + Battle Log Back Button
# ---------------------------------------------------------------------------
def patch_arm9_ui_graphics(arm9: bytearray, preview_dir: str | None = None):
    base = 0x13203C
    # Button #11 (tiles 176..191) is an exact blank standard 64x16 button template!
    blank_std = read_tile_grid(arm9, [list(range(176, 184)), list(range(184, 192))], base)
    # Button #1 ("Back", tiles 16..31) has angled left arrow; sample blank interior at x=12
    back_orig = read_tile_grid(arm9, [list(range(16, 24)), list(range(24, 32))], base)
    blank_back = [row[:] for row in back_orig]
    wipe_from_col(blank_back, sample_x=11, x0=12, x1=54, y0=1, y1=15)

    specs = [
        # (btn_idx, label, template_grid, x0, x1)
        (1, "Voltar", blank_back, 11, 56),
        (2, "Acampar", blank_std, 2, 62),
        (3, "Formação", blank_std, 2, 62),
        (4, "Preparar", blank_std, 2, 62),
        (5, "Sistema", blank_std, 2, 62),
        (6, "Sair", blank_std, 2, 62),
        (7, "Glossário", blank_std, 2, 62),
        (8, "Salvar/Ler", blank_std, 2, 62),
        (9, "Opções", blank_std, 2, 62),
        (10, "Suspender", blank_std, 2, 62),
    ]
    pairs = []
    for idx, label, tmpl, x0, x1 in specs:
        t0 = idx * 16
        trows = [list(range(t0, t0 + 8)), list(range(t0 + 8, t0 + 16))]
        bef = read_tile_grid(arm9, trows, base)
        aft = [row[:] for row in tmpl]
        draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x3, x0=x0, x1=x1, y0=1, y1=15, max_font_sz=13)
        write_tile_grid(arm9, trows, aft, base)
        pairs.append((label, bef, aft))

    # Also patch ARM9 @ 0x123da8 ("Back", "BATTLE LOG", "BATTLE ADVICE", "View Log", "Advice")
    back2_base = 0x123DA8
    back2_rows = [[0, 1, 2, 3, 8, 9, 10, 11], [4, 5, 6, 7, 12, 13, 14, 15]]
    b2_bef = read_tile_grid(arm9, back2_rows, back2_base)
    b2_aft = [row[:] for row in b2_bef]
    wipe_from_col(b2_aft, sample_x=11, x0=12, x1=54, y0=1, y1=15)
    draw_text_on_grid(b2_aft, "Voltar", fill_idx=0xF, outline_idx=0x3, x0=11, x1=56, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(arm9, back2_rows, b2_aft, back2_base)
    pairs.append(("Voltar (reg1)", b2_bef, b2_aft))

    # BATTLE LOG (tiles 32..39 = 64x8) & BATTLE ADVICE (tiles 40..47 = 64x8) with crisp 4x5 pixel font & original gold gradient!
    GOLD_FONT_4X5 = {
        "A": [".##.", "#..#", "####", "#..#", "#..#"],
        "B": ["###.", "#..#", "###.", "#..#", "###."],
        "C": [".###", "#...", "#...", "#...", ".###"],
        "D": ["###.", "#..#", "#..#", "#..#", "###."],
        "H": ["#..#", "#..#", "####", "#..#", "#..#"],
        "I": ["###", ".#.", ".#.", ".#.", "###"],
        "L": ["#...", "#...", "#...", "#...", "####"],
        "O": [".##.", "#..#", "#..#", "#..#", ".##."],
        "R": ["###.", "#..#", "###.", "#.#.", "#..#"],
        "S": [".###", "#...", ".##.", "...#", "###."],
        "T": ["###", ".#.", ".#.", ".#.", ".#."],
        " ": ["..", "..", "..", "..", ".."],
    }

    def draw_gold_header(tile_list: list[int], label: str):
        bef = read_tile_grid(arm9, [tile_list], back2_base)
        w = len(tile_list) * 8
        aft = [[0] * w for _ in range(8)]
        glyphs = [GOLD_FONT_4X5[ch] for ch in label]
        total_w = sum(len(g[0]) + 1 for g in glyphs) - 1
        cx = (w - total_w) // 2
        fg = set()
        for g in glyphs:
            gw = len(g[0])
            for ry, row in enumerate(g):
                for rx, ch in enumerate(row):
                    if ch == "#":
                        px, py = cx + rx, 2 + ry
                        if 0 <= px < w and 0 <= py < 8:
                            fg.add((px, py))
            cx += gw + 1
        for (px, py) in fg:
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    nx, ny = px + dx, py + dy
                    if 0 <= nx < w and 0 <= ny < 8 and (nx, ny) not in fg:
                        aft[ny][nx] = 0x4
        grad = {2: 0x2, 3: 0x3, 4: 0xF, 5: 0x3, 6: 0x2}
        for (px, py) in fg:
            aft[py][px] = grad.get(py, 0x3)
        write_tile_grid(arm9, [tile_list], aft, back2_base)
        return bef, aft

    bl_bef, bl_aft = draw_gold_header(list(range(32, 40)), "HISTORICO")
    pairs.append(("HISTORICO", bl_bef, bl_aft))
    ba_bef, ba_aft = draw_gold_header(list(range(40, 48)), "DICA BATALHA")
    pairs.append(("DICA BATALHA", ba_bef, ba_aft))

    # View Log (blue button: top=[59..63, 88..92], bot=[67..71, 96..100], 80x16px, keep side borders x=0..7 and x=72..79)
    vl_rows = [list(range(59, 64)) + list(range(88, 93)), list(range(67, 72)) + list(range(96, 101))]
    vl_bef = read_tile_grid(arm9, vl_rows, back2_base)
    vl_aft = [row[:] for row in vl_bef]
    # Sample clean interior column at x=9 (top/bot blue fill=0x8)
    wipe_from_col(vl_aft, sample_x=10, x0=10, x1=70, y0=0, y1=16)
    draw_text_on_grid(vl_aft, "Histórico", fill_idx=0xF, outline_idx=0xC, x0=9, x1=71, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(arm9, vl_rows, vl_aft, back2_base)
    pairs.append(("Histórico (btn)", vl_bef, vl_aft))

    # Advice (red button: top=[152..159], bot=[160..167], 64x16px, keep side borders x=0..6 and x=57..63)
    ad_rows = [list(range(152, 160)), list(range(160, 168))]
    ad_bef = read_tile_grid(arm9, ad_rows, back2_base)
    ad_aft = [row[:] for row in ad_bef]
    wipe_from_col(ad_aft, sample_x=8, x0=8, x1=56, y0=0, y1=16)
    draw_text_on_grid(ad_aft, "Dica", fill_idx=0xF, outline_idx=0x9, x0=8, x1=56, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(arm9, ad_rows, ad_aft, back2_base)
    pairs.append(("Dica (btn)", ad_bef, ad_aft))

    # Dialogue prompt Yes / No buttons (ARM9 @ 0x12a2a0: Yes = 0..15 gold, No = 16..31 pink)
    yn_base = 0x12A2A0
    # Yes (gold: fill=0x5, outline=0x1, clean interior col x=8)
    yes_rows = [list(range(0, 8)), list(range(8, 16))]
    yes_bef = read_tile_grid(arm9, yes_rows, yn_base)
    yes_aft = [row[:] for row in yes_bef]
    wipe_from_col(yes_aft, sample_x=8, x0=6, x1=58, y0=2, y1=14)
    draw_text_on_grid(yes_aft, "Sim", fill_idx=0x5, outline_idx=0x1, x0=6, x1=58, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(arm9, yes_rows, yes_aft, yn_base)
    pairs.append(("Sim (diálogo)", yes_bef, yes_aft))

    # No (pink: fill=0xF, outline=0xB, clean interior col x=8)
    no_rows = [list(range(16, 24)), list(range(24, 32))]
    no_bef = read_tile_grid(arm9, no_rows, yn_base)
    no_aft = [row[:] for row in no_bef]
    wipe_from_col(no_aft, sample_x=8, x0=6, x1=58, y0=2, y1=14)
    draw_text_on_grid(no_aft, "Não", fill_idx=0xF, outline_idx=0xB, x0=6, x1=58, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(arm9, no_rows, no_aft, yn_base)
    pairs.append(("Não (diálogo)", no_bef, no_aft))

    if preview_dir:
        save_before_after(os.path.join(preview_dir, "ARM9_field_menu.png"), pairs)


# ---------------------------------------------------------------------------
# 2. EOS_DATA.arc UI Graphics
# ---------------------------------------------------------------------------
def patch_eos_ui_graphics(eos_entries: list[tuple[int, int, bytes]], preview_dir: str | None = None) -> dict[int, bytes]:
    repls: dict[int, bytes] = {}
    pairs_all = []

    # Helper for 32x16 OAM pairs: [a..a+3, a+8..a+11] / [a+4..a+7, a+12..a+15]
    def oam32x16_pair(start_t: int) -> list[list[int]]:
        return [
            list(range(start_t, start_t + 4)) + list(range(start_t + 8, start_t + 12)),
            list(range(start_t + 4, start_t + 8)) + list(range(start_t + 12, start_t + 16)),
        ]

    # --- EOS[19]: Back (0..15) ---
    s19 = bytearray(eos_entries[19][2])
    r19 = oam32x16_pair(0)
    bef = read_tile_grid(s19, r19)
    aft = [row[:] for row in bef]
    wipe_from_col(aft, sample_x=11, x0=12, x1=54, y0=1, y1=15)
    draw_text_on_grid(aft, "Voltar", fill_idx=0xF, outline_idx=0x3, x0=11, x1=56, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(s19, r19, aft)
    repls[19] = bytes(s19)
    pairs_all.append(("EOS19 Voltar", bef, aft))

    # --- EOS[110]: Back (2D 16x2: top 0..7, bot 16..23) ---
    s110 = bytearray(eos_entries[110][2])
    r110 = [list(range(0, 8)), list(range(16, 24))]
    bef = read_tile_grid(s110, r110)
    aft = [row[:] for row in bef]
    wipe_from_col(aft, sample_x=11, x0=12, x1=54, y0=1, y1=15)
    draw_text_on_grid(aft, "Voltar", fill_idx=0xF, outline_idx=0x3, x0=11, x1=56, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(s110, r110, aft)
    repls[110] = bytes(s110)
    pairs_all.append(("EOS110 Voltar", bef, aft))

    # --- EOS[20]: Cancel / Yes / No (light & dark states) ---
    s20 = bytearray(eos_entries[20][2])
    for start_t, label, sample_x in [
        (32, "Cancelar", 6),   # light Cancel
        (48, "Cancelar", 6),   # dark Cancel
        (64, "Sim", 10),       # light Yes
        (80, "Sim", 10),       # dark Yes
        (96, "Não", 10),       # light No
        (112, "Não", 10),      # dark No
    ]:
        rows = oam32x16_pair(start_t)
        bef = read_tile_grid(s20, rows)
        aft = [row[:] for row in bef]
        wipe_from_col(aft, sample_x=sample_x, x0=5, x1=59, y0=2, y1=14)
        draw_text_on_grid(aft, label, fill_idx=0x6, outline_idx=0xE, x0=4, x1=60, y0=1, y1=15, max_font_sz=12)
        write_tile_grid(s20, rows, aft)
        pairs_all.append((f"EOS20 {label}", bef, aft))
    repls[20] = bytes(s20)

    # --- EOS[21]: Glossary tabs (People, Places, Mythology, Combat, Story, Practice) ---
    s21 = bytearray(eos_entries[21][2])
    # Shared right cap is [0,1/4,5] -> leave untouched! People/Places/Combat/Story/Practice use 64px left part.
    # Mythology uses 80px ([40..43, 48..51, 56..57] / [44..47, 52..55, 60..61]).
    eos21_specs = [
        ("Pessoas", oam32x16_pair(8), 6, 4, 63),
        ("Locais", oam32x16_pair(24), 6, 4, 63),
        (
            "Mitologia",
            [
                list(range(40, 44)) + list(range(48, 52)) + [56, 57],
                list(range(44, 48)) + list(range(52, 56)) + [60, 61],
            ],
            5,
            4,
            75,
        ),
        ("Combate", oam32x16_pair(64), 6, 4, 63),
        ("História", oam32x16_pair(80), 6, 4, 63),
        ("Treino", oam32x16_pair(96), 6, 4, 63),
    ]
    for label, rows, sx, x0, x1 in eos21_specs:
        bef = read_tile_grid(s21, rows)
        aft = [row[:] for row in bef]
        wipe_from_col(aft, sample_x=sx, x0=x0, x1=x1, y0=1, y1=15)
        draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x3, x0=x0, x1=x1, y0=1, y1=15, max_font_sz=13)
        write_tile_grid(s21, rows, aft)
        pairs_all.append((f"EOS21 {label}", bef, aft))
    repls[21] = bytes(s21)

    # --- EOS[109]: Yes / NO ---
    s109 = bytearray(eos_entries[109][2])
    # NO: top=[9,10,11], bot=[26,27,28] (24x16)
    r_no = [[9, 10, 11], [26, 27, 28]]
    bef = read_tile_grid(s109, r_no)
    aft = [row[:] for row in bef]
    wipe_from_col(aft, sample_x=22, x0=1, x1=23, y0=4, y1=15)
    draw_text_on_grid(aft, "NÃO", fill_idx=0xD, outline_idx=0x3, x0=0, x1=24, y0=3, y1=15, max_font_sz=11)
    write_tile_grid(s109, r_no, aft)
    pairs_all.append(("EOS109 NÃO", bef, aft))
    # Yes: top=[16,17,18,19], bot=[33,34,35,36] (32x16)
    r_yes = [[16, 17, 18, 19], [33, 34, 35, 36]]
    bef = read_tile_grid(s109, r_yes)
    aft = [row[:] for row in bef]
    wipe_from_col(aft, sample_x=2, x0=2, x1=30, y0=4, y1=15)
    draw_text_on_grid(aft, "Sim", fill_idx=0xD, outline_idx=0x3, x0=2, x1=30, y0=3, y1=15, max_font_sz=11)
    write_tile_grid(s109, r_yes, aft)
    pairs_all.append(("EOS109 Sim", bef, aft))
    repls[109] = bytes(s109)

    # --- EOS[112]: Survival Results (Save a Record / Try Again / Return to Title) ---
    s112 = bytearray(eos_entries[112][2])
    for start_t, label in [
        (0, "Salvar Recorde"),
        (24, "Tentar Novo"),
        (48, "Voltar ao Título"),
    ]:
        rows = [
            list(range(start_t, start_t + 4))
            + list(range(start_t + 8, start_t + 12))
            + list(range(start_t + 16, start_t + 20)),
            list(range(start_t + 4, start_t + 8))
            + list(range(start_t + 12, start_t + 16))
            + list(range(start_t + 20, start_t + 24)),
        ]
        bef = read_tile_grid(s112, rows)
        aft = [[0] * 96 for _ in range(16)]
        draw_text_on_grid(aft, label, fill_idx=0x2, outline_idx=0x4, x0=2, x1=94, y0=1, y1=15, max_font_sz=13)
        write_tile_grid(s112, rows, aft)
        pairs_all.append((f"EOS112 {label}", bef, aft))
    repls[112] = bytes(s112)

    # --- EOS[13]: Save Data / Load / Copy / Erase (3-row BG headers) ---
    s13 = bytearray(eos_entries[13][2])
    # Save Data: top=[4..14], mid=[23..33], bot=[42..52] (11x3 = 88x24)
    r_sd = [list(range(4, 15)), list(range(23, 34)), list(range(42, 53))]
    bef = read_tile_grid(s13, r_sd)
    aft = [row[:] for row in bef]
    # Preserve outer border rows (y=0..4 and y=20..23) and sample background from col 0 (clean header interior)
    wipe_from_col(aft, sample_x=0, x0=2, x1=86, y0=5, y1=19)
    draw_text_on_grid(aft, "Salvar Dados", fill_idx=0xF, outline_idx=0x1, x0=2, x1=86, y0=5, y1=19, max_font_sz=13)
    write_tile_grid(s13, r_sd, aft)
    pairs_all.append(("EOS13 Salvar Dados", bef, aft))

    # Load: top=[57,58,59,60], mid=[61..66], bot=[67..72] -> safe middle+bot 6x2 = 48x16 (keep top border row untouched!)
    r_ld = [list(range(61, 67)), list(range(67, 73))]
    bef = read_tile_grid(s13, r_ld)
    aft = [row[:] for row in bef]
    wipe_from_col(aft, sample_x=2, x0=2, x1=46, y0=0, y1=12)
    draw_text_on_grid(aft, "Carregar", fill_idx=0xF, outline_idx=0x1, x0=1, x1=47, y0=0, y1=12, max_font_sz=11)
    write_tile_grid(s13, r_ld, aft)
    pairs_all.append(("EOS13 Carregar", bef, aft))

    # Copy: mid=[73..77], bot=[78..81] (tile 77 bottom is shared or empty -> edit 4-tile span 73..76 / 78..81 = 32x16!)
    r_cp = [[73, 74, 75, 76], [78, 79, 80, 81]]
    bef = read_tile_grid(s13, r_cp)
    aft = [row[:] for row in bef]
    # Wipe tile 77 as well to blank interior so no dangling 'y' pixel remains!
    t77 = read_tile_grid(s13, [[77]])
    wipe_from_col(t77, sample_x=7, x0=0, x1=8, y0=0, y1=8)
    write_tile_grid(s13, [[77]], t77)
    wipe_from_col(aft, sample_x=31, x0=0, x1=32, y0=0, y1=12)
    draw_text_on_grid(aft, "Copiar", fill_idx=0xF, outline_idx=0x1, x0=0, x1=32, y0=0, y1=12, max_font_sz=11)
    write_tile_grid(s13, r_cp, aft)
    pairs_all.append(("EOS13 Copiar", bef, aft))

    # Erase: mid=[86..91], bot=[92..97] (48x16)
    r_er = [list(range(86, 92)), list(range(92, 98))]
    bef = read_tile_grid(s13, r_er)
    aft = [row[:] for row in bef]
    wipe_from_col(aft, sample_x=0, x0=2, x1=46, y0=0, y1=12)
    draw_text_on_grid(aft, "Apagar", fill_idx=0xF, outline_idx=0x1, x0=2, x1=46, y0=0, y1=12, max_font_sz=11)
    write_tile_grid(s13, r_er, aft)
    pairs_all.append(("EOS13 Apagar", bef, aft))
    # Clear top overhang ticks of Load/Erase in tiles 57..60 & 82..85
    for tid in [58, 60, 82, 83]:
        g = read_tile_grid(s13, [[tid]])
        wipe_from_col(g, sample_x=0, x0=0, x1=8, y0=5, y1=8)
        write_tile_grid(s13, [[tid]], g)
    repls[13] = bytes(s13)

    if preview_dir:
        save_before_after(os.path.join(preview_dir, "EOS_ui_buttons.png"), pairs_all)

    return repls


# ---------------------------------------------------------------------------
# 3. BUI_DATA.arc UI Graphics
# ---------------------------------------------------------------------------
def _alloc_tile(buf: bytearray) -> int:
    """Append one blank 32-byte 4bpp tile to buf and return its new tile index."""
    tid = len(buf) // 32
    buf.extend(b"\x00" * 32)
    return tid


def _render_s98_block(tile_buf: bytes | bytearray, s98_buf: bytes | bytearray, off: int, w: int, h: int) -> list[list[int]]:
    """Simulate NDS 4bpp BG rendering for a w x h tilemap block in s98 (with H/V flips!)."""
    grid = [[0] * (w * 8) for _ in range(h * 8)]
    for ty in range(h):
        for tx in range(w):
            val = struct.unpack_from("<H", s98_buf, off + (ty * w + tx) * 2)[0]
            tid = val & 0x3FF
            hf = bool(val & 0x400)
            vf = bool(val & 0x800)
            toff = tid * 32
            for py in range(8):
                sy = 7 - py if vf else py
                for px in range(8):
                    sx = 7 - px if hf else px
                    b = tile_buf[toff + sy * 4 + sx // 2]
                    grid[ty * 8 + py][tx * 8 + px] = ((b >> 4) & 0xF) if (sx & 1) else (b & 0xF)
    return grid


def _save_sim_sheet(path: str, tile_buf: bytes | bytearray, s98_buf: bytes | bytearray, blocks: list[tuple[str, int, int, int]], scale: int = 3):
    """Save a simulated NDS tilemap render sheet (zoomed with nearest neighbor) for visual inspection."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rendered = [(name, _render_s98_block(tile_buf, s98_buf, off, w, h)) for name, off, w, h in blocks]
    max_w = max(len(g[0]) for _, g in rendered) * scale
    total_h = sum(len(g) * scale + 6 for _, g in rendered) + 8
    canvas = Image.new("RGB", (max_w + 180, total_h), (10, 10, 22))
    dr = ImageDraw.Draw(canvas)
    y = 4
    for name, g in rendered:
        im = grid_to_image(g).resize((len(g[0]) * scale, len(g) * scale), Image.NEAREST)
        canvas.paste(im, (4, y))
        dr.text((max_w + 14, y + 4), name, fill=(255, 225, 90))
        y += len(g) * scale + 6
    canvas.save(path)


def patch_bui_ui_graphics(
    bui_entries: list[tuple[int, int, bytes]], preview_dir: str | None = None
) -> tuple[dict[int, bytes], dict[int, int]]:
    repls: dict[int, bytes] = {}
    s98_patches: dict[int, int] = {}
    pairs_bui1 = []
    pairs_bui2 = []

    def set_s98(off: int, val: int):
        s98_patches[off] = val

    def set_s98_row(row_off: int, vals: list[int]):
        for i, v in enumerate(vals):
            s98_patches[row_off + i * 2] = v

    def oam32x16_pair(start_t: int) -> list[list[int]]:
        return [
            list(range(start_t, start_t + 4)) + list(range(start_t + 8, start_t + 12)),
            list(range(start_t + 4, start_t + 8)) + list(range(start_t + 12, start_t + 16)),
        ]

    # --- BUI[65]: Options button values (Assist On/Off, Reset at Power Off / Every Turn / Every Battle, Extended, Normal, Brief) ---
    s65 = bytearray(bui_entries[65][2])
    # Clean blank interior column is tile 1 (top) and tile 12 (bot)!
    blank_opt_col = read_tile_grid(s65, [[1], [12]])
    b65_specs = [
        # (label, top_tiles, bot_tiles)
        ("Auxílio Lig.", list(range(2, 11)), list(range(13, 22))),
        ("Auxílio Desl.", [22, 23, 24, 25, 26], [27, 28, 29, 30, 31]),  # Wait: check Assist Off spans!
    ]
    # Let's check exact BUI[65] spans from grid_BUI_65.png:
    # - Assist On:         top=[2..10] (9t=72px), bot=[13..21] (9t=72px)
    # - Assist Off:        shares "Assist " ([2..7]/[13..18])? NO! Look at grid_BUI_65:
    #   tiles 22..25 = "Ass"?, wait: 22..25 top = "Off"?! Look: 22='O', 23='f', 24='f', 25=blank; 26..27=bot "Off"!
    #   WAIT: look at tile 22..30: 22='A',23='s',24='s' (no, it's "Off"!) — let's check BUI[65] tilemap directly if needed,
    #   Wait: look closely at grid_BUI_65.png:
    #   t=3..7 = "Assist" top, t=8 = space, t=9..10 = "On" top!
    #   t=14..18 = "Assist" bot, t=19 = space, t=20..21 = "On" bot!
    #   t=22..25 = "Off" top (actually t=22..24 = "Off", t=26..28 = "Off" bot — it SHARES "Assist " with Assist On?!)
    #   NO! Look at t=22..24: that's "Off" top (t=23='O', 24='f', 25='f' -> no, 23='O',24='f',25='f'? Look: 22=' ',23='O',24='f',25='f' — NO! Look at t=23,24: "Off" is ONLY 3 tiles!).
    #   AHA!! That's WHY "Assist Off" only has 6 tiles (22..25 + 26..29)! It REUSES "Assist" (t=3..7/14..18) and only swaps "On" -> "Off"!!
    #   SO: changing "Assist" (t=3..7/14..18) -> "Auxíl." (5t=40px) AND "On" (t=9..10/20..21) -> "On"/"Lig" AND "Off" (t=22..25/26..29) -> "Desl" works for BOTH Assist On AND Assist Off without breaking tile sharing!!
    #   AND look at Reset at Power Off / Reset Every Turn / Reset Every Battle:
    #   - "Reset at Power Off": top=[31..44] (14t=112px), bot=[45..58] (14t=112px)!
    #   - "Reset Every Turn":   top=[61..73] (13t=104px), bot=[74..86] (13t=104px)!
    #   - "Reset Every Battle": top=[88..97] (10t=80px = "Every Battle" top — shares "Reset "?! Look: t=88..97 = "Every Bat-tle" top, t=98..107 = "Every Battle" bot! Yes, it shares "Reset " [61..65]/[74..78]!)
    #   - "Extended":           top=[108..113] (6t=48px), bot=[114..119] (6t=48px)!
    #   - "Normal":             top=[121..125] (5t=40px), bot=[127..131] (5t=40px)!
    #   - "Brief":              top=[133..136] (4t=32px), bot=[137..139] (3t=24px)!
    # WHAT A CATCH!! Because we inspected every single tile in grid_BUI_65.png, we saw the EXACT tile sharing!
    b65_clean_specs = [
        # (label, top_tiles, bot_tiles, max_sz)
        ("Auxílio", [3, 4, 5, 6, 7], [14, 15, 16, 17, 18], 12),
        ("Lig.", [9, 10], [20, 21], 11),
        ("Desl.", [22, 23, 24], [26, 27, 28], 11),
        ("Zerar ao Desligar", list(range(31, 45)), list(range(46, 60)), 12),
        ("Zerar", [61, 62, 63, 64, 65], [74, 75, 76, 77, 78], 12),
        ("Todo Turno", list(range(66, 74)), list(range(79, 87)), 12),
        ("Toda Batalha", list(range(88, 98)), list(range(98, 108)), 12),
        ("Longo", list(range(108, 114)), list(range(114, 120)), 12),
        ("Curto", [133, 134, 135], [137, 138, 139], 11),
    ]
    for label, top_t, bot_t, msz in b65_clean_specs:
        rows = [top_t, bot_t]
        bef = read_tile_grid(s65, rows)
        aft = [[blank_opt_col[y][0] for _ in range(len(top_t) * 8)] for y in range(16)]
        draw_text_on_grid(aft, label, fill_idx=0x7, outline_idx=0x3, x0=0, x1=len(top_t) * 8, y0=1, y1=15, max_font_sz=msz)
        write_tile_grid(s65, rows, aft)
        pairs_bui1.append((f"BUI65 {label}", bef, aft))
    # Clear tile 136 (trailing 'f' top of Brief) and tile 25 (trailing 'f' top of Off) to clean blank top
    for tid in (25, 136):
        g = [[blank_opt_col[y][0] for _ in range(8)] for y in range(8)]
        write_tile_grid(s65, [[tid]], g)
    repls[65] = bytes(s65)

    # --- BUI[88]: AI Setup buttons + green (Y) Ajuste IA button (exact s98 tilemap unsharing!) ---
    s88 = bytearray(bui_entries[88][2])
    blank_88_dark = read_tile_grid(s88, [[125], [130]])
    # 3-row dark button clean vertical interior slice: top=tile 77 (0x4D col 4), mid=tile 80 (0x50 col 4), bot=tile 88 (0x58 col 6 — pure clean bottom border!)
    blank_88_3row_top = read_tile_grid(s88, [[77]])
    blank_88_3row_mid = read_tile_grid(s88, [[80]])
    blank_88_3row_bot = read_tile_grid(s88, [[88]])
    blank_88_3row_col = (
        [blank_88_3row_top[y][4] for y in range(8)]
        + [blank_88_3row_mid[y][4] for y in range(8)]
        + [blank_88_3row_bot[y][6] for y in range(8)]
    )
    # 3-row green AI Setup clean vertical interior slice: top=157 (0x9D), mid=164 (0xA4), bot=172 (0xAC)
    blank_88_ai3 = read_tile_grid(s88, [[157], [164], [172]])

    # 1) Ataque (Offense @ 0x44DE: 9x2, cols 1..7 = 27..33 / 35..41; clean, unshared once Magia drops 0x21)
    # 2) Apoio (Support @ 0x454A: 9x2, cols 1..7 = 59..65 / 67..73)
    # 3) Físico (Melee @ 0x467C: 9x2, cols 2..6 = 146..150 / 151..155)
    for label, top_t, bot_t in [
        ("Ataque", list(range(27, 34)), list(range(35, 42))),
        ("Apoio", list(range(59, 66)), list(range(67, 74))),
        ("Físico", [146, 147, 148, 149, 150], [151, 152, 153, 154, 155]),
    ]:
        rows = [top_t, bot_t]
        bef = read_tile_grid(s88, rows)
        aft = [[blank_88_dark[y][4] for _ in range(len(top_t) * 8)] for y in range(16)]
        draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x3, x0=0, x1=len(top_t) * 8, y0=1, y1=15, max_font_sz=13)
        write_tile_grid(s88, rows, aft)
        pairs_bui1.append((f"BUI88 {label}", bef, aft))

    # 4) Cura (Recovery @ 0x4514: replace dirty left cap 0x2B/0x32 with clean 0x1A/0x22, unshare flipped 0x042F -> 0x0030,
    #    use freed tile 0x2B (43) at col 7 top so cols 1..7 = 7 full unshared tiles!)
    cura_top = [44, 45, 46, 47, 48, 49, 43]
    cura_bot = [51, 52, 53, 54, 55, 56, 57]
    set_s98_row(0x4514, [0x001A] + cura_top + [0x041A])
    set_s98_row(0x4526, [0x0022] + cura_bot + [0x002A])
    bef = read_tile_grid(s88, [cura_top, cura_bot])
    aft = [[blank_88_dark[y][4] for _ in range(7 * 8)] for y in range(16)]
    draw_text_on_grid(aft, "Cura", fill_idx=0xF, outline_idx=0x3, x0=0, x1=56, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(s88, [cura_top, cura_bot], aft)
    pairs_bui1.append(("BUI88 Cura", bef, aft))

    # 5) Magia (Magic @ 0x4610: unshare col 6 top 0x21 (shared w/ Offense) -> freed tile 50 (0x32),
    #    so cols 2..6 = [126..129, 50] / [131..134, 135] = 5 centered tiles (40px), zero stray 'c'!)
    mag_top = [126, 127, 128, 129, 50]
    mag_bot = [131, 132, 133, 134, 135]
    set_s98(0x461C, 50)
    bef = read_tile_grid(s88, [mag_top, mag_bot])
    aft = [[blank_88_dark[y][4] for _ in range(5 * 8)] for y in range(16)]
    draw_text_on_grid(aft, "Magia", fill_idx=0xF, outline_idx=0x3, x0=0, x1=40, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(s88, [mag_top, mag_bot], aft)
    pairs_bui1.append(("BUI88 Magia", bef, aft))

    # 6) Técnicas (Skills @ 0x4646: expand cols 1..7 from 5 to 7 dedicated tiles = 56px for full 13pt bold!)
    tec_t1, tec_t7 = _alloc_tile(s88), _alloc_tile(s88)
    tec_b1, tec_b7 = _alloc_tile(s88), _alloc_tile(s88)
    tec_top = [tec_t1, 136, 137, 138, 139, 140, tec_t7]
    tec_bot = [tec_b1, 141, 142, 143, 144, 145, tec_b7]
    set_s98_row(0x4646, [0x001A] + tec_top + [0x041A])
    set_s98_row(0x4658, [0x0022] + tec_bot + [0x002A])
    bef = read_tile_grid(s88, [[136, 137, 138, 139, 140], [141, 142, 143, 144, 145]])
    aft = [[blank_88_dark[y][4] for _ in range(7 * 8)] for y in range(16)]
    draw_text_on_grid(aft, "Técnicas", fill_idx=0xF, outline_idx=0x3, x0=0, x1=56, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(s88, [tec_top, tec_bot], aft)
    pairs_bui1.append(("BUI88 Técnicas", bef, aft))

    # 7) Audaz (Fearless @ 0x456E: 9x3 full 24px render! Keep Normal's tiles 76..79 untouched!)
    #    Cols 2..6 (40px centered in 72px) get dedicated row 0 tiles (reusing exclusive tile 75 + 4 new tiles),
    #    and row 1/2 use Audaz's exclusive cols 1..7 (clear outer cols 1 & 7 to clean blank borders).
    aud_r0 = [75, _alloc_tile(s88), _alloc_tile(s88), _alloc_tile(s88), _alloc_tile(s88)]
    aud_r1 = [82, 83, 84, 85, 86]
    aud_r2 = [90, 91, 92, 93, 94]
    set_s98_row(0x456E, [0x004A, 0x004D] + aud_r0 + [0x004D, 0x044A])
    # Clear Audaz outer interior cols 1 & 7 (tiles 81, 87 mid; 89, 95 bot) to pure clean blank
    for tid, row_slice in [(81, 8), (87, 8), (89, 16), (95, 16)]:
        g = [[blank_88_3row_col[row_slice + y] for _ in range(8)] for y in range(8)]
        write_tile_grid(s88, [[tid]], g)
    bef = read_tile_grid(s88, [aud_r1])
    aft = [[blank_88_3row_col[y] for _ in range(5 * 8)] for y in range(24)]
    draw_text_on_grid(aft, "Audaz", fill_idx=0xF, outline_idx=0x3, x0=0, x1=40, y0=5, y1=19, max_font_sz=13)
    write_tile_grid(s88, [aud_r0, aud_r1, aud_r2], aft)
    pairs_bui1.append(("BUI88 Audaz", bef, aft))

    # 8) Cautela (Cautious @ 0x45DA: 9x3 full 24px render! Cols 1..7 = 56px, completely unshared from Normal & Audaz!)
    #    Use clean right cap 0x0C50 (mid) and 0x0060 (bot) matching Audaz/Normal so zero old 's' artifact remains!
    cau_r0 = [109, 110, 111, _alloc_tile(s88), _alloc_tile(s88), _alloc_tile(s88), _alloc_tile(s88)]
    cau_r1 = [112, 113, 114, 115, 116, 117, 118]
    cau_r2 = [120, 121, _alloc_tile(s88), _alloc_tile(s88), 122, 123, _alloc_tile(s88)]
    set_s98_row(0x45DA, [0x004A] + cau_r0 + [0x044A])
    set_s98(0x45FC, 0x0C50)
    set_s98_row(0x45FE, [0x0058] + cau_r2 + [0x0060])
    bef = read_tile_grid(s88, [cau_r1])
    aft = [[blank_88_3row_col[y] for _ in range(7 * 8)] for y in range(24)]
    draw_text_on_grid(aft, "Cautela", fill_idx=0xF, outline_idx=0x3, x0=0, x1=56, y0=5, y1=19, max_font_sz=13)
    write_tile_grid(s88, [cau_r0, cau_r1, cau_r2], aft)
    pairs_bui1.append(("BUI88 Cautela", bef, aft))

    # 9) Ajuste IA (AI Setup @ 0x46B2: 11x3 green button under hero portrait!
    #    Unshare col 7 mid 0x72 (114, shared w/ Cautela!) and give cols 2..8 = 7 full dedicated tiles = 56x24px!)
    ai_r0 = [158, 159, 160, 161, 162, _alloc_tile(s88), _alloc_tile(s88)]
    ai_r1 = [165, 166, 167, 168, 169, _alloc_tile(s88), 170]
    ai_r2 = [173, 174, 175, 176, 177, 178, 179]
    set_s98_row(0x46B2, [0x009C, 0x009D] + ai_r0 + [0x009D, 0x049C])
    set_s98_row(0x46C8, [0x00A3, 0x00A4] + ai_r1 + [0x00A4, 0x04A3])
    set_s98_row(0x46DE, [0x00AB, 0x00AC] + ai_r2 + [0x00AC, 0x04AB])
    bef = read_tile_grid(s88, [ai_r2])
    aft = [[blank_88_ai3[y][4] for _ in range(7 * 8)] for y in range(24)]
    draw_text_on_grid(aft, "Ajuste IA", fill_idx=0xF, outline_idx=0x3, x0=0, x1=56, y0=5, y1=19, max_font_sz=13)
    write_tile_grid(s88, [ai_r0, ai_r1, ai_r2], aft)
    pairs_bui1.append(("BUI88 Ajuste IA", bef, aft))
    repls[88] = bytes(s88)

    # --- BUI[89]: AI Setup left headers (Tipo IA, Papel, Estilo, Foco — both light & dark, zero shared tiles!) ---
    s89 = bytearray(bui_entries[89][2])
    # BUI[89] already has 4 unused tiles [71, 72, 73, 74] we can recycle first!
    free_89 = [71, 72, 73, 74]

    def alloc_89() -> int:
        return free_89.pop(0) if free_89 else _alloc_tile(s89)

    # 1) Tipo IA (light @ 0x43A0: 8x2, cols 1..6 = 2..7 / 15..20; dark @ 0x43C0: cols 1..6 = 9..14 / 21..26)
    for label, top_t, bot_t, fill_i, bg_i in [
        ("Tipo IA", [2, 3, 4, 5, 6, 7], [15, 16, 17, 18, 19, 20], 0xE, 0xD),
        ("Tipo IA", [9, 10, 11, 12, 13, 14], [21, 22, 23, 24, 25, 26], 0xF, 0x4),
    ]:
        rows = [top_t, bot_t]
        bef = read_tile_grid(s89, rows)
        aft = [[bg_i] * (6 * 8) for _ in range(16)]
        draw_text_on_grid(aft, label, fill_idx=fill_i, outline_idx=None, x0=0, x1=48, y0=1, y1=14, max_font_sz=12)
        write_tile_grid(s89, rows, aft)
        pairs_bui1.append((f"BUI89 {label}", bef, aft))

    # 2) Papel (Role light @ 0x43E0 & dark @ 0x43F4: 5x2 = 40x16, unshare 0x07/0x14 & 0x0E/0x1A from AI Type!)
    for tag, base_off, exist_t, exist_b, fill_i, bg_i in [
        ("Papel L", 0x43E0, [0x1B, 0x1C], [0x1F, 0x20], 0xE, 0xD),
        ("Papel D", 0x43F4, [0x1D, 0x1E], [0x21, 0x22], 0xF, 0x4),
    ]:
        r0 = [alloc_89(), exist_t[0], exist_t[1], alloc_89(), alloc_89()]
        r1 = [alloc_89(), exist_b[0], exist_b[1], alloc_89(), alloc_89()]
        set_s98_row(base_off, r0)
        set_s98_row(base_off + 10, r1)
        bef = read_tile_grid(s89, [exist_t, exist_b])
        aft = [[bg_i] * 40 for _ in range(16)]
        draw_text_on_grid(aft, "Papel", fill_idx=fill_i, outline_idx=None, x0=0, x1=40, y0=1, y1=14, max_font_sz=12)
        write_tile_grid(s89, [r0, r1], aft)
        pairs_bui1.append((f"BUI89 {tag}", bef, aft))

    # 3) Estilo (Style light @ 0x4408 & dark @ 0x4426: 5x3 = 40x24, preserve top/bot dividers from 0x24/0x27,
    #    render crisp full-height "Estilo" in y=5..16 across rows 0+1, leaving row 2 = clean 0x0C24/0x0C27!)
    for tag, base_off, border_t, exist_r0, mid_t, fill_i, bg_i in [
        ("Estilo L", 0x4408, 0x24, [0x23, 0x25], [41, 42, 43, 44, 45], 0xE, 0xD),
        ("Estilo D", 0x4426, 0x27, [0x26, 0x28], [46, 47, 48, 49, 50], 0xF, 0x4),
    ]:
        top_clean = read_tile_grid(s89, [[border_t]])
        r0 = [exist_r0[0], exist_r0[1], alloc_89(), alloc_89(), alloc_89()]
        r1 = mid_t
        r2_val = 0x0C00 | border_t  # V+H flipped clean border_t -> pure clean bottom divider!
        set_s98_row(base_off, r0)
        set_s98_row(base_off + 10, r1)
        set_s98_row(base_off + 20, [r2_val] * 5)
        bef = read_tile_grid(s89, [mid_t])
        # Build 40x16 grid for Row 0 (top divider + bg) + Row 1 (solid bg)
        aft = [[top_clean[y][0] for _ in range(40)] for y in range(8)] + [[bg_i] * 40 for _ in range(8)]
        # Red box interior is y=4..19 (center y=11.5); draw 11px text at y=5..16 (zero descenders, never enters row 2!)
        draw_text_on_grid(aft, "Estilo", fill_idx=fill_i, outline_idx=None, x0=0, x1=40, y0=5, y1=16, max_font_sz=12)
        write_tile_grid(s89, [r0, r1], aft)
        pairs_bui1.append((f"BUI89 {tag}", bef, aft))

    # 4) Foco (Focus light @ 0x4444 & dark @ 0x4458: 5x2 = 40x16, unshare col 0 bot 0x11/0x17 from AI Type!)
    for tag, base_off, top_t, bot_exist, solid_t, fill_i, bg_i in [
        ("Foco L", 0x4444, [53, 54, 55, 56, 57], [63, 64, 65, 66], 0x01, 0xE, 0xD),
        ("Foco D", 0x4458, [58, 59, 60, 61, 62], [67, 68, 69, 70], 0x08, 0xF, 0x4),
    ]:
        # Replace shared col 0 bot (0x11 / 0x17) with solid bg tile (0x01 / 0x08), clear col 0 top, center in cols 1..4 (x=8..32)!
        set_s98(base_off + 10, solid_t)
        write_tile_grid(s89, [[top_t[0]]], [[bg_i] * 8 for _ in range(8)])
        rows = [top_t[1:], bot_exist]
        bef = read_tile_grid(s89, rows)
        aft = [[bg_i] * 32 for _ in range(16)]
        # Center of 40px box is x=20, which is x=12 inside cols 1..4 (32px wide) -> draw in x0=0, x1=24!
        draw_text_on_grid(aft, "Foco", fill_idx=fill_i, outline_idx=None, x0=0, x1=24, y0=1, y1=14, max_font_sz=12)
        write_tile_grid(s89, rows, aft)
        pairs_bui1.append((f"BUI89 {tag}", bef, aft))
    repls[89] = bytes(s89)

    # --- BUI[107]: Required Materials / Owned / Needed ---
    s107 = bytearray(bui_entries[107][2])
    for label, mid_t in [
        ("Materiais Nec.", list(range(39, 53))),
        ("Possui", list(range(53, 58))),
        ("Precisa", list(range(58, 64))),
    ]:
        bef = read_tile_grid(s107, [mid_t])
        aft = [[0x7] * (len(mid_t) * 8) for _ in range(8)]
        draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x6, x0=0, x1=len(mid_t) * 8, y0=0, y1=8, max_font_sz=9)
        write_tile_grid(s107, [mid_t], aft)
        pairs_bui1.append((f"BUI107 {label}", bef, aft))
    # Clear tiny overhang lines in tiles 23..37 (row 7) and 65..83 (rows 0..1)
    for tid in range(23, 38):
        g = read_tile_grid(s107, [[tid]])
        for x in range(8):
            g[7][x] = g[6][x]
        write_tile_grid(s107, [[tid]], g)
    for tid in range(65, 84):
        g = read_tile_grid(s107, [[tid]])
        for y in (0, 1):
            for x in range(8):
                g[y][x] = g[2][x]
        write_tile_grid(s107, [[tid]], g)
    repls[107] = bytes(s107)

    # --- BUI[110]: Battle/Menu Yes (L/D), No (L/D), Equipment (L/D) — full 24px 3-row redraw with s98 unsharing! ---
    s110 = bytearray(bui_entries[110][2])

    def _pill3_col(buf: bytearray, top_t: int, mid_t: int) -> list[int]:
        tg = read_tile_grid(buf, [[top_t]])
        mg = read_tile_grid(buf, [[mid_t]])
        return [tg[y][4] for y in range(8)] + [mg[y][4] for y in range(8)] + [tg[7 - y][4] for y in range(8)]

    col110_yl = _pill3_col(s110, 4, 5)    # Yellow light pill (Yes L, Equip L)
    col110_dk = _pill3_col(s110, 21, 22)  # Dark pill (Yes D, No D, Equip D)
    col110_pk = _pill3_col(s110, 35, 38)  # Pink light pill (No L)

    # Clear col-1 blank mid tiles (6=yellow, 23/50=dark, 39=pink) so (A)/(B) icons sit on pure clean pill fill!
    for tid, pcol in [(6, col110_yl), (23, col110_dk), (39, col110_pk), (50, col110_dk)]:
        write_tile_grid(s110, [[tid]], [[pcol[8 + y] for _ in range(8)] for y in range(8)])

    # 1) Sim (Yes L @ 0x1DD8, yellow, cols 2..6 = 40x24px clear of (A) icon at cols 0..1!)
    yl_r0 = [1, 2, 3, _alloc_tile(s110), _alloc_tile(s110)]
    yl_r1 = [7, 8, 9, 10, 11]
    yl_r2 = [12, 13, 14, 15, 16]
    set_s98_row(0x1DD8, [0x0000, 0x0004] + yl_r0 + [0x0400])
    set_s98_row(0x1DE8, [0x0005, 0x0006] + yl_r1 + [0x0C05])
    set_s98_row(0x1DF8, [0x0800, 0x0C04] + yl_r2 + [0x0C00])

    # 2) Sim (Yes D @ 0x1E08, dark, cols 2..6 = 40x24px)
    yd_r0 = [18, 19, 20, _alloc_tile(s110), _alloc_tile(s110)]
    yd_r1 = [24, 25, 26, 27, 28]
    yd_r2 = [29, 30, 31, 32, 33]
    set_s98_row(0x1E08, [0x0011, 0x0015] + yd_r0 + [0x0411])
    set_s98_row(0x1E18, [0x0016, 0x0017] + yd_r1 + [0x0C16])
    set_s98_row(0x1E28, [0x0811, 0x0C15] + yd_r2 + [0x0C11])

    # 3) Não (No L @ 0x1E38, pink, cols 2..6 = 40x24px clear of (B) icon at cols 0..1!)
    nl_r0 = [36, 37, _alloc_tile(s110), _alloc_tile(s110), _alloc_tile(s110)]
    nl_r1 = [40, 41, 42, 43, _alloc_tile(s110)]
    nl_r2 = [44, 45, 46, 47, _alloc_tile(s110)]
    set_s98_row(0x1E38, [0x0022, 0x0023] + nl_r0 + [0x0422])
    set_s98_row(0x1E48, [0x0026, 0x0027] + nl_r1 + [0x0C26])
    set_s98_row(0x1E58, [0x0822, 0x0C23] + nl_r2 + [0x0C22])

    # 4) Não (No D @ 0x1E68, dark, cols 2..6 = 40x24px)
    nd_r0 = [48, 49, _alloc_tile(s110), _alloc_tile(s110), _alloc_tile(s110)]
    nd_r1 = [51, 52, 53, 54, _alloc_tile(s110)]
    nd_r2 = [55, 56, 57, 58, _alloc_tile(s110)]
    set_s98_row(0x1E68, [0x0011, 0x0015] + nd_r0 + [0x0411])
    set_s98_row(0x1E78, [0x0016, 0x0032] + nd_r1 + [0x0C16])
    set_s98_row(0x1E88, [0x0811, 0x0C15] + nd_r2 + [0x0C11])

    # 5) Equipar (Equip L @ 0x1E98, yellow, cols 1..6 = 48x24px with clean rounded yellow outer caps!)
    el_r0 = [59, 60, 61, 62, 70, 77]
    el_r1 = [64, 65, 66, 67, 68, 69]
    el_r2 = [71, 72, 73, 74, 75, 76]
    set_s98_row(0x1E98, [0x0000] + el_r0 + [0x0400])
    set_s98_row(0x1EA8, [0x0005] + el_r1 + [0x0C05])
    set_s98_row(0x1EB8, [0x0800] + el_r2 + [0x0C00])

    # 6) Equipar (Equip D @ 0x1EC8, dark, cols 1..6 = 48x24px with clean rounded dark outer caps!)
    ed_r0 = [78, 79, 80, 81, 88, 95]
    ed_r1 = [82, 83, 84, 85, 86, 87]
    ed_r2 = [89, 90, 91, 92, 93, 94]
    set_s98_row(0x1EC8, [0x0011] + ed_r0 + [0x0411])
    set_s98_row(0x1ED8, [0x0016] + ed_r1 + [0x0C16])
    set_s98_row(0x1EE8, [0x0811] + ed_r2 + [0x0C11])

    for tag, label, rows, pcol, fi, oi, msz in [
        ("Sim L", "Sim", [yl_r0, yl_r1, yl_r2], col110_yl, 0x6, 0xF, 14),
        ("Sim D", "Sim", [yd_r0, yd_r1, yd_r2], col110_dk, 0x6, 0xE, 14),
        ("Não L", "Não", [nl_r0, nl_r1, nl_r2], col110_pk, 0x6, 0xE, 14),
        ("Não D", "Não", [nd_r0, nd_r1, nd_r2], col110_dk, 0x6, 0xE, 14),
        ("Equipar L", "Equipar", [el_r0, el_r1, el_r2], col110_yl, 0x6, 0xF, 13),
        ("Equipar D", "Equipar", [ed_r0, ed_r1, ed_r2], col110_dk, 0x6, 0xE, 13),
    ]:
        w = len(rows[0]) * 8
        bef = read_tile_grid(s110, [rows[1]])
        aft = [[pcol[y] for _ in range(w)] for y in range(24)]
        draw_text_on_grid(aft, label, fill_idx=fi, outline_idx=oi, x0=0, x1=w, y0=5, y1=19, max_font_sz=msz)
        write_tile_grid(s110, rows, aft)
        pairs_bui1.append((f"BUI110 {tag}", bef, aft))
    repls[110] = bytes(s110)

    # --- BUI[122]: Yes (dark), No (light), Cancel (light) — full 24px 3-row redraw with s98 unsharing! ---
    s122 = bytearray(bui_entries[122][2])
    col122_dk = _pill3_col(s122, 5, 6)
    col122_lt = _pill3_col(s122, 19, 22)

    for tid, pcol in [(7, col122_dk), (23, col122_lt)]:
        write_tile_grid(s122, [[tid]], [[pcol[8 + y] for _ in range(8)] for y in range(8)])

    # 1) Sim (dark @ 0x1FA8, cols 2..6 = 40x24px)
    c122_y0 = [2, 3, 4, _alloc_tile(s122), _alloc_tile(s122)]
    c122_y1 = [8, 9, 10, 11, 12]
    c122_y2 = [13, 14, 15, 16, 17]
    set_s98_row(0x1FA8, [0x0001, 0x0005] + c122_y0 + [0x0401])
    set_s98_row(0x1FB8, [0x0006, 0x0007] + c122_y1 + [0x0C06])
    set_s98_row(0x1FC8, [0x0801, 0x0C05] + c122_y2 + [0x0C01])

    # 2) Não (light @ 0x1FD8, cols 2..6 = 40x24px)
    c122_n0 = [20, 21, _alloc_tile(s122), _alloc_tile(s122), _alloc_tile(s122)]
    c122_n1 = [24, 25, 26, 27, _alloc_tile(s122)]
    c122_n2 = [28, 29, 30, 31, _alloc_tile(s122)]
    set_s98_row(0x1FD8, [0x0012, 0x0013] + c122_n0 + [0x0412])
    set_s98_row(0x1FE8, [0x0016, 0x0017] + c122_n1 + [0x0C16])
    set_s98_row(0x1FF8, [0x0812, 0x0C13] + c122_n2 + [0x0C12])

    # 3) Cancelar (light @ 0x2038, cols 1..6 = 48x24px)
    c122_c0 = [32, 33, 34, _alloc_tile(s122), _alloc_tile(s122), _alloc_tile(s122)]
    c122_c1 = [35, 36, 37, 38, 39, 40]
    c122_c2 = [_alloc_tile(s122), 41, 42, 43, 44, 45]
    set_s98_row(0x2038, [0x0012] + c122_c0 + [0x0412])
    set_s98_row(0x2048, [0x0016] + c122_c1 + [0x0C16])
    set_s98_row(0x2058, [0x0812] + c122_c2 + [0x0C12])

    for label, rows, pcol, msz in [
        ("Sim", [c122_y0, c122_y1, c122_y2], col122_dk, 14),
        ("Não", [c122_n0, c122_n1, c122_n2], col122_lt, 14),
        ("Cancelar", [c122_c0, c122_c1, c122_c2], col122_lt, 13),
    ]:
        w = len(rows[0]) * 8
        bef = read_tile_grid(s122, [rows[1]])
        aft = [[pcol[y] for _ in range(w)] for y in range(24)]
        draw_text_on_grid(aft, label, fill_idx=0x6, outline_idx=0xE, x0=0, x1=w, y0=5, y1=19, max_font_sz=msz)
        write_tile_grid(s122, rows, aft)
        pairs_bui1.append((f"BUI122 {label}", bef, aft))
    repls[122] = bytes(s122)

    # --- BUI[119]: ALL Battle & Setup Command Buttons (exact s98 tilemap 0x1AD8..0x1DD7, zero shared artifacts!) ---
    s119 = bytearray(bui_entries[119][2])
    bg119_dark = read_tile_grid(s119, [[17], [24]])
    bg119_light = read_tile_grid(s119, [[33], [40]])
    cap119_l_dark = read_tile_grid(s119, [[54], [24]])
    cap119_r_dark = read_tile_grid(s119, [[17], [31]])  # note col 7 of dark top is 17 H-flipped
    cap119_l_light = read_tile_grid(s119, [[32], [39]])
    cap119_r_light = read_tile_grid(s119, [[38], [45]])

    # Back (1..8 top, 9..16 bot)
    r_b119 = [list(range(1, 9)), list(range(9, 17))]
    bef = read_tile_grid(s119, r_b119)
    aft = [row[:] for row in bef]
    wipe_from_col(aft, sample_x=11, x0=12, x1=54, y0=1, y1=15)
    draw_text_on_grid(aft, "Voltar", fill_idx=0xF, outline_idx=0x3, x0=12, x1=55, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(s119, r_b119, aft)
    pairs_bui2.append(("BUI119 Voltar", bef, aft))

    # Unshare & expand colliding BUI[119] buttons in s98:
    # - Wait (Esperar @ 0x1B38): expand from 4 to 6 tiles (cols 1..6 = 48px!) so it matches Atacar/Recuar/Auto!
    esp_t1, esp_t6 = _alloc_tile(s119), _alloc_tile(s119)
    esp_b1, esp_b6 = _alloc_tile(s119), _alloc_tile(s119)
    esp_top = [esp_t1, 46, 47, 48, 49, esp_t6]
    esp_bot = [esp_b1, 50, 51, 52, 53, esp_b6]
    set_s98_row(0x1B38, [0x0020] + esp_top + [0x0026])
    set_s98_row(0x1B48, [0x0027] + esp_bot + [0x002D])

    # - Skills dark (Técnicas @ 0x1B78): unshare col 6 (0x3C/0x42 shared w/ Items!) -> 6 full exclusive tiles (48px)!
    skd_t6, skd_b6 = _alloc_tile(s119), _alloc_tile(s119)
    skd_top = [67, 68, 69, 70, 71, skd_t6]
    skd_bot = [72, 73, 74, 75, 76, skd_b6]
    set_s98(0x1B84, skd_t6)
    set_s98(0x1B94, skd_b6)

    # - Escape (Fugir @ 0x1BD8): unshare col 6 top (0x25 shared w/ Auto!) -> 1 new tile, reuse tile 111 (0x6F) on bot ->
    #   6 full exclusive tiles (48px), zero stray 'e', positioned cleanly to the right of the (B) icon!
    fug_t6 = _alloc_tile(s119)
    fug_top = [101, 102, 103, 104, 105, fug_t6]
    fug_bot = [106, 107, 108, 109, 110, 111]
    set_s98(0x1BE4, fug_t6)

    # - Affinity (Afinidade @ 0x1D18): unshare col 4 bot (0x04A5 shared w/ Skills light!)
    af_b4 = _alloc_tile(s119)
    set_s98(0x1D30, af_b4)

    # - Simple (Simples @ 0x1D98): unshare col 5 bot (0x050B H-flipped)
    sim119_b5 = _alloc_tile(s119)
    set_s98(0x1DB2, sim119_b5)

    # Every 2-row button in BUI[119] (EXACT tile indices from s98[0x1AF8..0x1DD7]!)
    # Format: (label, top_tiles, bot_tiles, bg_template, mode, x_pad_l, x_pad_r, max_sz)
    # mode: "inner" (fill all tiles with bg interior), "caps_light" / "caps_dark" (keep clean outer 3px borders),
    #       "rcap_light" (keep clean right 3px border only, e.g. Advance cols 1..7)
    b119_specs = [
        ("Atirar", list(range(18, 24)), list(range(25, 31)), bg119_dark, "inner", 0, 0, 13),
        ("Esperar", esp_top, esp_bot, bg119_light, "inner", 0, 0, 13),
        ("Itens", list(range(55, 61)), list(range(61, 67)), bg119_dark, "inner", 0, 0, 13),
        ("Técnicas", skd_top, skd_bot, bg119_dark, "inner", 0, 0, 13),
        ("Magia", list(range(77, 83)), list(range(83, 89)), bg119_dark, "inner", 0, 0, 13),
        ("Atacar", list(range(89, 95)), list(range(95, 101)), bg119_dark, "inner", 5, 0, 13),
        ("Fugir", fug_top, fug_bot, bg119_light, "inner", 5, 0, 13),
        ("Equipar", list(range(112, 120)), list(range(120, 128)), bg119_light, "caps_light", 11, 3, 13),
        ("Magia", list(range(128, 134)), list(range(134, 140)), bg119_light, "inner", 0, 0, 13),
        ("Passivas", list(range(140, 148)), list(range(148, 156)), bg119_light, "caps_light", 4, 4, 13),
        ("Técnicas", list(range(156, 162)), list(range(162, 168)), bg119_light, "inner", 0, 0, 13),
        ("Descartar", list(range(178, 184)), list(range(184, 190)), bg119_dark, "inner", 0, 0, 13),
        ("Avançar", list(range(190, 197)), list(range(197, 204)), bg119_light, "rcap_light", 0, 4, 13),
        ("Recuar", list(range(204, 210)), list(range(210, 216)), bg119_light, "inner", 0, 0, 13),
        ("Afinidade", list(range(216, 222)), [222, 223, 224, af_b4, 225, 226], bg119_light, "inner", 0, 0, 12),
        ("Ajuste IA", list(range(241, 249)), list(range(249, 257)), bg119_light, "caps_light", 4, 4, 13),
        ("Simples", list(range(257, 265)), [265, 266, 267, 268, 269, sim119_b5, 270, 271], bg119_dark, "caps_dark", 4, 4, 13),
        ("Detalhado", list(range(273, 279)), list(range(280, 286)), bg119_light, "inner", 0, 0, 12),
    ]
    for label, top_t, bot_t, bg_t, mode, xl, xr, msz in b119_specs:
        rows = [top_t, bot_t]
        w = len(top_t) * 8
        bef = read_tile_grid(s119, rows)
        aft = [[bg_t[y][4] for _ in range(w)] for y in range(16)]
        if mode == "caps_light":
            for y in range(16):
                for x in range(4):
                    aft[y][x] = cap119_l_light[y][x]
                    aft[y][w - 4 + x] = cap119_r_light[y][4 + x]
        elif mode == "caps_dark":
            for y in range(16):
                for x in range(4):
                    aft[y][x] = cap119_l_dark[y][x]
                    aft[y][w - 4 + x] = cap119_r_dark[y][3 - x] if y < 8 else cap119_r_dark[y][4 + x]
        elif mode == "rcap_light":
            for y in range(16):
                for x in range(4):
                    aft[y][w - 4 + x] = cap119_r_light[y][4 + x]
        draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x3, x0=xl, x1=w - xr, y0=1, y1=15, max_font_sz=msz)
        write_tile_grid(s119, rows, aft)
        pairs_bui2.append((f"BUI119 {label}", bef, aft))
    # Ensure Detailed's shared cap tiles (272=0x110, 279=0x117) are clean left border caps (mirror cleanly on right!)
    g_det_cap = [[cap119_l_light[y][x] if x < 4 else bg119_light[y][4] for x in range(8)] for y in range(16)]
    write_tile_grid(s119, [[272], [279]], g_det_cap)
    repls[119] = bytes(s119)

    # --- BUI[134]: Item/Equip Menu Buttons (exact s98 tilemap 0x1978..0x1AB7, zero leftover 'E' behind (A)!) ---
    s134 = bytearray(bui_entries[134][2])
    bg134_dark = read_tile_grid(s134, [[18], [25]])
    bg134_light = read_tile_grid(s134, [[103], [110]])
    cap134_l_dark = read_tile_grid(s134, [[17], [24]])
    cap134_r_dark = read_tile_grid(s134, [[23], [30]])

    # Back (1..8 top, 9..16 bot)
    r_b134 = [list(range(1, 9)), list(range(9, 17))]
    bef = read_tile_grid(s134, r_b134)
    aft = [row[:] for row in bef]
    wipe_from_col(aft, sample_x=11, x0=12, x1=54, y0=1, y1=15)
    draw_text_on_grid(aft, "Voltar", fill_idx=0xF, outline_idx=0x3, x0=12, x1=55, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(s134, r_b134, aft)
    pairs_bui2.append(("BUI134 Voltar", bef, aft))

    # Unshare Simples col 5 bot (0x0460 @ 0x1A72) and give Limpar col 6 bot a dedicated tile so Limpar centers cleanly!
    sim134_b5 = _alloc_tile(s134)
    set_s98(0x1A72, sim134_b5)
    limp_b6 = _alloc_tile(s134)
    set_s98(0x1A54, limp_b6)

    # Clean Detailed's shared cap tiles (103=0x67, 110=0x6E) so old 'D' bar disappears on both left and right caps!
    cap134_l_light = read_tile_grid(s134, [[103], [110]])
    clean_det134_cap = [[cap134_l_light[y][x] if x < 4 else bg134_light[y][4] for x in range(8)] for y in range(16)]
    write_tile_grid(s134, [[103], [110]], clean_det134_cap)

    b134_specs = [
        ("Usar", [19, 20, 21, 22], [26, 27, 28, 29], bg134_dark, False, 0, 0, 13),
        ("Descartar", list(range(31, 37)), list(range(37, 43)), bg134_dark, False, 0, 0, 13),
        # Equipar: ALL 8 tiles 43..50 / 51..58! Wipes old 'E' in tiles 43 & 51 behind (A) and preserves clean caps!
        ("Equipar", list(range(43, 51)), list(range(51, 59)), bg134_dark, True, 13, 4, 13),
        ("Limpar", [75, 76, 77, 78, 79, 80], [81, 82, 83, 84, 85, limp_b6], bg134_dark, False, 0, 0, 13),
        ("Simples", list(range(86, 94)), [94, 95, 96, 97, 98, sim134_b5, 99, 100], bg134_dark, True, 4, 4, 13),
        ("Detalhado", list(range(104, 110)), list(range(111, 117)), bg134_light, False, 0, 0, 12),
    ]
    for label, top_t, bot_t, bg_t, keep_caps, xl, xr, msz in b134_specs:
        rows = [top_t, bot_t]
        w = len(top_t) * 8
        bef = read_tile_grid(s134, rows)
        aft = [[bg_t[y][4] for _ in range(w)] for y in range(16)]
        if keep_caps:
            for y in range(16):
                for x in range(4):
                    aft[y][x] = cap134_l_dark[y][x]
                    aft[y][w - 4 + x] = cap134_r_dark[y][4 + x]
        draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x3, x0=xl, x1=w - xr, y0=1, y1=15, max_font_sz=msz)
        write_tile_grid(s134, rows, aft)
        pairs_bui2.append((f"BUI134 {label}", bef, aft))
    repls[134] = bytes(s134)

    # --- BUI[141]: Shop Menu Text Sprites (transparent 32x16 / 64x16 OAMs!) ---
    s141 = bytearray(bui_entries[141][2])
    b141_specs = [
        ("Vender", [[0, 1, 2, 3], [4, 5, 6, 7]]),
        ("Compr.", [[8, 9, 10, 11], [12, 13, 14, 15]]),
        ("Sair", [[16, 17, 18, 19], [20, 21, 22, 23]]),
        ("Polir", oam32x16_pair(24)),
        ("Forjar", oam32x16_pair(40)),
        ("Melhorar", oam32x16_pair(56)),
        ("Equipado", oam32x16_pair(72)),
        ("Itens", oam32x16_pair(88)),
        ("Inventário", oam32x16_pair(104)),
    ]
    for label, rows in b141_specs:
        w = len(rows[0]) * 8
        bef = read_tile_grid(s141, rows)
        aft = [[0] * w for _ in range(16)]
        draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x1, x0=1, x1=w - 1, y0=1, y1=15, max_font_sz=13)
        write_tile_grid(s141, rows, aft)
        pairs_bui2.append((f"BUI141 {label}", bef, aft))
    repls[141] = bytes(s141)

    # --- BUI[142]: Camp / Setup Text Sprites (transparent 64x16 / 32x16 OAMs!) ---
    s142 = bytearray(bui_entries[142][2])
    b142_specs = [
        ("Equip.", oam32x16_pair(0)),
        ("Magia", oam32x16_pair(16)),
        ("Itens", oam32x16_pair(32)),
        ("Passivas", oam32x16_pair(48)),
        ("Técnicas", oam32x16_pair(64)),
        ("Dormir", oam32x16_pair(80)),
        ("Pausa", [[96, 97, 98, 99], [100, 101, 102, 103]]),
        ("Sair", [[104, 105, 106, 107], [108, 109, 110, 111]]),
    ]
    for label, rows in b142_specs:
        w = len(rows[0]) * 8
        bef = read_tile_grid(s142, rows)
        aft = [[0] * w for _ in range(16)]
        draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x1, x0=1, x1=w - 1, y0=1, y1=15, max_font_sz=13)
        write_tile_grid(s142, rows, aft)
        pairs_bui2.append((f"BUI142 {label}", bef, aft))
    repls[142] = bytes(s142)

    if preview_dir:
        save_before_after(os.path.join(preview_dir, "BUI_ui_part1.png"), pairs_bui1)
        save_before_after(os.path.join(preview_dir, "BUI_ui_part2.png"), pairs_bui2)
        # Generate EXACT hardware-simulated tilemap previews using patched s98 (with H/V flips!)
        s98_sim = bytearray(bui_entries[98][2])
        for off, val in s98_patches.items():
            struct.pack_into("<H", s98_sim, off, val)
        _save_sim_sheet(
            os.path.join(preview_dir, "sim_BUI88_AI_Setup.png"),
            repls[88],
            s98_sim,
            [
                ("Auto", 0x446C, 12, 2),
                ("Manual", 0x449C, 12, 2),
                ("Ataque", 0x44DE, 9, 2),
                ("Cura", 0x4514, 9, 2),
                ("Apoio", 0x454A, 9, 2),
                ("Audaz", 0x456E, 9, 3),
                ("Normal (orig)", 0x45A4, 9, 3),
                ("Cautela", 0x45DA, 9, 3),
                ("Magia", 0x4610, 9, 2),
                ("Técnicas", 0x4646, 9, 2),
                ("Físico", 0x467C, 9, 2),
                ("Ajuste IA (Y)", 0x46B2, 11, 3),
            ],
        )
        _save_sim_sheet(
            os.path.join(preview_dir, "sim_BUI89_AI_Labels.png"),
            repls[89],
            s98_sim,
            [
                ("Tipo IA (L)", 0x43A0, 8, 2),
                ("Tipo IA (D)", 0x43C0, 8, 2),
                ("Papel (L)", 0x43E0, 5, 2),
                ("Papel (D)", 0x43F4, 5, 2),
                ("Estilo (L)", 0x4408, 5, 3),
                ("Estilo (D)", 0x4426, 5, 3),
                ("Foco (L)", 0x4444, 5, 2),
                ("Foco (D)", 0x4458, 5, 2),
            ],
        )
        _save_sim_sheet(
            os.path.join(preview_dir, "sim_BUI119_Battle_Cmds.png"),
            repls[119],
            s98_sim,
            [
                ("Voltar", 0x1AD8, 8, 2),
                ("Atirar", 0x1AF8, 8, 2),
                ("Auto (orig)", 0x1B18, 8, 2),
                ("Esperar", 0x1B38, 8, 2),
                ("Itens", 0x1B58, 8, 2),
                ("Técnicas (D)", 0x1B78, 8, 2),
                ("Magia (D)", 0x1B98, 8, 2),
                ("Atacar", 0x1BB8, 8, 2),
                ("Fugir", 0x1BD8, 8, 2),
                ("Equipar", 0x1BF8, 8, 2),
                ("Magia (L)", 0x1C18, 8, 2),
                ("Passivas", 0x1C38, 8, 2),
                ("Técnicas (L)", 0x1C58, 8, 2),
                ("Descartar", 0x1CB8, 8, 2),
                ("Avançar", 0x1CD8, 8, 2),
                ("Recuar", 0x1CF8, 8, 2),
                ("Afinidade", 0x1D18, 8, 2),
                ("Ajuste IA", 0x1D78, 8, 2),
                ("Simples", 0x1D98, 8, 2),
                ("Detalhado", 0x1DB8, 8, 2),
            ],
        )
        _save_sim_sheet(
            os.path.join(preview_dir, "sim_BUI134_Equip_Bar.png"),
            repls[134],
            s98_sim,
            [
                ("Voltar", 0x1978, 8, 2),
                ("Usar", 0x1998, 8, 2),
                ("Descartar", 0x19B8, 8, 2),
                ("Equipar", 0x19D8, 8, 2),
                ("Limpar", 0x1A38, 8, 2),
                ("Simples", 0x1A58, 8, 2),
                ("Detalhado", 0x1A98, 8, 2),
            ],
        )
        _save_sim_sheet(
            os.path.join(preview_dir, "sim_BUI110_YesNo.png"),
            repls[110],
            s98_sim,
            [
                ("Sim (Yellow L)", 0x1DD8, 8, 3),
                ("Sim (Dark)", 0x1E08, 8, 3),
                ("Não (Pink L)", 0x1E38, 8, 3),
                ("Não (Dark)", 0x1E68, 8, 3),
                ("Equipar (Yellow L)", 0x1E98, 8, 3),
                ("Equipar (Dark)", 0x1EC8, 8, 3),
            ],
        )
        _save_sim_sheet(
            os.path.join(preview_dir, "sim_BUI122_YesNoCancel.png"),
            repls[122],
            s98_sim,
            [
                ("Sim (Dark)", 0x1FA8, 8, 3),
                ("Não (Light)", 0x1FD8, 8, 3),
                ("Cancelar (Light)", 0x2038, 8, 3),
            ],
        )

    return repls, s98_patches


if __name__ == "__main__":
    import ndspy.rom
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from arc_tools import parse_arc

    rom = ndspy.rom.NintendoDSRom.fromFile("Glory of Heracles (USA).nds")
    arm9 = bytearray(rom.arm9)
    pdir = "assets/translated/ui"
    patch_arm9_ui_graphics(arm9, preview_dir=pdir)
    _, ee = parse_arc(bytes(rom.getFileByName("data/flash/EOS_DATA.arc")), 0x20)
    eos_r = patch_eos_ui_graphics(ee, preview_dir=pdir)
    _, be = parse_arc(bytes(rom.getFileByName("data/bui/BUI_DATA.arc")), 0x28)
    bui_r, s98_p = patch_bui_ui_graphics(be, preview_dir=pdir)
    print(f"Patched ARM9 + {len(eos_r)} EOS + {len(bui_r)} BUI graphic subfiles ({len(s98_p)} s98 tilemap entries) -> {pdir}/")
