"""Extract all translatable texts from Glory of Heracles (USA).nds into translations/*.tsv."""
import os
import struct
import ndspy.rom
from font_ptbr import decode_game_bytes

ROM_PATH = "Glory of Heracles (USA).nds"
OUT_DIR = "translations"


def escape_tsv(s: str) -> str:
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\r", "\\r").replace("\n", "\\n")


def write_tsv(path: str, rows: list[tuple[str, str, str, str]]):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("id\tcontext\tmax_bytes\toriginal\ttranslation\n")
        for rid, ctx, maxb, orig in rows:
            f.write(f"{rid}\t{ctx}\t{maxb}\t{escape_tsv(orig)}\t\n")
    print(f"Wrote {len(rows):5d} rows -> {path}")


def extract_scedic(rom):
    d = bytes(rom.getFileByName("data/scripts/SCEDIC.eng"))
    cnt = struct.unpack_from("<I", d, 0)[0]
    offs = struct.unpack_from(f"<{cnt}I", d, 4)
    rows = []
    for i, o in enumerate(offs):
        end = d.find(b"\x00", o)
        raw = d[o:end]
        if raw:
            rows.append((str(i), "SCEDIC", "", decode_game_bytes(raw)))
    write_tsv(os.path.join(OUT_DIR, "scedic.tsv"), rows)


def extract_itemdata(rom):
    d = bytes(rom.getFileByName("data/serene/itemdata.eng"))
    cnt, sz = struct.unpack_from("<II", d, 0)
    offs = struct.unpack_from(f"<{cnt * 2}H", d, 8)
    base = 8 + cnt * 4
    rows = []
    for i in range(cnt):
        for kind, slot in [("name", 0), ("desc", 1)]:
            o = base + offs[i * 2 + slot]
            end = d.find(b"\x00", o)
            raw = d[o:end]
            if raw:
                rows.append((f"{i}.{slot}", f"item_{kind}", "", decode_game_bytes(raw)))
    write_tsv(os.path.join(OUT_DIR, "itemdata.tsv"), rows)


def extract_table11(rom, rom_path: str, out_name: str, ctx_prefix: str):
    d = bytes(rom.getFileByName(rom_path))
    cnt = struct.unpack_from("<I", d, 0)[0]
    offs = struct.unpack_from(f"<{cnt * 11}I", d, 4)
    rows = []
    for i in range(cnt):
        for s in range(11):
            o = offs[i * 11 + s]
            end = d.find(b"\x00", o)
            raw = d[o:end]
            if raw:
                rows.append((f"{i}.{s}", f"{ctx_prefix}_s{s}", "", decode_game_bytes(raw)))
    write_tsv(os.path.join(OUT_DIR, out_name), rows)


def extract_monsdata(rom):
    d = bytes(rom.getFileByName("data/serene/monsdata_e.bin"))
    cnt = struct.unpack_from("<I", d, 0)[0]
    # Stride is 316 bytes; name starts at offset 4 + i*316 + 296 (0x12c for i=0)
    rows = []
    for i in range(cnt):
        off = 4 + i * 316 + 296
        if off >= len(d):
            break
        avail = min(20, len(d) - off)
        chunk = d[off : off + avail]
        end = chunk.find(b"\x00")
        raw = chunk[:end] if end != -1 else chunk
        if raw:
            rows.append((str(i), f"mon@{off:#x}", str(avail - 1), decode_game_bytes(raw)))
    write_tsv(os.path.join(OUT_DIR, "monsdata.tsv"), rows)


def extract_arm9_locations(rom):
    arm9 = bytes(rom.arm9)
    start = 0xF76BC
    stride = 36
    rows = []
    i = 0
    off = start
    while off < 0xF9D68:
        chunk = arm9[off : off + 32]
        end = chunk.find(b"\x00")
        raw = chunk[:end] if end != -1 else chunk
        if raw and all(32 <= b < 127 for b in raw):
            rows.append((str(i), f"loc@{off:#x}", "31", decode_game_bytes(raw)))
        i += 1
        off += stride
    write_tsv(os.path.join(OUT_DIR, "arm9_locations.tsv"), rows)


def is_translatable_arm9_string(off: int, s: str) -> bool:
    if len(s) < 2:
        return False
    # Exclude file paths, SDK tags, debug labels
    if s.startswith(("data/", "/data/", "[SDK", "UI ", "BUI ", "NAME_ET", "EFTW", "SVLD", "BTL_RES", "SELECT", "TOUCH", "GX_")):
        return False
    if any(ext in s for ext in (".arc", ".bin", ".eng", ".dat", ".tex", ".cgx", ".cgb", ".LOB", ".LFO", ".sdat", ".mods", ".grd", ".chp", ".pal", ".wmp", ".loa")):
        return False
    # Exclude known debug/engine strings
    debug_exact = {
        "LFTX", "LOBJ", "LOBJ_CG", "GROUND", "BATTLE_TXT", "EffectRecipe", "SCENE IDXS",
        "MGC UI BG SCR", "UIsystem BG2 DATA TEMP", "SHOP CHG FORMATION", "SHOP BG DATA TEMP",
        "NAME BG SCREEN", "CPD BG SCREEN", "ROLL BG SCREEN", "MINIMAP", "MMAP_SCR", "MMAP_CG",
        "MAPDATA BUF", "WMAP WORK", "MAP_PRE", "MAP_AFTER", "SCEN_START", "SCEN_END",
        "PAPET_TEST", "TOWN_CAMP", "SHIP_ARRIVAL", "MAPOBJ:MOVE", "Field Map Viewer",
        "MAP VIEW     REV.4.4", "MAP #000        NEXT / PREV", "LIGHT   #0 ---  #1 ---",
        "        #2 ---  #3 ---", "STYLE   POLYGON / WIREFRAME", "TIME      DAY / TWI / NIGHT",
        "COLLISION DISP.   ON / OFF", "LOAD-TEST", "MovieLib", "TOUCHUI", "TITTLE",
        "CGBBIN", "CGB", "FILLBKU", "COPYBKU", "PreLoadFlags", "HG-FONT TABLE",
        "HG-FONT", "FONT8x12", "BALOON", "LfoRam", "LfoTRB", "LfoTex", "LfoPAL",
        "LFO ASYNCTRS", "LFO TEX ON RAM", "EpoTEX", "EpoPAL", "EPO TEX&PAL", "EPO_TEX",
        "UPDOWN_BTN", "FLAME_RESET", "MANA_ATR", "MONSTER GROUP", "WMP EVENTS",
        "CHIP WMP_TEXTURE", "MAP BUFFER", "CHIP BUF", "SLIDE BUFFER", "GROUND TEXTURE",
        "TEXTURE BUFFER", "PARTS-LIST", "VERTEX", "TEXTURE-TMP", "GROUND MAP",
        "MAP STRUCTURE", "LEGO LIST", "MAP PARTS", "MAP TEXTURE", "UNDEFINED",
        "Map Objects", "Script Bank #", "** NO CHR **", "CHG_POS", "USE_ITEM",
        "TOSS_ITEM", "THROW_ITEM", "CAMERA DATA", "BOX DATA", "POINT DATA",
        "MINIMAP CG", "MINIMAP SC", "MINIMAP PAL", "NUI TUTORIAL1", "NUI TUTORIAL2",
        "SLIDE BUFFER", "Debug", "DEBUG", "NoFog", "FogOn", "Collis", "DspAll",
        "POLYGON", "WIREFRAME", "    2 / 4 / 6 / 8 REGIONS", " 200/400/600/800  POLYGONS",
    }
    if s in debug_exact:
        return False
    # Must contain at least one letter and look like natural text (lowercase or spaces or known UI words)
    if not any(c.isalpha() for c in s):
        return False
    # Exclude pure uppercase identifiers with underscores
    if "_" in s and s.upper() == s:
        return False
    # Exclude 2-3 char uppercase non-words unless known UI
    if len(s) <= 4 and s.isupper() and s not in {"HP", "MP", "LV", "ATK", "DEF", "INT", "SPD", "EXP", "YES", "NO", "OK", "ON", "OFF", "ALL", "NEW", "DAY"}:
        return False
    # Most translatable strings in ARM9 are in 0x0ed200..0x136000 and have lowercase or spaces
    if off < 0x0ed000:
        return False
    if any(c.islower() for c in s) or " " in s or s in {"ATTACK", "MAGIC", "SKILL", "ESCAPE", "AWAIT", "AUTO", "Options", "AI Setup"}:
        return True
    return False


def extract_arm9_ptrs(rom):
    arm9 = bytes(rom.arm9)
    ram_base = rom.arm9RamAddress
    ram_end = ram_base + len(arm9)
    ptrs = {}
    for off in range(0, len(arm9) - 4, 4):
        val = struct.unpack_from("<I", arm9, off)[0]
        if ram_base <= val < ram_end:
            ptrs.setdefault(val - ram_base, []).append(off)

    rows = []
    for toff, ref_offs in sorted(ptrs.items()):
        b0 = arm9[toff]
        if not (32 <= b0 < 127 or b0 == 0x5C):
            continue
        end = arm9.find(b"\x00", toff, min(len(arm9), toff + 512))
        if end == -1 or end == toff:
            continue
        raw = arm9[toff:end]
        if not all(32 <= b < 127 or b in (0x0A, 0x0D, 0x09) for b in raw):
            continue
        s = raw.decode("ascii")
        if not is_translatable_arm9_string(toff, s):
            continue
        # Calculate max_bytes in-place (including trailing NUL padding up to next 4-byte aligned non-zero or pointer target)
        pad_end = end + 1
        while pad_end < len(arm9) and arm9[pad_end] == 0 and pad_end not in ptrs:
            pad_end += 1
        # Conservative: keep 4-byte alignment boundary if next item starts at 4-byte aligned
        max_b = max(len(raw), (pad_end - 1) - toff)
        refs_hex = ",".join(f"{r:#x}" for r in ref_offs)
        rows.append((f"{toff:#x}", f"refs={refs_hex}", str(max_b), s))
    write_tsv(os.path.join(OUT_DIR, "arm9_ptrs.tsv"), rows)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    extract_scedic(rom)
    extract_itemdata(rom)
    extract_table11(rom, "data/flash/DataDictionary.eng", "datadictionary.tsv", "dict")
    extract_table11(rom, "data/flash/staffroll.eng", "staffroll.tsv", "staff")
    extract_monsdata(rom)
    extract_arm9_locations(rom)
    extract_arm9_ptrs(rom)


if __name__ == "__main__":
    main()
