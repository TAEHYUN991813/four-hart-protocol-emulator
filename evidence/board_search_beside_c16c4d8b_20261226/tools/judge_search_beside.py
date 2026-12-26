# 찾기 옆 세 하트 보드 시험의 판정기: 보드 기록(capture, STATUS, 재충전, ka_loop 원문, judge_ka 결과)을 예측과 견주어 규칙마다 PASS/FAIL 을 냄
# usage: python3 judge_search_beside.py --pred prediction_beside_board.json --images images_beside.json
#            --together <together log.jsonl> --cap <cap log.jsonl> [--cap ...]
#            --ka-solo <solo run vcp.txt.gz> --ka-joint <together run vcp.txt.gz> --ka-judge <judge.txt>
# Prints one line per rule and 'BESIDE_JUDGE AGREES' only when every rule passes, else 'BESIDE_JUDGE DIFFERS'.
import argparse
import gzip
import hashlib
import json
import os
import sys

sys.dont_write_bytecode = True
KA = "<work>/GATE/v3v4_20261222/board_known_answer_20261225"
sys.path.insert(0, os.environ.get("KA_DIR", KA))
import ka_common as K

UART, SCL, SDA = 4, 5, 6
# clocks: BIT 50 ticks of 2 clocks (firmware/uart.pe)
UART_BIT = 100
# P4..P7 released and pulled up before the first entry
IDLE = 0xF0
WANT_UART = [0x55, 0x00, 0xFF, 0x0F]
WANT_I2C = [("W", [(0x84, 0), (0x00, 0), (0x30, 0)]), ("R", [(0x85, 0), (0x5A, 0), (0xC3, 0), (0x3C, 1)])]
# the I2C controller (hart 2) may show its wait for host bytes
LATE_CORE1_OK = (0x00, 0x08)


def times(entries):
    out, t = [], 0
    for i, (pins, dt) in enumerate(entries):
        if i:
            t += dt + 1
        out.append((t, pins))
    return out


def edges(entries, pins_of_interest):
    out, last = [], IDLE
    for t, p in times(entries):
        for b in pins_of_interest:
            if (p ^ last) >> b & 1:
                out.append((t, b, p >> b & 1))
        last = p
    return out


def uart_units(entries):
    """Frames on P4: (start time, edges relative to the start bit up to the stop bit centre)."""
    e = [(t, v) for t, b, v in edges(entries, [UART])]
    end_t = times(entries)[-1][0] if entries else 0
    out, i = [], 0
    while i < len(e):
        t0, v = e[i]
        if v != 0:
            i += 1
            continue
        stop = t0 + 9 * UART_BIT + UART_BIT // 2
        if stop > end_t:
            break
        rel = [(t - t0, lv) for t, lv in e if t0 <= t <= stop]
        out.append((t0, rel))
        while i < len(e) and e[i][0] <= stop:
            i += 1
    return out


def uart_byte(rel):
    def level(x):
        lv = 1
        for t, v in rel:
            if t > x:
                break
            lv = v
        return lv
    val = sum(level(UART_BIT * (k + 1) + UART_BIT // 2) << k for k in range(8))
    return val, level(9 * UART_BIT + UART_BIT // 2)


def i2c_units(entries):
    """Complete transactions on P5/P6: (START time, edges relative to START, through STOP)."""
    out, cur, scl, sda = [], None, 1, 1
    for t, b, v in edges(entries, [SCL, SDA]):
        if b == SDA and scl == 1 and v == 0:
            cur = (t, [])
        if cur is not None:
            cur[1].append((t - cur[0], b, v))
        if b == SCL:
            scl = v
        else:
            if scl == 1 and v == 1 and cur is not None:
                out.append((cur[0], cur[1]))
                cur = None
            sda = v
    return out


def i2c_decode(rel):
    """Bytes with their 9th bit, sampled at SCL rises; 'W' or 'R' from the address byte."""
    scl, sda, bits = 1, 1, []
    for t, b, v in rel:
        if b == SCL:
            if v == 1 and scl == 0:
                bits.append(sda)
            scl = v
        else:
            sda = v
    out = []
    for k in range(0, len(bits) - 8, 9):
        val = 0
        for x in bits[k:k + 8]:
            val = val << 1 | x
        out.append((val, bits[k + 8]))
    kind = "R" if out and out[0][0] & 1 else "W"
    return kind, out


def units(rec):
    ent = [tuple(e) for e in rec["entries"]]
    return {"uart": [u[1] for u in uart_units(ent)], "i2c": [u[1] for u in i2c_units(ent)]}


def open_rows(path):
    """(T, S, lo, hi) of the open settings: SET and CHIP lines before the PC CONST note."""
    rows, pend = [], None
    with gzip.open(path, "rt") as f:
        for l in f:
            l = l.rstrip("\n")
            if K.CONST.match(l):
                break
            m = K.SET.match(l)
            if m:
                pend = (int(m.group(2)), int(m.group(3)))
                continue
            m = K.CHIP.match(l)
            if m and pend:
                lo, hi, off, same = K.chip_answer(m)
                rows.append((pend[0], pend[1], lo, hi, int(m.group(4)), same))
                pend = None
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True)
    ap.add_argument("--images", required=True)
    ap.add_argument("--together", required=True)
    ap.add_argument("--cap", action="append", default=[])
    ap.add_argument("--ka-solo", required=True)
    ap.add_argument("--ka-joint", required=True)
    ap.add_argument("--ka-judge", required=True)
    a = ap.parse_args()
    pred = json.load(open(a.pred))["results"]
    images = json.load(open(a.images))
    res = []

    def rule(name, ok, text):
        res.append(ok)
        print("%s %s: %s" % ("PASS" if ok else "FAIL", name, text))

    print("BESIDE images_beside.json sha256 %s" % hashlib.sha256(open(a.images, "rb").read()).hexdigest())
    rule("R0 images", images.get("core0_first274_equal_sealed") is True, "core 0 words 0..273 equal images_pel_auto2.json: %s" % images.get("core0_first274_equal_sealed"))

    # R1: the registered judge of the sealed test on the run with all four harts
    jt = open(a.ka_judge).read()
    rule("R1 KA_JUDGE", "KA_JUDGE AGREES" in jt.split("\n")[-1] or any(l.startswith("KA_JUDGE AGREES") for l in jt.splitlines()),
         "judge_ka.py: %s" % ([l for l in jt.splitlines() if l.startswith("KA_JUDGE")] or ["no KA_JUDGE line"])[-1])

    # R2: open settings, alone against together, the two ends within 1 clock
    rs, rj = open_rows(a.ka_solo), open_rows(a.ka_joint)
    want = K.open_settings()
    ok = [r[:2] for r in rs] == want and [r[:2] for r in rj] == want
    ok &= all(r[4] == 0 and r[5] for r in rs + rj)
    d = [(abs(x[2] - y[2]), abs(x[3] - y[3])) for x, y in zip(rs, rj)]
    far = [(x[0], x[1], x[2], x[3], y[2], y[3]) for x, y, dd in zip(rs, rj, d) if max(dd) > 1]
    ok &= not far and len(d) == 64
    cs = K.constants([r[:4] for r in rs]) if rs else (None, None)
    cj = K.constants([r[:4] for r in rj]) if rj else (None, None)
    rule("R2 alone=together", ok, "64 open settings %d/%d rows, largest |dlo| %s |dhi| %s, settings over 1 clock %d %s; c_lo/c_hi alone %s together %s" % (
        len(rs), len(rj), max([x for x, y in d] or [None]), max([y for x, y in d] or [None]), len(far), far[:3], cs, cj))

    # R3: captures against the prediction, decodes, and joint against alone
    tog = [json.loads(l) for l in open(a.together)]
    caps = {}
    for p in a.cap:
        for l in open(p):
            r = json.loads(l)
            if r.get("kind") == "capture":
                caps[r["run"]] = r
    for r in tog:
        if r.get("kind") == "capture":
            caps["together_" + r.get("name", "?")] = r
    pu = {k: units(v) for k, v in pred.items()}
    plan = [("together_start", "joint"), ("together_end", "joint"), ("joint", "joint"), ("solo_uart", "solo_uart"), ("solo_i2c", "solo_i2c")]
    for rec_name, pname in plan:
        r = caps.get(rec_name)
        if r is None:
            rule("R3 capture %s" % rec_name, False, "no record")
            continue
        u = units(r)
        p = pu[pname]
        full = r["full"] and r["cap_count"] == 512 and len(r["entries"]) == 512 and r.get("verify", [-1, -1]) == [-1, -1]
        eq_u = u["uart"] == p["uart"]
        eq_i = u["i2c"] == p["i2c"]
        dec_u = [uart_byte(x) for x in u["uart"]]
        dec_i = [i2c_decode(x) for x in u["i2c"]]
        want_u = [(b, 1) for b in WANT_UART] if pname != "solo_i2c" else []
        want_i = WANT_I2C if pname != "solo_uart" else []
        ok = full and eq_u and eq_i and dec_u == want_u and dec_i == want_i and r["traffic_ok"]
        first = ""
        if not eq_i:
            for k, (x, y) in enumerate(zip(u["i2c"], p["i2c"])):
                if x != y:
                    j = next(i for i in range(min(len(x), len(y)) + 1) if i >= min(len(x), len(y)) or x[i] != y[i])
                    first = "; I2C unit %d first difference at edge %d: board %s prediction %s" % (k, j, x[j:j + 1], y[j:j + 1])
                    break
        rule("R3 capture %s" % rec_name, ok, "entries %d full %s verify %s; UART units %d (= prediction %s) bytes %s; I2C units %d (= prediction %s) %s; traffic %s%s" % (
            r["cap_count"], r["full"], r.get("verify"), len(u["uart"]), eq_u, [hex(b) for b, s in dec_u],
            len(u["i2c"]), eq_i, [(k_, [hex(b) for b, x in v]) for k_, v in dec_i], r["traffic_ok"], first))
    if all(k in caps for k in ("joint", "solo_uart", "solo_i2c")):
        uj, uu, ui = units(caps["joint"]), units(caps["solo_uart"]), units(caps["solo_i2c"])
        rule("R3 joint=alone", uj["uart"] == uu["uart"] and uj["i2c"] == ui["i2c"] and len(uj["uart"]) == 4 and len(uj["i2c"]) == 2,
             "board joint against board alone: UART %s, I2C %s" % (uj["uart"] == uu["uart"], uj["i2c"] == ui["i2c"]))
    else:
        rule("R3 joint=alone", False, "a capture run is missing")

    # R4: control, one nop in front of the target's ACK
    r = caps.get("ctl_nop")
    if r is None:
        rule("R4 control", False, "no record")
    else:
        u = units(r)
        ok = u["uart"] == pu["joint"]["uart"] and u["i2c"] != pu["joint"]["i2c"] and u == pu["ctl_nop"] and len(u["i2c"]) == 2
        rule("R4 control", ok, "UART as joint %s; I2C differs from joint %s; equals the control prediction %s" % (
            u["uart"] == pu["joint"]["uart"], u["i2c"] != pu["joint"]["i2c"], u == pu["ctl_nop"]))

    # R5: late flags at the end of the run with all four harts
    endr = [x for x in tog if x.get("kind") == "end"]
    if not endr:
        rule("R5 late", False, "no end record")
    else:
        e = endr[-1]
        ok = e["late0"] == 0 and e["late1"] in LATE_CORE1_OK
        rule("R5 late", ok, "core 0 late %#x (want 0), core 1 late %#x (want 0 or 0x08)" % (e["late0"], e["late1"]))

    # R6: refill rounds: every I2C reply right, no host error, PADS[15:8] read 0 in every log
    rf = [x for x in tog if x.get("kind") == "refill"]
    pads = [x for x in tog if x.get("kind") == "pads"]
    for p in a.cap:
        pads += [json.loads(l) for l in open(p) if json.loads(l).get("kind") == "pads"]
    if not rf:
        rule("R6 refill", False, "no refill record")
    else:
        x = rf[-1]
        ok = x["rounds"] > 0 and x["i2c_ok"] >= x["rounds"] and x["i2c_bad"] == 0 and x["errors"] == 0
        rule("R6 refill", ok, "rounds %d, I2C replies right %d (the rounds and the start capture's round), wrong %d, host errors %d" % (
            x["rounds"], x["i2c_ok"], x["i2c_bad"], x["errors"]))
    rule("R7 pads", len(pads) == 1 + len(a.cap) and all(x["ok"] for x in pads), "PADS[15:8] = 0 read back in %d of %d logs" % (sum(x["ok"] for x in pads), 1 + len(a.cap)))

    print("BESIDE_JUDGE %s %d of %d rules pass" % ("AGREES" if all(res) else "DIFFERS", sum(res), len(res)))
    return 0 if all(res) else 1


if __name__ == "__main__":
    sys.exit(main())
