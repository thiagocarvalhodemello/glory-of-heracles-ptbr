"""Validate translated TSV files for completeness, control codes, encoding, and max_bytes."""
import re
import sys
from font_ptbr import encode_ptbr_string

CODE_RE = re.compile(r"\\([*@we]|ba|[sv][0-9a-fA-F]{4})|<B:[0-9A-F]{2}>")


def unescape_tsv(s: str) -> str:
    return s.replace("\\n", "\n").replace("\\r", "\r").replace("\\t", "\t").replace("\\\\", "\\")


def validate_file(path: str) -> tuple[int, int, list[str]]:
    lines = open(path, encoding="utf-8").read().splitlines()
    errors = []
    translated = 0
    total = len(lines) - 1
    for idx, line in enumerate(lines[1:], start=2):
        parts = line.split("\t")
        if len(parts) != 5:
            errors.append(f"Line {idx}: expected 5 tab-separated columns, got {len(parts)}")
            continue
        rid, ctx, maxb, orig_esc, trans_esc = parts
        if not trans_esc.strip() and orig_esc.strip():
            errors.append(f"Line {idx} (id={rid}): empty translation")
            continue
        if not orig_esc.strip() and trans_esc != orig_esc:
            errors.append(f"Line {idx} (id={rid}): whitespace-only original not preserved")
            continue
        translated += 1
        orig = unescape_tsv(orig_esc)
        trans = unescape_tsv(trans_esc)
        try:
            enc = encode_ptbr_string(trans)
        except ValueError as e:
            errors.append(f"Line {idx} (id={rid}): {e}")
            continue
        if maxb:
            mb = int(maxb)
            if len(enc) > mb:
                errors.append(f"Line {idx} (id={rid}): {len(enc)} bytes > max_bytes {mb}: {trans!r}")
        orig_codes = sorted(m.group(0) for m in CODE_RE.finditer(orig) if m.group(0) != "\\@")
        trans_codes = sorted(m.group(0) for m in CODE_RE.finditer(trans) if m.group(0) != "\\@")
        if orig_codes != trans_codes:
            errors.append(f"Line {idx} (id={rid}): control codes mismatch orig={orig_codes} vs trans={trans_codes}")
    return translated, total, errors


if __name__ == "__main__":
    for p in sys.argv[1:]:
        tr, tot, errs = validate_file(p)
        print(f"{p}: {tr}/{tot} translated, {len(errs)} errors")
        for e in errs[:15]:
            print("  ", e)
