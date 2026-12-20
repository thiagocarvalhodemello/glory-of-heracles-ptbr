"""Patch all English UI graphic sheets across ARM9, EOS_DATA.arc, and BUI_DATA.arc into PT-BR.

Preserves exact binary sizes, tile dimensions, 4bpp nibble palette indices, and original
button borders/gradients. Generates before/after preview PNGs in assets/translated/ui/.
"""
import os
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

    # Use clean binary threshold so 4bpp pixel art stays sharp (no blurry halo)
    fg = set()
    for py in range(y0, y1):
        for px in range(x0, x1):
            if mpx[px, py] >= 120:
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
def patch_bui_ui_graphics(bui_entries: list[tuple[int, int, bytes]], preview_dir: str | None = None) -> dict[int, bytes]:
    repls: dict[int, bytes] = {}
    pairs_bui1 = []
    pairs_bui2 = []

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

    # --- BUI[88]: AI Setup buttons ---
    s88 = bytearray(bui_entries[88][2])
    blank_88_dark = read_tile_grid(s88, [[26], [34]])
    b88_2row = [
        ("Ataque", list(range(27, 34)), list(range(35, 42))),
        ("Cura", list(range(44, 50)), list(range(51, 57))),
        ("Apoio", list(range(59, 66)), list(range(67, 74))),
        ("Magia", [126, 127, 128, 129], [131, 132, 133, 134]),
        ("Técnicas", [136, 137, 138, 139, 140], [141, 142, 143, 144, 145]),
        ("Físico", [146, 147, 148, 149, 150], [151, 152, 153, 154, 155]),
    ]
    for label, top_t, bot_t in b88_2row:
        rows = [top_t, bot_t]
        bef = read_tile_grid(s88, rows)
        aft = [[blank_88_dark[y][4] for _ in range(len(top_t) * 8)] for y in range(16)]
        draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x3, x0=0, x1=len(top_t) * 8, y0=1, y1=15, max_font_sz=12)
        write_tile_grid(s88, rows, aft)
        pairs_bui1.append((f"BUI88 {label}", bef, aft))
    # Clear trailing 'y' bottom tile 57 of Recovery to blank dark bottom
    g57 = [[blank_88_dark[8 + y][4] for _ in range(8)] for y in range(8)]
    write_tile_grid(s88, [[57]], g57)
    for label, t_top, t_mid, t_bot, blank_mid_t, y0, y1 in [
        ("Audaz", [75, 76, 77, 78, 79], [81, 82, 83, 84, 85, 86, 87], [89, 90, 91, 92, 93, 94, 95], 80, 6, 18),
        ("Cautela", [109, 110, 111], [112, 113, 114, 115, 116, 117, 118], [120, 121, 122, 123, 124], 119, 6, 18),
        ("Ajuste IA", list(range(157, 163)), list(range(165, 171)), list(range(172, 178)), 164, 6, 18),
    ]:
        bmid = read_tile_grid(s88, [[blank_mid_t]])
        bef = read_tile_grid(s88, [t_mid])
        aft = [[bmid[y][4] for _ in range(len(t_mid) * 8)] for y in range(8)]
        draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x3, x0=0, x1=len(t_mid) * 8, y0=0, y1=8, max_font_sz=9)
        write_tile_grid(s88, [t_mid], aft)
        for tt in t_top:
            g = read_tile_grid(s88, [[tt]])
            wipe_from_col(g, sample_x=0, x0=0, x1=8, y0=6, y1=8)
            write_tile_grid(s88, [[tt]], g)
        for tb in t_bot:
            g = read_tile_grid(s88, [[tb]])
            wipe_from_col(g, sample_x=0, x0=0, x1=8, y0=0, y1=2)
            write_tile_grid(s88, [[tb]], g)
        pairs_bui1.append((f"BUI88 {label}", bef, aft))
    repls[88] = bytes(s88)

    # --- BUI[89]: AI headers (AI Type, Style, Focus — safe standalone tile groups; Role shares 'le' with Style) ---
    s89 = bytearray(bui_entries[89][2])
    b89_specs = [
        ("Tipo IA", [2, 3, 4, 5, 6, 7], [15, 16, 17, 18, 19, 20], 0xE, 0xD),
        ("Tipo IA", [9, 10, 11, 12, 13, 14], [21, 22, 23, 24, 25, 26], 0xF, 0x4),
        ("Estilo", [41, 42, 43, 44, 45], None, 0xE, 0xD),
        ("Estilo", [46, 47, 48, 49, 50], None, 0xF, 0x4),
        ("Foco", [54, 55, 56], [64, 65, 66], 0xE, 0xD),
        ("Foco", [59, 60, 61, 62], [67, 68, 69, 70], 0xF, 0x4),
    ]
    for label, top_t, bot_t, fill_i, bg_i in b89_specs:
        if bot_t is not None:
            rows = [top_t, bot_t]
            bef = read_tile_grid(s89, rows)
            aft = [[bg_i] * (len(top_t) * 8) for _ in range(16)]
            draw_text_on_grid(aft, label, fill_idx=fill_i, outline_idx=None, x0=0, x1=len(top_t) * 8, y0=1, y1=13, max_font_sz=11)
            write_tile_grid(s89, rows, aft)
        else:
            rows = [top_t]
            bef = read_tile_grid(s89, rows)
            aft = [[bg_i] * (len(top_t) * 8) for _ in range(8)]
            draw_text_on_grid(aft, label, fill_idx=fill_i, outline_idx=None, x0=0, x1=len(top_t) * 8, y0=0, y1=8, max_font_sz=9)
            write_tile_grid(s89, rows, aft)
        pairs_bui1.append((f"BUI89 {label}", bef, aft))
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

    # --- BUI[110]: Yes (light/dark), No (light/dark), Equipment (light/dark) ---
    s110 = bytearray(bui_entries[110][2])
    b110_specs = [
        ("Sim", [6, 7, 8, 9, 10, 11], 0x6, 0xF, 6),
        ("Sim", [23, 24, 25, 26, 27, 28], 0x6, 0xE, 23),
        ("Não", [39, 40, 41, 42, 43], 0x6, 0xE, 39),
        ("Não", [50, 51, 52, 53, 54], 0x6, 0xE, 50),
        ("Equipar", [64, 65, 66, 67, 68, 69], 0x6, 0xF, 6),
        ("Equipar", [82, 83, 84, 85, 86, 87], 0x6, 0xE, 23),
    ]
    for label, mid_t, fi, oi, bg_t in b110_specs:
        bg_c = read_tile_grid(s110, [[bg_t]])[4][4]
        bef = read_tile_grid(s110, [mid_t])
        aft = [[bg_c] * (len(mid_t) * 8) for _ in range(8)]
        draw_text_on_grid(aft, label, fill_idx=fi, outline_idx=oi, x0=0, x1=len(mid_t) * 8, y0=0, y1=8, max_font_sz=9)
        write_tile_grid(s110, [mid_t], aft)
        pairs_bui1.append((f"BUI110 {label}", bef, aft))
    # Clear overhang strokes in BUI[110] top/bot cap tiles
    for tid in [2, 3, 12, 13, 18, 19, 20, 29, 30, 55, 56, 57, 58, 71, 72, 73, 74, 89, 90, 91, 92]:
        g = read_tile_grid(s110, [[tid]])
        for y in (0, 1, 6, 7):
            for x in range(8):
                if g[y][x] in (0x6, 0xE, 0xF) and y in (0, 7):
                    g[y][x] = g[3][x]
        write_tile_grid(s110, [[tid]], g)
    repls[110] = bytes(s110)

    # --- BUI[122]: Yes (dark), No (light), Cancel (light) ---
    s122 = bytearray(bui_entries[122][2])
    for label, mid_t, fi, oi, bg_t in [
        ("Sim", [7, 8, 9, 10, 11, 12], 0x6, 0xE, 7),
        ("Não", [23, 24, 25, 26, 27], 0x6, 0xE, 23),
        ("Cancelar", [35, 36, 37, 38, 39, 40], 0x6, 0xE, 35),
    ]:
        bg_c = read_tile_grid(s122, [[bg_t]])[4][4]
        bef = read_tile_grid(s122, [mid_t])
        aft = [[bg_c] * (len(mid_t) * 8) for _ in range(8)]
        draw_text_on_grid(aft, label, fill_idx=fi, outline_idx=oi, x0=0, x1=len(mid_t) * 8, y0=0, y1=8, max_font_sz=9)
        write_tile_grid(s122, [mid_t], aft)
        pairs_bui1.append((f"BUI122 {label}", bef, aft))
    repls[122] = bytes(s122)

    # --- BUI[119]: ALL Battle & Setup Command Buttons (286 tiles!) ---
    s119 = bytearray(bui_entries[119][2])
    # Sample clean background columns from blank left tiles:
    # Dark button: tile 17 (top), tile 24 (bot)
    # Light button: tile 32 (top), tile 39 (bot) -> col 4 is clean interior!
    bg119_dark = read_tile_grid(s119, [[17], [24]])
    bg119_light = read_tile_grid(s119, [[33], [40]])

    # Back (1..8 top, 9..16 bot)
    r_b119 = [list(range(1, 9)), list(range(9, 17))]
    bef = read_tile_grid(s119, r_b119)
    aft = [row[:] for row in bef]
    wipe_from_col(aft, sample_x=11, x0=12, x1=54, y0=1, y1=15)
    draw_text_on_grid(aft, "Voltar", fill_idx=0xF, outline_idx=0x3, x0=11, x1=56, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(s119, r_b119, aft)
    pairs_bui2.append(("BUI119 Voltar", bef, aft))

    # Every 2-row button in BUI[119] (exact tile indices verified against grid_BUI_119.png!)
    b119_specs = [
        # (label, top_tiles, bot_tiles, bg_template, keep_edge_caps)
        ("Atirar", list(range(18, 24)), list(range(25, 31)), bg119_dark, False),
        ("Esperar", list(range(46, 50)), list(range(50, 54)), bg119_light, False),
        ("Itens", list(range(56, 61)), list(range(62, 67)), bg119_dark, False),
        ("Técnicas", list(range(68, 72)), list(range(73, 77)), bg119_dark, False),
        ("Magia", list(range(78, 83)), list(range(84, 89)), bg119_dark, False),
        ("Atacar", list(range(89, 95)), list(range(95, 101)), bg119_dark, False),
        ("Fugir", list(range(101, 106)), list(range(106, 111)), bg119_light, False),
        ("Equipar", list(range(112, 120)), list(range(120, 128)), bg119_light, True),
        ("Magia", list(range(129, 134)), list(range(135, 140)), bg119_light, False),
        ("Passivas", list(range(141, 147)), list(range(149, 155)), bg119_light, False),
        ("Técnicas", list(range(157, 161)), list(range(163, 167)), bg119_light, False),
        ("Descartar", list(range(178, 184)), list(range(184, 190)), bg119_dark, False),
        ("Avançar", list(range(190, 197)), list(range(197, 204)), bg119_light, False),
        ("Recuar", list(range(204, 210)), list(range(210, 216)), bg119_light, False),
        ("Afinidade", list(range(216, 221)), list(range(222, 227)), bg119_light, False),
        ("Ajuste IA", list(range(242, 248)), list(range(250, 256)), bg119_light, False),
        ("Simples", list(range(258, 263)), list(range(266, 271)), bg119_dark, False),
        ("Detalhado", list(range(273, 279)), list(range(280, 286)), bg119_light, False),
    ]
    for label, top_t, bot_t, bg_t, keep_caps in b119_specs:
        rows = [top_t, bot_t]
        bef = read_tile_grid(s119, rows)
        if keep_caps:
            aft = [row[:] for row in bef]
            for y in range(16):
                for x in range(4, len(top_t) * 8 - 4):
                    aft[y][x] = bg_t[y][4]
            draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x3, x0=4, x1=len(top_t) * 8 - 4, y0=1, y1=15, max_font_sz=12)
        else:
            aft = [[bg_t[y][4] for _ in range(len(top_t) * 8)] for y in range(16)]
            draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x3, x0=0, x1=len(top_t) * 8, y0=1, y1=15, max_font_sz=12)
        write_tile_grid(s119, rows, aft)
        pairs_bui2.append((f"BUI119 {label}", bef, aft))
    # Clear trailing unused overhang tiles (221 of Affinity, 263 of Simple)
    for tid, bg_src in [(221, bg119_light), (263, bg119_dark)]:
        g = [[bg_src[y][4] for _ in range(8)] for y in range(8)]
        write_tile_grid(s119, [[tid]], g)
    repls[119] = bytes(s119)

    # --- BUI[134]: Item/Equip Menu Buttons (117 tiles) ---
    s134 = bytearray(bui_entries[134][2])
    bg134_dark = read_tile_grid(s134, [[18], [25]])
    bg134_light = read_tile_grid(s134, [[87], [94]])
    # Back (1..8 top, 9..16 bot)
    r_b134 = [list(range(1, 9)), list(range(9, 17))]
    bef = read_tile_grid(s134, r_b134)
    aft = [row[:] for row in bef]
    wipe_from_col(aft, sample_x=11, x0=12, x1=54, y0=1, y1=15)
    draw_text_on_grid(aft, "Voltar", fill_idx=0xF, outline_idx=0x3, x0=11, x1=56, y0=1, y1=15, max_font_sz=13)
    write_tile_grid(s134, r_b134, aft)
    pairs_bui2.append(("BUI134 Voltar", bef, aft))

    b134_specs = [
        ("Usar", [19, 20, 21, 22], [26, 27, 28, 29], bg134_dark),
        ("Descartar", list(range(31, 37)), list(range(37, 43)), bg134_dark),
        ("Equipar", list(range(44, 51)), list(range(52, 59)), bg134_dark),
        ("Limpar", list(range(76, 80)), list(range(82, 86)), bg134_dark),
        ("Simples", list(range(88, 93)), list(range(95, 100)), bg134_dark),
        ("Detalhado", list(range(104, 110)), list(range(111, 117)), bg134_light),
    ]
    for label, top_t, bot_t, bg_t in b134_specs:
        rows = [top_t, bot_t]
        bef = read_tile_grid(s134, rows)
        aft = [[bg_t[y][4] for _ in range(len(top_t) * 8)] for y in range(16)]
        draw_text_on_grid(aft, label, fill_idx=0xF, outline_idx=0x3, x0=0, x1=len(top_t) * 8, y0=1, y1=15, max_font_sz=12)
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

    return repls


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
    bui_r = patch_bui_ui_graphics(be, preview_dir=pdir)
    print(f"Patched ARM9 + {len(eos_r)} EOS graphic subfiles + {len(bui_r)} BUI graphic subfiles -> {pdir}/")
