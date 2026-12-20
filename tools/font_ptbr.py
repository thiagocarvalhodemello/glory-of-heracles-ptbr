"""PT-BR character encoding table and ARM9 8x12 font patcher for Glory of Heracles (USA)."""
import struct

FONT_FILE_OFFSET = 0x0f35ac  # RAM 0x020f35ac

# Mapping from Unicode PT-BR characters to single-byte codes in 0xA0..0xDF
# Existing slots in 0x20f35ac + 4 empty slots (0xB9..0xBC) for Ã, Õ, ã, õ.
PTBR_CHAR_TO_BYTE = {
    "Â": 0xA1,
    "À": 0xA2,
    "Á": 0xA3,
    "Ê": 0xA5,
    "É": 0xA7,
    "Í": 0xAB,
    "Ô": 0xAD,
    "Ó": 0xAF,
    "Ú": 0xB3,
    "Ç": 0xB4,
    "º": 0xB7,
    "ª": 0xB8,
    "Ã": 0xB9,
    "Õ": 0xBA,
    "ã": 0xBB,
    "õ": 0xBC,
    "â": 0xC1,
    "à": 0xC2,
    "á": 0xC3,
    "ê": 0xC5,
    "é": 0xC7,
    "í": 0xCB,
    "ô": 0xCD,
    "ó": 0xCF,
    "ú": 0xD3,
    "ç": 0xD4,
}

BYTE_TO_PTBR_CHAR = {v: k for k, v in PTBR_CHAR_TO_BYTE.items()}

# 5x12 pixel patterns (rows 0..11, 5 bits wide) for the 4 new glyphs,
# matching the exact baseline and cap-height of 0xA3 (Á), 0xAF (Ó), 0xC3 (á), 0xCF (ó).
NEW_GLYPHS_8X12 = {
    0xB9: [  # Ã
        ".#.#.",
        "#.#..",
        ".....",
        ".###.",
        "#...#",
        "#...#",
        "#...#",
        "#####",
        "#...#",
        "#...#",
        ".....",
        ".....",
    ],
    0xBA: [  # Õ
        ".#.#.",
        "#.#..",
        ".....",
        ".###.",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
        ".....",
    ],
    0xBB: [  # ã
        ".....",
        ".#.#.",
        "#.#..",
        ".....",
        ".###.",
        "....#",
        ".####",
        "#...#",
        "#...#",
        ".####",
        ".....",
        ".....",
    ],
    0xBC: [  # õ
        ".....",
        ".#.#.",
        "#.#..",
        ".....",
        ".###.",
        "#...#",
        "#...#",
        "#...#",
        "#...#",
        ".###.",
        ".....",
        ".....",
    ],
}


def pattern_to_glyph_bytes(rows: list[str]) -> bytes:
    """Convert 12 rows of '.'/'#' (up to 8 cols) into 64-byte 4bpp ARM9 glyph."""
    words = []
    for r in range(12):
        line = rows[r] if r < len(rows) else ""
        w = 0
        for x, ch in enumerate(line[:8]):
            if ch == "#":
                w |= 0xF << (x * 4)
        words.append(w)
    # 12 uint32 rows + 4 uint32 zero padding = 64 bytes
    return struct.pack("<16I", *words, 0, 0, 0, 0)


def patch_arm9_font(arm9_bytes: bytearray) -> bytearray:
    """Patch ARM9 bytearray in-place with the 4 new PT-BR glyphs (Ã, Õ, ã, õ)."""
    for code, rows in NEW_GLYPHS_8X12.items():
        gbytes = pattern_to_glyph_bytes(rows)
        off = FONT_FILE_OFFSET + code * 64
        arm9_bytes[off : off + 64] = gbytes
    return arm9_bytes


def encode_ptbr_string(text: str) -> bytes:
    """Encode a Python str (with PT-BR accents and preserved \\xNN escapes) to game bytes."""
    out = bytearray()
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        # Preserve raw hex escape <BYTE:XX> if present (for Shift-JIS symbols like \x81\x5c)
        if text.startswith("<B:", i) and i + 6 <= n and text[i + 5] == ">":
            out.append(int(text[i + 3 : i + 5], 16))
            i += 6
            continue
        if ch in PTBR_CHAR_TO_BYTE:
            out.append(PTBR_CHAR_TO_BYTE[ch])
        elif ord(ch) < 0x80:
            out.append(ord(ch))
        else:
            # Fallback: try cp1252/ascii replacement for curly quotes/dashes
            repl = {"“": '"', "”": '"', "‘": "'", "’": "'", "—": "-", "–": "-", "…": "..."}
            if ch in repl:
                out.extend(repl[ch].encode("ascii"))
            else:
                raise ValueError(f"Unsupported character {ch!r} (U+{ord(ch):04X}) in: {text!r}")
        i += 1
    return bytes(out)


def decode_game_bytes(raw: bytes) -> str:
    """Decode raw game bytes into readable str, preserving Shift-JIS/high bytes as <B:XX>."""
    out = []
    i = 0
    n = len(raw)
    while i < n:
        b = raw[i]
        if 0x20 <= b < 0x7F or b in (0x0A, 0x0D, 0x09):
            out.append(chr(b))
            i += 1
        elif b in BYTE_TO_PTBR_CHAR:
            out.append(BYTE_TO_PTBR_CHAR[b])
            i += 1
        else:
            out.append(f"<B:{b:02X}>")
            i += 1
    return "".join(out)


if __name__ == "__main__":
    import ndspy.rom
    rom = ndspy.rom.NintendoDSRom.fromFile("Glory of Heracles (USA).nds")
    arm9 = bytearray(rom.arm9)
    patch_arm9_font(arm9)
    print("Patched ARM9 font successfully. Verifying round-trip:")
    sample = "Heracles: ação, coração, bênção, órgãos, ímã, Pão, ÃÕãõ!"
    enc = encode_ptbr_string(sample)
    dec = decode_game_bytes(enc)
    assert dec == sample, f"Mismatch: {dec!r} != {sample!r}"
    print("Round-trip OK:", dec)
