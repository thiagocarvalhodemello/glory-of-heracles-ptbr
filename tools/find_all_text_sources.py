"""Find all text sources across ARM9 and ROM files."""
import struct
import re
import ndspy.rom

ROM_PATH = "Glory of Heracles (USA).nds"

def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)

    # 1. monsdata_e.bin exact stride
    d = bytes(rom.getFileByName("data/serene/monsdata_e.bin"))
    cnt = struct.unpack_from("<I", d, 0)[0]
    p0 = d.find(b"Stratoserpent")
    p1 = d.find(b"Chimera Bird")
    p2 = d.find(b"Escargon")
    print(f"monsdata_e.bin: cnt={cnt}, p0={p0:#x}, p1={p1:#x}, p2={p2:#x}, stride={p1-p0}, p2-p1={p2-p1}")
    print(f"  expected end: {4 + cnt * (p1-p0)}, actual len: {len(d)}")

    # 2. DataDictionary.eng & staffroll.eng exact structure
    for p in ["data/flash/DataDictionary.eng", "data/flash/staffroll.eng"]:
        d = bytes(rom.getFileByName(p))
        cnt = struct.unpack_from("<I", d, 0)[0]
        first = struct.unpack_from("<I", d, 4)[0]
        print(f"{p}: cnt={cnt}, first_off={first:#x}, (first-4)/cnt={(first-4)/cnt}")
        # Print first non-empty string
        pos = first
        shown = 0
        while pos < len(d) and shown < 5:
            end = d.find(b"\x00", pos)
            if end == -1: break
            s = d[pos:end]
            if s:
                print(f"  @{pos:#x}: {s[:80]!r}")
                shown += 1
            pos = end + 1

    # 3. Check ARM9 for English text strings (e.g. New Game, Continue, Attack, Defend, Save, etc.)
    arm9 = bytes(rom.arm9)
    print("\n=== ARM9 string search ===")
    for kw in [b"New Game", b"Continue", b"Attack", b"Defend", b"Save", b"Load", b"Settings", b"Options", b"Equipment", b"Status", b"Heracles", b"HP", b"MP", b"Failed to"]:
        idx = arm9.find(kw)
        if idx != -1:
            # find null-terminated bounds
            s = idx
            while s > 0 and arm9[s-1] != 0 and (32 <= arm9[s-1] < 127 or arm9[s-1] in (0x5c, 0x40, 0x0a)):
                s -= 1
            e = arm9.find(b"\x00", idx)
            print(f"  {kw!r} @ {s:#x} (RAM {rom.arm9RamAddress+s:#x}): {arm9[s:e][:80]!r}")
        else:
            print(f"  {kw!r}: NOT FOUND")

if __name__ == "__main__":
    main()
