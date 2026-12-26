# 찾기 옆 세 하트 보드 시험의 둘째 세기: 판정기와 코드를 나누지 않고, capture 를 clock 마다 펼친 줄 값으로 다시 읽어 같은 규칙을 셈
# usage: python3 count2_beside.py <pred.json> <together.jsonl> <ka solo vcp.txt.gz> <ka joint vcp.txt.gz> <judge.txt> <cap.jsonl> [<cap.jsonl> ...]
# Prints COUNT2 lines and 'COUNT2 AGREES' or 'COUNT2 DIFFERS'. Nothing is imported from the judge or ka_common.
import gzip
import json
import re
import sys

# UART bit in clocks
HOLD = 100
# start bit fall to the stop bit centre
FRAME = 950


def waves(entries):
    """level of P4, P5, P6 at every clock from the first entry (time 0) to the last"""
    n = 1 + sum(e[1] + 1 for e in entries[1:])
    w = {4: bytearray(n), 5: bytearray(n), 6: bytearray(n)}
    pos = 0
    for k, (pins, dt) in enumerate(entries):
        if k:
            pos += dt + 1
        for b in w:
            w[b][pos] = pins >> b & 1
        nxt = pos + entries[k + 1][1] + 1 if k + 1 < len(entries) else n
        for b in w:
            w[b][pos:nxt] = bytes([pins >> b & 1]) * (nxt - pos)
    return w


def uart_frames(w):
    """(level windows of 951 clocks from each start bit fall) of P4; the line idles high before time 0"""
    x, out, t, prev = w[4], [], 0, 1
    while t < len(x):
        if prev == 1 and x[t] == 0 and t + FRAME < len(x):
            out.append(bytes(x[t:t + FRAME + 1]))
            prev = x[t + FRAME]
            t += FRAME + 1
            continue
        prev = x[t]
        t += 1
    return out


def uart_value(win):
    return sum(win[HOLD * (k + 1) + HOLD // 2] << k for k in range(8)), win[FRAME]


def i2c_frames(w):
    """(SCL window, SDA window) of every complete START..STOP; lines idle high before time 0"""
    c, d, out, st = w[5], w[6], [], None
    pc, pd = 1, 1
    for t in range(len(c)):
        if pc == 1 and c[t] == 1 and pd == 1 and d[t] == 0:
            st = t
        if st is not None and pc == 1 and c[t] == 1 and pd == 0 and d[t] == 1:
            out.append((bytes(c[st:t + 1]), bytes(d[st:t + 1])))
            st = None
        pc, pd = c[t], d[t]
    return out


def i2c_bytes(fr):
    c, d = fr
    bits = [d[t] for t in range(1, len(c)) if c[t - 1] == 0 and c[t] == 1]
    return [(int("".join(map(str, bits[k:k + 8])), 2), bits[k + 8]) for k in range(0, len(bits) - 8, 9)]


def opens(path):
    out, t_s = [], None
    for l in gzip.open(path, "rt"):
        if " PC CONST " in l:
            break
        m = re.match(r"KA \d+ SET (\d+) (\d+)\s*$", l)
        if m:
            t_s = (int(m.group(1)), int(m.group(2)))
        m = re.match(r"KA \d+ CHIP ([0-9a-f]{20}) HOST ([0-9a-f]{12}) ERR (\d+)\s*$", l)
        if m and t_s:
            b = bytes.fromhex(m.group(1))
            sg = lambda v: v - 256 if v >= 128 else v
            out.append((t_s, sg(b[7]), sg(b[8]), m.group(3) == "0" and b[0] == 0 and b[1:7].hex() == m.group(2)))
            t_s = None
    return out


def main(argv):
    pred = json.load(open(argv[1]))["results"]
    tog = [json.loads(l) for l in open(argv[2])]
    solo, joint, jtxt = opens(argv[3]), opens(argv[4]), open(argv[5]).read()
    caps = {}
    pads = [r for r in tog if r.get("kind") == "pads"]
    for p in argv[6:]:
        for l in open(p):
            r = json.loads(l)
            if r.get("kind") == "capture":
                caps[r["run"]] = r
            if r.get("kind") == "pads":
                pads.append(r)
    for r in tog:
        if r.get("kind") == "capture":
            caps["t_" + r["name"]] = r
    good = []

    def say(ok, text):
        good.append(bool(ok))
        print("COUNT2 %s %s" % ("ok   " if ok else "WRONG", text))

    say(re.search(r"^KA_JUDGE AGREES", jtxt, re.M), "judge_ka.py line KA_JUDGE AGREES")
    worst = max((max(abs(a[1] - b[1]), abs(a[2] - b[2])) for a, b in zip(solo, joint)), default=99)
    say(len(solo) == 64 and len(joint) == 64 and [a[0] for a in solo] == [b[0] for b in joint]
        and all(a[3] for a in solo + joint) and worst <= 1,
        "open settings %d and %d, same order, largest end difference %s clocks" % (len(solo), len(joint), worst))
    sig = {}
    for k, r in list(caps.items()) + [("pred_" + k, v) for k, v in pred.items()]:
        w = waves(r["entries"])
        fr = i2c_frames(w)
        sig[k] = (uart_frames(w), fr, fr)
    ref = {"t_start": "pred_joint", "t_end": "pred_joint", "joint": "pred_joint", "solo_uart": "pred_solo_uart",
           "solo_i2c": "pred_solo_i2c", "ctl_nop": "pred_ctl_nop"}
    want_u = [(0x55, 1), (0x00, 1), (0xFF, 1), (0x0F, 1)]
    want_i = [[(0x84, 0), (0x00, 0), (0x30, 0)], [(0x85, 0), (0x5A, 0), (0xC3, 0), (0x3C, 1)]]
    for k, pk in sorted(ref.items()):
        if k not in caps:
            say(False, "%s: no record" % k)
            continue
        u, i, raw = sig[k]
        pu, pi, praw = sig[pk]
        r = caps[k]
        du = [uart_value(x) for x in u]
        di = [i2c_bytes(x) for x in raw]
        wu = [] if k == "solo_i2c" else want_u
        wi = [] if k == "solo_uart" else want_i
        say(u == pu and i == pi and du == wu and di == wi and len(r["entries"]) == 512,
            "%s: %d entries, UART frames %d same as %s %s, I2C frames %d same %s, decoded %s %s" % (
                k, len(r["entries"]), len(u), pk, u == pu, len(i), i == pi, du == wu, di == wi))
    if "ctl_nop" in caps:
        say(sig["ctl_nop"][0] == sig["pred_joint"][0] and sig["ctl_nop"][1] != sig["pred_joint"][1],
            "control: UART frames as joint, I2C frames not as joint")
    if all(x in caps for x in ("joint", "solo_uart", "solo_i2c")):
        say(sig["joint"][0] == sig["solo_uart"][0] and sig["joint"][1] == sig["solo_i2c"][1], "board joint against board alone")
    else:
        say(False, "board joint against board alone: a record is missing")
    ends = [r for r in tog if r.get("kind") == "end"]
    say(ends and ends[-1]["status0"][3] & 0x88 == 0 and ends[-1]["status1"][3] & 0x88 in (0, 8),
        "late flags at the end %s" % ([(e["status0"][3] & 0x88, e["status1"][3] & 0x88) for e in ends[-1:]]))
    rf = [r for r in tog if r.get("kind") == "refill"]
    say(rf and rf[-1]["rounds"] > 0 and rf[-1]["i2c_bad"] == 0 and rf[-1]["i2c_ok"] >= rf[-1]["rounds"] and rf[-1]["errors"] == 0,
        "refill (rounds, right, wrong, errors) %s" % ([(r["rounds"], r["i2c_ok"], r["i2c_bad"], r["errors"]) for r in rf[-1:]]))
    say(len(pads) == len(argv) - 5 and all(p["ok"] for p in pads), "PADS[15:8] zero in %d logs" % len(pads))
    print("COUNT2 %s %d of %d" % ("AGREES" if all(good) else "DIFFERS", sum(good), len(good)))
    return 0 if all(good) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
