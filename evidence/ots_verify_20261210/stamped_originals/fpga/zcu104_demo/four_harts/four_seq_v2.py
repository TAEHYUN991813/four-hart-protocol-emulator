# 네 hart 동시 실행 시험 v2 의 host 순서: soft reset 과 run 을 CTRL 한 바이트로 보내 hart slot 위상을 고정하는 모듈(보드와 시뮬이 같이 씀)
"""The host sequence of the four-hart board run, version 2 (K2), shared by the board
(four_board_v2.py, pe_demo's DemoChip, Python 3.6) and the simulation
(test/test_four_board_v2.py, pehost.Chip on host_cocotb.CocotbPins).

Version 1 (four_seq.py, kept as it was) started the harts with a CTRL byte holding only
the run bits. The two harts of a core own alternating clocks (`slot` in src/pe_core.v), and
the slot keeps toggling from the last soft reset, so the parity of the clock in which the
run bits arrive decided which hart of each core ran first: harts 1 and 3 one clock after
harts 0 and 2, or one clock before. In the simulation the host's timing is fixed, so one
parity was predicted; on the board (2026-11-23, 100 repetitions) each joint run took one
of the two, about half the time each, and the odd harts' edges moved by 2 clocks.

Here the CTRL byte that starts the harts also has the soft-reset bit: run and soft_rst load
in the same clock (src/pe_host_spi.v, S_CTRL), the soft reset clock executes nothing and
sets slot to 0, so hart 0 and hart 2 always take the first clock. The soft reset also
empties the FIFOs, so nothing is sent through them: the UART bytes come from data memory
(images_v2.json). It also disarms the capture (src/pe_capture.v, clear), so the capture is
set up and armed after that byte: every hart of images_v2.json first waits the same 64,000
ticks (128,000 clocks, 2.56 ms: tpre 4, tset 4000, twait, tpre 0), which leaves the host
time to arm before the first pin moves and does not change the harts' relative phase.
After CAP_ARM the host sends nothing until the capture memory is full.
"""
CMD_SU_OWN = 0x46
CTRL_SOFT_RESET = 4
START_CLOCKS = 128000             # the harts' common wait before their firmware
WAIT_CLOCKS = 150000              # 3 ms after it: 512 entries need at most 512 x 256 clocks
DEEP = 512


def run_once(chip, images, run):
    """One run of `run` (an entry of images_v2.json "runs"). Its "pre_wait" (default 0)
    delays the starting CTRL byte by that many clocks: the runs `*_d1` check that the
    host's delay does not matter.
    Returns what the host read: status bytes of both cores, the capture entries, the SPI
    bytes the chip stored."""
    img = images["images"][run["image"]]
    c0, c1 = img["core0"], img["core1"]
    data0 = dict((int(k, 16), v) for k, v in c0["data"].items())
    data1 = dict((int(k, 16), v) for k, v in c1["data"].items())
    chip.load(c0["words"], c0["hart1"], data0, harts=0, core=0)
    chip.load(c1["words"], c1["hart1"], data1, harts=0, core=1)
    chip.xfer([CMD_SU_OWN, 0])
    if run.get("pre_wait"):
        chip.p.wait(run["pre_wait"])
    chip.ctrl(CTRL_SOFT_RESET | run["harts"])
    trig = run.get("trigger")
    chip.cap_cfg(run["mask"], 0, True, 0, tuple(trig) if trig else None)
    chip.cap_arm()
    chip.p.wait(START_CLOCKS + WAIT_CLOCKS)
    st0 = chip.status_raw(16, 0)
    st1 = chip.status_raw(16, 1)
    chip.cap_stop()
    n = ((st0[7] & 3) << 8) | st0[8]
    entries = chip.cap_read_deep(min(n, DEEP))
    spi = chip.data_read(0xC0, 8, core=0)
    chip.stop()
    return {"run": run["name"], "status0": st0, "status1": st1, "cap_count": n,
            "entries": [list(e) for e in entries], "spi_rx": spi}
