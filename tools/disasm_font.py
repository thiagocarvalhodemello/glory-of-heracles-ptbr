"""Disassemble ARM9 font loading, character decoding, glyph drawing, and VWF width logic."""
import struct
import ndspy.rom
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM

ROM_PATH = "Glory of Heracles (USA).nds"

def disasm_range(arm9, ram_base, start_addr, end_addr):
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    off = start_addr - ram_base
    code = arm9[off:end_addr - ram_base]
    for insn in md.disasm(code, start_addr):
        print(f"  {insn.address:#010x}: {insn.mnemonic:8s} {insn.op_str}")

def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    arm9 = bytes(rom.arm9)
    ram_base = rom.arm9RamAddress

    # 1. Disassemble 0x020a81e0..0x020a8a00
    print("=== Font Loader & Lookup (0x020a81e0..0x020a8a00) ===")
    disasm_range(arm9, ram_base, 0x020a81e0, 0x020a8a00)

    # 2. Find all BL calls to 0x020a82d8 (binary search)
    print("\n=== BL callers of 0x020a82d8 ===")
    for off in range(0, len(arm9) - 4, 4):
        w = struct.unpack_from("<I", arm9, off)[0]
        if (w & 0x0f000000) == 0x0b000000: # BL
            imm24 = w & 0xffffff
            if imm24 & 0x800000:
                imm24 -= 0x1000000
            pc = ram_base + off + 8
            target = pc + (imm24 << 2)
            if target == 0x020a82d8:
                print(f"  BL at {ram_base+off:#010x}")

    # 3. Find all literal pool references to 0x0215c02c or nearby (0x0215c02c..0x0215c280)
    print("\n=== Refs to font struct 0x0215c02c..0x0215c280 ===")
    for off in range(0, len(arm9) - 4, 4):
        v = struct.unpack_from("<I", arm9, off)[0]
        if 0x0215c02c <= v <= 0x0215c280:
            print(f"  {ram_base+off:#010x}: {v:#010x}")

if __name__ == "__main__":
    main()
