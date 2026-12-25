# 네 hart 동시 실행 시험의 host 순서(적재, FIFO, capture 무장, 한 번의 run, 대기, capture 읽기)를 보드와 시뮬이 같이 쓰는 모듈
"""The host sequence of the four-hart board run, shared by the board (four_board.py, with
pe_demo's DemoChip on the ZCU104, Python 3.6) and the simulation (test/test_four_board.py,
pehost.Chip on host_cocotb.CocotbPins), so both send the same commands in the same order.

After the CTRL byte that starts the harts the host sends nothing until the capture memory
is full: the FIFO bytes go in before the run (a soft reset empties the FIFOs, CTRL without
the soft-reset bit does not), so every pin edge after the run is fixed by the chip alone and
the capture, triggered by a pin event of the run, is the same on every repetition.

images.json (written by test/test_four_board.py from the repository's firmware) holds, per
image name, core 0 and core 1: the program words, the start of the core's second hart and
the data memory bytes; and the runs: name, image, run bits, FIFO bytes, capture mask and
trigger.
"""
RUN_BITS = (1, 2, 8, 16)          # harts 0, 1 (core 0), 2, 3 (core 1) in CTRL
CMD_SU_OWN = 0x46
WAIT_CLOCKS = 150000              # 3 ms: 512 entries need at most 512 x 256 clocks
DEEP = 512


def run_once(chip, images, run, wait=None):
    """One run of `run` (an entry of images.json "runs"). Returns a dict of what the host
    read: status bytes of both cores, the capture entries, the SPI bytes the chip stored."""
    img = images["images"][run["image"]]
    c0, c1 = img["core0"], img["core1"]
    data0 = dict((int(k, 16), v) for k, v in c0["data"].items())
    data1 = dict((int(k, 16), v) for k, v in c1["data"].items())
    chip.load(c0["words"], c0["hart1"], data0, harts=0, core=0)
    # the soft reset of the second load resets both cores; data memories keep their bytes
    chip.load(c1["words"], c1["hart1"], data1, harts=0, core=1)
    chip.xfer([CMD_SU_OWN, 0])
    for core in (0, 1):
        fifo = run["fifo%d" % core]
        if fifo:
            chip.fifo_write(fifo, core=core)
    trig = run.get("trigger")
    chip.cap_cfg(run["mask"], 0, True, 0, tuple(trig) if trig else None)
    chip.cap_arm()
    chip.run(run["harts"])
    chip.p.wait(wait or WAIT_CLOCKS)
    st0 = chip.status_raw(16, 0)
    st1 = chip.status_raw(16, 1)
    chip.cap_stop()
    n = ((st0[7] & 3) << 8) | st0[8]
    entries = chip.cap_read_deep(min(n, DEEP))
    spi = chip.data_read(0xC0, 8, core=0)
    chip.stop()
    return {"run": run["name"], "status0": st0, "status1": st1, "cap_count": n,
            "entries": [list(e) for e in entries], "spi_rx": spi}
