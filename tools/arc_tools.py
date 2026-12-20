"""AUID archive & 16-bit word-offset string table utilities for UI_Mess.arc, EOS_DATA.arc, and BUI_DATA.arc."""
import struct
from font_ptbr import decode_game_bytes, encode_ptbr_string


def parse_arc(data: bytes, tbl_off: int) -> tuple[bytes, list[tuple[int, int, bytes]]]:
    """Parse an AUID/space archive into (header_prefix, [(orig_off, orig_sz, sub_bytes), ...])."""
    hdr_sz = struct.unpack_from("<I", data, 4)[0]
    cnt = (hdr_sz - tbl_off) // 8
    entries = []
    for i in range(cnt):
        off, sz = struct.unpack_from("<II", data, tbl_off + i * 8)
        sub = data[off : off + sz] if (sz > 0 and off + sz <= len(data)) else b""
        entries.append((off, sz, sub))
    return data[:tbl_off], entries


def rebuild_arc(orig_data: bytes, tbl_off: int, replacements: dict[int, bytes]) -> bytes:
    """Rebuild an AUID/space archive replacing specific subfiles while preserving exact layout/alignment."""
    prefix, entries = parse_arc(orig_data, tbl_off)
    hdr_sz = struct.unpack_from("<I", orig_data, 4)[0]
    cnt = len(entries)

    # Check if any replaced subfile changed size; if not, patch in-place for minimal diff
    same_sizes = all(len(replacements[i]) == entries[i][1] for i in replacements)
    if same_sizes:
        out = bytearray(orig_data)
        for i, new_sub in replacements.items():
            off, sz, _ = entries[i]
            out[off : off + sz] = new_sub
        return bytes(out)

    # Otherwise, rebuild data area starting at hdr_sz, preserving 4-byte alignment
    # (and original exact padding between unchanged entries where possible)
    body = bytearray()
    new_table = []
    for i, (orig_off, orig_sz, orig_sub) in enumerate(entries):
        if orig_sz == 0 and i not in replacements:
            new_table.append((0, 0))
            continue
        sub = replacements.get(i, orig_sub)
        # Align each subfile start to 4 bytes (original archives align every subfile to 4 bytes)
        while (hdr_sz + len(body)) % 4 != 0:
            body.append(0)
        new_off = hdr_sz + len(body)
        body.extend(sub)
        new_table.append((new_off, len(sub)))

    # Pad final file length to 4 bytes if needed
    while (hdr_sz + len(body)) % 4 != 0:
        body.append(0)

    tbl_bytes = bytearray()
    for off, sz in new_table:
        tbl_bytes.extend(struct.pack("<II", off, sz))

    assert len(prefix) + len(tbl_bytes) == hdr_sz
    return prefix + bytes(tbl_bytes) + bytes(body)


def extract_word_table_strings(
    sub: bytes, ptr_indices: list[int], pool_start: int, pool_end: int
) -> list[tuple[int, int, str]]:
    """Extract [(ptr_u16_idx, byte_off, decoded_str), ...] from a word-offset (u16*2) table."""
    results = []
    for k in ptr_indices:
        w = struct.unpack_from("<H", sub, k * 2)[0]
        boff = w * 2
        if not (pool_start <= boff < pool_end):
            continue
        end = sub.find(b"\x00", boff, pool_end)
        if end == -1:
            end = pool_end
        raw = sub[boff:end]
        results.append((k, boff, decode_game_bytes(raw)))
    return results


def rebuild_word_table_subfile(
    orig_sub: bytes,
    ptr_indices: list[int],
    pool_start: int,
    pool_end: int,
    translations_by_ptr: dict[int, str],
    tail_header_u16_indices: list[int] = (),
    extra_nul: bool = False,
) -> bytes:
    """Rebuild a subfile whose strings are referenced by 16-bit word offsets (byte_off // 2).

    - Preserves bytes [0 : pool_start] except updating word pointers in ptr_indices and tail_header_u16_indices.
    - Deduplicates shared original offsets (if two ptr_indices pointed to the exact same original byte_off).
    - Rebuilds 2-byte-aligned NUL-terminated string pool starting at pool_start.
    - Appends original trailing bytes [pool_end :] and shifts tail_header_u16_indices accordingly.
    """
    hdr = bytearray(orig_sub[:pool_start])
    tail = orig_sub[pool_end:]

    # Group ptr_indices by their original byte offset, ordered by original byte offset
    orig_off_to_ptrs: dict[int, list[int]] = {}
    for k in ptr_indices:
        w = struct.unpack_from("<H", orig_sub, k * 2)[0]
        boff = w * 2
        if pool_start <= boff < pool_end:
            orig_off_to_ptrs.setdefault(boff, []).append(k)

    pool = bytearray()
    for orig_boff in sorted(orig_off_to_ptrs.keys()):
        ks = orig_off_to_ptrs[orig_boff]
        # Ensure 2-byte alignment
        if (pool_start + len(pool)) % 2 != 0:
            pool.append(0)
        new_boff = pool_start + len(pool)
        if new_boff // 2 > 0xFFFF:
            raise OverflowError(f"Word offset overflow at {new_boff:#x}!")

        # Pick translation from first ptr index in this group (or original raw bytes if not in map)
        rep_k = ks[0]
        if rep_k in translations_by_ptr:
            enc = encode_ptbr_string(translations_by_ptr[rep_k])
        else:
            end = orig_sub.find(b"\x00", orig_boff, pool_end)
            enc = orig_sub[orig_boff:end]

        pool.extend(enc)
        pool.extend(b"\x00\x00" if extra_nul else b"\x00")
        # Pad to 2-byte alignment
        if (pool_start + len(pool)) % 2 != 0:
            pool.append(0)

        for k in ks:
            struct.pack_into("<H", hdr, k * 2, new_boff // 2)

    new_pool_end = pool_start + len(pool)
    delta_bytes = new_pool_end - pool_end
    assert delta_bytes % 2 == 0
    delta_words = delta_bytes // 2

    for tk in tail_header_u16_indices:
        old_w = struct.unpack_from("<H", hdr, tk * 2)[0]
        new_w = old_w + delta_words
        if not (0 <= new_w <= 0xFFFF):
            raise OverflowError(f"Tail header u16[{tk}] overflow: {new_w:#x}")
        struct.pack_into("<H", hdr, tk * 2, new_w)

    return bytes(hdr) + bytes(pool) + tail


def find_tutorial_ptr_indices(sub: bytes, pool_start: int, pool_end: int) -> list[int]:
    """Find all u16 word-offset indices preceded by opcode 0x1100 in a BUI tutorial bytecode subfile."""
    ptrs = []
    for off in range(2, pool_start, 2):
        op = struct.unpack_from("<H", sub, off - 2)[0]
        if op == 0x1100:
            w = struct.unpack_from("<H", sub, off)[0]
            if pool_start <= w * 2 < pool_end:
                ptrs.append(off // 2)
    return ptrs
