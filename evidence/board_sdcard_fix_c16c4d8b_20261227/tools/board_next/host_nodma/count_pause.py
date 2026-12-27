# 호스트 이미지(zephyr.elf)의 SPI 전송 함수를 에뮬레이터로 돌려, DMA 없는 드라이버가 바이트 사이에 얼마나 쉬는지 세는 스크립트
"""usage: PYTHONPATH=<folder with unicorn, capstone, pyelftools> python3 -B count_pause.py <zephyr.elf> [<zephyr.elf> ...]
The unchanged machine code of the image runs: spi_transceive() for one block as the SD driver asks for it (512 bytes of 0xFF out of the flash, 512 bytes
into the RAM), with the settings that stand in the image (sdhc_spi_data_0.cfg_a). Two things are a model:
  time   every instruction costs its cycles of the Cortex-M4 table (ARM DDI 0439, 3.3); "low" and "high" take the two ends where the table leaves a
         choice: a taken branch 1+1 or 1+3, a load 1 (behind another load or store) or 2, a store 1 or 2, IT 0 or 1, a division 2 or 12. The code runs
         without wait states (the loop is smaller than the 1 KB instruction cache of the flash; the number of lines is printed).
         A read of an SPI register costs 4 or 8 cycles more, a write takes 2 or 6 cycles to arrive (bus at half the clock) [assumed]
  SPI    a byte starts START cycles after its arrival in the empty unit, or right behind the byte before; RXNE rises with the last sampling edge, 7.5 bits
         after the start (main_truth.c on the board: the unit is no longer busy 7.5 bits + a constant after the start) plus 2 or 6 cycles [assumed]
Interrupts are not in the model: one of them makes a single pause longer.
Output: the pause between two bytes = time from the last fall of SCK of a byte to the moment at which the next byte would have started without a pause."""
import struct
import sys

from capstone import CS_ARCH_ARM, CS_MODE_MCLASS, CS_MODE_THUMB, Cs
from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn import arm_const as A

MHZ, SPI1, END = 170, 0x40013000, 0x080F0000
N = 512


def run(path, high):
    elf = ELFFile(open(path, "rb"))
    sym = {s.name: s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()}
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_M4)
    for base, size in ((0x08000000, 0x100000), (0x20000000, 0x20000), (0x40000000, 0x30000), (0x48000000, 0x2000), (0xE000E000, 0x1000)):
        uc.mem_map(base, size)
    for s in elf.iter_segments():
        if s["p_type"] == "PT_LOAD" and s["p_filesz"]:
            uc.mem_write(s["p_paddr"], s.data())
            uc.mem_write(s["p_vaddr"], s.data())
    rd = lambda a: struct.unpack("<I", uc.mem_read(a, 4))[0]
    wr = lambda a, v: uc.mem_write(a, struct.pack("<I", v))

    # the state after the boot, as far as this function looks at it
    wr(sym["SystemCoreClock"], MHZ * 1000000)
    dev = rd(sym["sdhc_spi_config_0"])                      # struct device of SPI1
    data = rd(dev + 16)
    wr(data + 24, 1)                                        # the lock of the bus is free
    cfg = sym["sdhc_spi_data_0"] + 8                        # cfg_a
    buf, tx, rx, stack = 0x2001C000, 0x2001D000, 0x2001D100, 0x2001BF00
    wr(tx, tx + 8), wr(tx + 4, 1), wr(tx + 8, sym["sdhc_ones"]), wr(tx + 12, N)
    wr(rx, rx + 8), wr(rx + 4, 1), wr(rx + 8, buf), wr(rx + 12, N)

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
    cache, inside = {}, set()

    def cost(a, size):
        """(cycles, is a single load or store, words of a multiple load or store that ends in a jump)"""
        i = next(md.disasm(bytes(uc.mem_read(a, size)), a))
        m = i.mnemonic.split(".")[0]
        regs = i.op_str.count(",") + 1
        if m in ("push", "pop", "stm", "ldm", "stmdb", "ldmia", "stmia", "ldmdb"):
            body = i.op_str[i.op_str.index("{") + 1:i.op_str.index("}")]
            return 1 + len(body.split(",")), False
        if m.startswith(("ldrd", "strd")):
            return 3, False
        if m.startswith("ldr"):
            return 2, True
        if m.startswith("str"):
            return 1 + high, True
        if m.startswith("it"):
            return high, False
        if m in ("udiv", "sdiv"):
            return (2, 12)[high], False
        if m in ("dsb", "isb", "dmb"):
            return (1, 4)[high], False
        return 1, False

    st = {"t": 0, "prev": None, "start": None, "rx": [], "br": None}
    starts, writes, reads, lines, count = [], [], [], [], [0]

    def step(_, a, size, __):
        p = st["prev"]
        if p is not None:
            pa, psize, pcost, _ = p
            st["t"] += pcost + ((1, 3)[high] if a != pa + psize else 0)
        if a not in cache:
            cache[a] = cost(a, size)
            i = next(md.disasm(bytes(uc.mem_read(a, size)), a))
            if i.mnemonic.startswith("it"):                 # the instructions behind it that depend on its condition
                b = a + size
                for _ in range(len(i.mnemonic) - 1):
                    inside.add(b)
                    b += next(md.disasm(bytes(uc.mem_read(b, 4)), b)).size
        if a not in inside:                                 # the emulator keeps the state of an IT block when its last instruction was skipped under a hook
            x = uc.reg_read(A.UC_ARM_REG_XPSR)
            if x & 0x0600FC00:
                uc.reg_write(A.UC_ARM_REG_XPSR, x & ~0x0600FC00)
        c, single = cache[a]
        if single and not high and p is not None and p[3]:
            c = 1
        st["prev"] = (a, size, c, single)
        count[0] += 1
        lines.append(a)

    def bit():
        return 2 * (2 << (rd(SPI1) >> 3 & 7))               # in cycles of the processor; the unit runs at half of its clock

    def on_read(_, kind, a, size, value, __):
        if a == SPI1 + 8:
            t = st["t"]
            sr = 2 | (1 if st["rx"] and st["rx"][0] <= t else 0) | (0x80 if starts and t < starts[-1] + 7.5 * bit() else 0)
            wr(SPI1 + 8, sr)
        elif a == SPI1 + 12:
            if st["rx"] and st["rx"][0] <= st["t"]:
                st["rx"].pop(0)
                reads.append(st["t"])
            wr(SPI1 + 12, 0xFF)
        if SPI1 <= a < SPI1 + 0x400:
            st["t"] += (4, 8)[high]

    def on_write(_, kind, a, size, value, __):
        if a == SPI1 + 12:
            assert rd(SPI1) >> 6 & 1, "byte written while the unit is off"
            at = st["t"] + (2, 6)[high]
            begin = max(at + START, starts[-1] + 8 * bit()) if starts else at + START
            writes.append(at)
            starts.append(begin)
            st["rx"].append(begin + 7.5 * bit() + (2, 6)[high])

    START = 2                                               # one cycle of the unit [assumed]
    uc.hook_add(UC_HOOK_CODE, step)
    uc.hook_add(UC_HOOK_MEM_READ, on_read)
    uc.hook_add(UC_HOOK_MEM_WRITE, on_write)
    uc.reg_write(A.UC_ARM_REG_SP, stack)
    uc.reg_write(A.UC_ARM_REG_LR, END | 1)
    for r, v in ((A.UC_ARM_REG_R0, dev), (A.UC_ARM_REG_R1, cfg), (A.UC_ARM_REG_R2, tx), (A.UC_ARM_REG_R3, rx)):
        uc.reg_write(r, v)
    uc.emu_start(sym["spi_transceive"] | 1, END, count=3000000)
    assert uc.reg_read(A.UC_ARM_REG_PC) == END, "the function did not come back (at 0x%08x)" % uc.reg_read(A.UC_ARM_REG_PC)
    assert uc.reg_read(A.UC_ARM_REG_R0) == 0, "result %d" % struct.unpack("<i", struct.pack("<I", uc.reg_read(A.UC_ARM_REG_R0)))[0]
    assert len(starts) == len(reads) == N and uc.mem_read(buf, N) == b"\xff" * N, "%d bytes written, %d read" % (len(starts), len(reads))
    b = bit()
    gaps = [(q - p - 8 * b) * 1000 / MHZ for p, q in zip(starts, starts[1:])]
    ns = lambda c: c * 1000 / MHZ
    path = [w - r for r, w in zip(reads, writes[1:])]       # from the read of the byte to the write of the next one
    k = [i for i, a in enumerate(lines) if a == lines[len(lines) // 2]]
    per = count[0] / N
    body = {a >> 5 for a in lines[len(lines) // 3:2 * len(lines) // 3]}
    return dict(khz=MHZ * 1000 / b, bit=ns(b), gaps=gaps, instructions=per, lines=len(body), before=ns(starts[0]), after=ns(st["t"] - starts[-1] - 7.5 * b), path=path)


for path in sys.argv[1:]:
    for high in (0, 1):
        r = run(path, high)
        g = r["gaps"][1:]
        print("%-16s %-4s SCK %7.1f kHz, bit %6.1f ns: pause between bytes %4.0f to %4.0f ns, mean %4.0f; %3.0f instructions per byte, %d cache lines of 32 bytes; "
              "call to first byte %4.0f ns, last sample to return %4.0f ns" % (path.split("/")[-2], ("low", "high")[high], r["khz"], r["bit"], min(g), max(g), sum(g) / len(g),
                                                                              r["instructions"], r["lines"], r["before"], r["after"]))
