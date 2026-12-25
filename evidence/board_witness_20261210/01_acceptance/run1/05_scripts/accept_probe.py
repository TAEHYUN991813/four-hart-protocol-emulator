#!/usr/bin/env python3
# ZCU104 쪽 비트 수용 판정: AXI ID, clk 속도, 칩 STATUS, 'nop nop halt' 정지, 프로그램 메모리·데이터 메모리(0x00~0x1F, 0xA0~0xFF) 무늬 되읽기를 두 무늬로 확인해 한 줄 json 과 ACCEPT_PROBE PASS/FAIL 을 찍는 스크립트
# usage (ZCU104): sudo python3 -B accept_probe.py
import json, time
from pe_demo import Mmio, R_ID, R_TICK, ID_VALUE, open_chip
io = Mmio()
ident = io.rd(R_ID)
t0, c0 = time.time(), io.rd(R_TICK); time.sleep(0.2); t1, c1 = time.time(), io.rd(R_TICK)
mhz = ((c1 - c0) & 0xFFFFFFFF) / (t1 - t0) / 1e6
out = {"axi_id": hex(ident), "id_ok": ident == ID_VALUE, "clk_mhz": round(mhz, 3)}
fails = [] if ident == ID_VALUE else ["axi_id"]
if not fails:
    chip = open_chip()
    chip.stop()
    st = list(chip.status_raw(16))
    out.update({"flags": hex(st[0]), "b3": hex(st[3]), "rtl_rev": hex(st[11])})
    for name, base, n in (("lo", 0x00, 32), ("hi", 0xA0, 96)):
        for seed in (0x5A, 0xA5):
            pat = [(seed + 0x3B * i) & 0xFF for i in range(n)]
            chip.data_write(base, pat); back = list(chip.data_read(base, n))
            bad = [(i, a, b) for i, (a, b) in enumerate(zip(pat, back)) if a != b]
            out["data_%s_%02x_bad" % (name, seed)] = len(bad)
            if bad:
                fails.append("data_%s" % name); out["data_%s_first_bad" % name] = bad[:3]
    words = [(0x1357 * (i + 1)) & 0xFFFF for i in range(64)]
    chip.prog_write(words, 0); pb = list(chip.prog_read(64, 0))
    out["prog_bad"] = sum(1 for a, b in zip(words, pb) if a != b)
    if out["prog_bad"]:
        fails.append("prog")
    chip.stop(); chip.load([0, 0, 1], 0, None, 1)           # nop, nop, halt
    h, t = False, time.time()
    while time.time() - t < 0.5:
        if chip.status_raw(2)[0] & 0x40:
            h = True; break
        time.sleep(0.002)
    out["halted"] = h
    if not h:
        fails.append("halt")
    chip.stop()
out["fails"] = sorted(set(fails))
print("ACCEPT " + json.dumps(out), flush=True)
print("ACCEPT_PROBE", "PASS" if not fails else "FAIL", flush=True)
