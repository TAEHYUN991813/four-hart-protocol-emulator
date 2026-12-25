#!/usr/bin/env python3
# ZCU104 쪽 F446 시험 스크립트(v2: JTAG 앞에 SWD-to-JTAG 전환열을 보내 순서와 무관하게 함): preset 6(P0→S3, P1↔S0, P2→S2, P3←S1) 위에서 칩 jtag.pe 로 TAP 두 개의 IDCODE, IR, BYPASS 를, swd_host_gen.pe 로 DPIDR, CTRL/STAT 전원 요청, AHB-AP IDR 를 읽어 RUN json 줄로 출력
# usage (ZCU104, folder with pe_demo.py, pehost, jtag_seq.py): sudo env PE_PRESET=6 python3 f446_board.py images_f446.json <jtag|swd> [half ...]
#        ... images_f446.json swddiag <swd_host_gen|swd_host_gen_presample> <idle> <reps> <half ...>
# NRST of the F446 is tied low (director 11-26 16:00): only the debug port answers; no memory access is tried.
# Prints BOARD_READY, one 'RUN {json}' line per speed, BOARD_END.
import json, os, sys, time
from pe_demo import open_chip
import jtag_seq
if os.environ.get("PE_PRESET") != "6":
    sys.exit("PE_PRESET=6 required (map1c_f446 preset 6)")
img = json.load(open(sys.argv[1]))
mode = sys.argv[2]
halves = [] if mode == "swddiag" else ([int(x) for x in sys.argv[3:]] or [10, 100])
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
print("BOARD_READY", flush=True)


def swd_cmd(c, data=None, nrep=None):
    """swd_host_gen FIFO command (docs/swd.md): c = {APnDP, RnW, A[3:2]} or 0x10/0x11; reads 5 bytes, writes 1."""
    chip.fifo_write([c] + (list(data.to_bytes(4, "little")) if data is not None else []))
    n = nrep if nrep is not None else (5 if (c & 2) and c < 0x10 else 1)
    b, t0 = [], time.time()
    while len(b) < n and time.time() - t0 < 2.0:
        b += list(chip.fifo_drain()); time.sleep(0.02)
    return b


def swd_run(half):
    chip.stop()
    chip.load(img["swd_host_gen"]["words"], 0, {0: [half & 0xFF, half >> 8]}, 1)
    out = {"mode": "swd", "half": half}
    def rd(c, key):
        b = swd_cmd(c)
        out[key] = {"value": int.from_bytes(bytes(b[:4]), "little") if len(b) >= 5 else None,
                    "ack": (b[4] & 7) if len(b) >= 5 else None, "perr": bool(b[4] & 8) if len(b) >= 5 else None, "raw": b}
    def wr(c, d, key):
        b = swd_cmd(c, d)
        out[key] = {"ack": (b[0] & 7) if b else None, "raw": b}
    out["jtag_to_swd"] = swd_cmd(0x11, nrep=1)
    rd(0x02, "dpidr")
    wr(0x00, 0x0000001E, "abort")            # clear STICKYERR, STICKYCMP, STICKYORUN, WDERR
    wr(0x08, 0x00000000, "select_0")
    wr(0x04, 0x50000000, "ctrlstat_wr")      # CSYSPWRUPREQ, CDBGPWRUPREQ
    rd(0x06, "ctrlstat")
    wr(0x08, 0x000000F0, "select_apbank_f")  # APSEL 0, APBANKSEL 0xF
    rd(0x0F, "ap_idr_posted")                # AP read A 0xC of bank 0xF = IDR 0xFC (posted)
    rd(0x0E, "ap_idr")                       # RDBUFF
    wr(0x08, 0x00000000, "select_back")
    rd(0x02, "dpidr_again")
    return out


def swd_diag(image, half, idle, reps):
    """Repeated short sessions: JTAG-to-SWD, DPIDR x4 (reads only), then ABORT, SELECT 0, CTRL/STAT
    power-up, CTRL/STAT read, SELECT bank 0xF, AP IDR (posted + RDBUFF), DPIDR; idle cycles after each
    transfer from setting 0x03 (RM0390 33.8.4 asks for two after a write). One line per session."""
    chip.stop()
    chip.load(img[image]["words"], 0, {0: [half & 0xFF, half >> 8], 3: [idle]}, 1)
    seq = [("dpidr", 0x02, None)] * 4 + [("abort", 0x00, 0x1E), ("select_0", 0x08, 0), ("ctrlstat_wr", 0x04, 0x50000000),
           ("ctrlstat", 0x06, None), ("select_f", 0x08, 0xF0), ("ap_idr_posted", 0x0F, None), ("ap_idr", 0x0E, None),
           ("select_back", 0x08, 0), ("dpidr", 0x02, None)]
    for rep in range(reps):
        res = {"mode": "swddiag", "image": image, "half": half, "idle": idle, "rep": rep, "jtag_to_swd": swd_cmd(0x11, nrep=1), "t": []}
        for name, c, d in seq:
            b = swd_cmd(c, d)
            if c & 2:
                v = int.from_bytes(bytes(b[:4]), "little") if len(b) >= 5 else None
                res["t"].append([name, (b[4] & 0xF) if len(b) >= 5 else None, v])
            else:
                res["t"].append([name, (b[0] & 0xF) if b else None, None])
        print("%.3f RUN %s" % (time.time(), json.dumps(res)), flush=True)


if mode == "swddiag":
    # argv: swddiag <image> <idle> <reps> <half ...>
    image, idle, reps = sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
    for half in [int(x) for x in sys.argv[6:]]:
        swd_diag(image, half, idle, reps)
    halves = []
# SWD-to-JTAG select sequence before every JTAG run, so a SW-DP left selected by an earlier SWD session
# (RM0390 33.5 Note p.1282: once Serial-Wire is selected the boundary scan TAP is disabled) goes back to JTAG.
# RM0390 33.3.1 p.1279 gives only the JTAG-to-SWD sequence (0111100111100111, MSB first). The SWD-to-JTAG code
# below is NOT from a document on this PC (Arm IHI 0031G is not here): it is checked on the board only by the
# IDCODE coming back as RM0390 33.6.3 says (0x4BA00477) after an SWD session. S2J_CODE = 0 turns it off.
S2J_CODE = int(os.environ.get("F446_S2J_CODE", "0xE73C"), 0)    # 16 bits, sent LSB first on TMS
def swd_to_jtag(half):
    chip.stop()
    chip.load(img["jtag"]["words"], 0, {0: [half >> 8, half & 0xFF]}, 1)
    bits = [1] * 56 + [(S2J_CODE >> i) & 1 for i in range(16)] + [1] * 8   # >= 50 high, the code, high again (Test-Logic-Reset)
    jtag_seq.tms(chip, bits)
    chip.p.wait(len(bits) * 4 * half + 400)


for half in halves:
    if mode == "jtag":
        if S2J_CODE:
            swd_to_jtag(half)
        chip.stop()
        r = jtag_seq.run(chip, img["jtag"]["words"], half)
        r["mode"] = "jtag"
        r["s2j_code"] = S2J_CODE
    else:
        r = swd_run(half)
    print("%.3f RUN %s" % (time.time(), json.dumps(r)), flush=True)
chip.stop()
print("BOARD_END", flush=True)
