"""Find all pointer-referenced ASCII strings in ARM9."""
import struct
import re
import ndspy.rom

ROM_PATH = "Glory of Heracles (USA).nds"

def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    arm9 = bytes(rom.arm9)
    ram_base = rom.arm9RamAddress
    ram_end = ram_base + len(arm9)

    # Collect all aligned uint32 values in arm9 that point into arm9
    ptrs = {}
    for off in range(0, len(arm9) - 4, 4):
        val = struct.unpack_from("<I", arm9, off)[0]
        if ram_base <= val < ram_end:
            ptrs.setdefault(val - ram_base, []).append(ram_base + off)

    # Check which pointer targets are null-terminated ASCII strings
    found = []
    for target_off, refs in sorted(ptrs.items()):
        # Must be preceded by NUL or non-printable? Actually just check if starts with printable ASCII
        if target_off >= len(arm9):
            continue
        b0 = arm9[target_off]
        if not (32 <= b0 < 127 or b0 == 0x5c):
            continue
        end = arm9.find(b"\x00", target_off, min(len(arm9), target_off + 512))
        if end == -1 or end == target_off:
            continue
        raw = arm9[target_off:end]
        # Must be mostly printable ASCII / backslash codes
        if all(32 <= b < 127 or b in (0x0a, 0x0d, 0x09) for b in raw):
            s = raw.decode("ascii")
            # Filter out obvious debug/file paths if we want, or keep all and group
            found.append((target_off, ram_base + target_off, refs, s))

    print(f"Total pointer-referenced ASCII strings in ARM9: {len(found)}")
    with open("build/arm9_strings.txt", "w", encoding="utf-8") as f:
        for toff, tram, refs, s in found:
            rstr = ",".join(hex(r) for r in refs[:3])
            if len(refs) > 3:
                rstr += f"(+{len(refs)-3})"
            f.write(f"{toff:#08x} ({tram:#010x}) <- [{rstr}]: {s!r}\n")

    # Also check fixed-width string tables like 0xf9000 (where location names are inline in structs)
    print("Saved to build/arm9_strings.txt")

if __name__ == "__main__":
    main()
