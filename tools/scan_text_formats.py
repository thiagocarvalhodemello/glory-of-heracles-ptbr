"""Inspect exact binary formats of UI_Mess.arc, DataDictionary.eng, staffroll.eng, monsdata_e.bin, recipe.arc, and ARM9 strings."""
import struct
import ndspy.rom

ROM_PATH = "Glory of Heracles (USA).nds"

def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)

    # 1. UI_Mess.arc
    d = bytes(rom.getFileByName("data/bui/UI_Mess.arc"))
    off0, sz0, _ = struct.unpack_from("<III", d, 0x20)
    sub = d[off0:off0+sz0]
    print(f"=== UI_Mess.arc sub0 ({len(sub)} bytes) ===")
    print("  first 16 uint16s:", [hex(x) for x in struct.unpack_from("<16H", sub, 0)])
    # Looks like uint16 offsets? Notice 0x0000 then 0x04a4!
    base = struct.unpack_from("<H", sub, 2)[0]
    cnt = base // 2
    print(f"  cnt={cnt}, base={base:#x}")
    for i in range(min(15, cnt)):
        o = struct.unpack_from("<H", sub, i*2)[0]
        if o == 0:
            print(f"    [{i}] (0 -> empty)")
            continue
        end = sub.find(b"\x00", o)
        print(f"    [{i}] {sub[o:end]!r}")

    # 2. DataDictionary.eng
    d = bytes(rom.getFileByName("data/flash/DataDictionary.eng"))
    cnt = struct.unpack_from("<I", d, 0)[0]
    offs = struct.unpack_from(f"<{cnt}I", d, 4)
    print(f"\n=== DataDictionary.eng (cnt={cnt}, first_off={offs[0]:#x}) ===")
    # 4 + 228*4 = 916, why is offs[0] = 0x2738 = 10040? 10040 - 4 = 10036! 10036 / 228 = 44.017? Wait: 4 + 228*44 = 10036!
    print("  offs[:10]:", [hex(x) for x in offs[:10]])
    for i in range(min(8, cnt)):
        o = offs[i]
        end = d.find(b"\x00", o)
        print(f"    [{i}] @{o:#x}: {d[o:end][:80]!r}")

    # 3. staffroll.eng
    d = bytes(rom.getFileByName("data/flash/staffroll.eng"))
    cnt = struct.unpack_from("<I", d, 0)[0]
    offs = struct.unpack_from(f"<{cnt}I", d, 4)
    print(f"\n=== staffroll.eng (cnt={cnt}, first_off={offs[0]:#x}) ===")
    for i in range(min(10, cnt)):
        o = offs[i]
        end = d.find(b"\x00", o)
        print(f"    [{i}] @{o:#x}: {d[o:end]!r}")

    # 4. monsdata_e.bin
    d = bytes(rom.getFileByName("data/serene/monsdata_e.bin"))
    cnt = struct.unpack_from("<I", d, 0)[0]
    rec_sz = (len(d) - 4) // cnt
    print(f"\n=== monsdata_e.bin (cnt={cnt}, rem={(len(d)-4)%cnt}, rec_sz={rec_sz}) ===")
    rec0 = d[4:4+rec_sz]
    # Find printable strings in rec0
    for i in range(3):
        rec = d[4 + i*rec_sz : 4 + (i+1)*rec_sz]
        # print last 64 bytes of rec
        print(f"  mon[{i}] tail64: {rec[-64:]!r}")

    # 5. recipe.arc
    d = bytes(rom.getFileByName("data/effect/recipe.arc"))
    hdr_sz, u1, cnt = struct.unpack_from("<IHH", d, 4)
    print(f"\n=== recipe.arc (cnt={cnt}) ===")
    for i in range(min(5, cnt)):
        off, sz, flag = struct.unpack_from("<III", d, 0x20 + i*12)
        print(f"  [{i}] off={off:#x} sz={sz} head={d[off:off+32]!r}")

if __name__ == "__main__":
    main()
