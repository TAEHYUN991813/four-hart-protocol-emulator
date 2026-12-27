#!/usr/bin/env python3
# 완제품 부품 시험의 판정기: I2C 는 보드 스크립트의 원자료(JSON 줄)만, UART 는 PC 의 결과 줄과 칩의 오류 셈만 읽어 줄마다 PASS·FAIL 을 적음(등록문의 표와 같은 조건)
"""usage: judge_parts.py i2c <raw.jsonl> <windows per speed>        PARTS_JUDGE i2c PASS|FAIL
       judge_parts.py uart <evidence folder>                     PARTS_JUDGE uart PASS|FAIL
       judge_parts.py selftest                                   the judge must reject every planted fault"""
import copy, hashlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(HERE, "board")); sys.path.insert(0, os.path.join(HERE, "pc"))
import i2c1_rules as R
from uart2_rows import ROWS

SPEEDS = (100, 400)
VOLT = 0.01                          # the bus voltage register against the driver's readings before and after: 1 percent


# ---------------------------------------------------------------- I2C
def window(r):
    """[] if one window is good, else the reasons. Only numbers that the chip or the Linux drivers read are used."""
    bad = []
    if r["err"]: return ["the script reported: " + r["err"]]
    b, a = r["linux"]["before"], r["linux"]["after"]
    ee = bytes.fromhex(r["ee"]); eb, ea = bytes.fromhex(b["ee"]), bytes.fromhex(a["ee"])
    if len(ee) != 1024 or ee != eb or ee != ea: bad.append("EEPROM: %d bytes, %d differ from Linux" % (len(ee), sum(x != y for x, y in zip(ee, ea)) + abs(len(ee) - len(ea))))
    if r["ina"]["fe"] != "5449" or a["id"][0] != 0x5449: bad.append("INA226 manufacturer ID %s, Linux %04x" % (r["ina"]["fe"], a["id"][0]))
    if r["ina"]["ff"] != "%04x" % a["id"][1]: bad.append("INA226 die ID %s, Linux %04x" % (r["ina"]["ff"], a["id"][1]))
    mv = int(r["ina"]["02"], 16) * 1.25
    if not (min(b["mv"], a["mv"]) * (1 - VOLT) <= mv <= max(b["mv"], a["mv"]) * (1 + VOLT)) or mv < 1000: bad.append("INA226 %.1f mV, Linux %d and %d mV" % (mv, b["mv"], a["mv"]))
    if b["tca"] == a["tca"] and r["tca"] != a["tca"]: bad.append("TCA6416A %s, Linux %s" % (r["tca"], a["tca"]))
    if r["absent"] != 0xA1: bad.append("empty address answered 0x%02x" % r["absent"])
    if not (isinstance(b["absent"], int) and b["absent"] < 0): bad.append("Linux got an answer from the empty address")
    if not (r["sw0"] == r["sw1"] == r["linux"]["switch"]): bad.append("switch 0x%02x, 0x%02x, Linux 0x%02x" % (r["sw0"], r["sw1"], r["linux"]["switch"]))
    if r["irq"][0] is None or r["irq"][0] != r["irq"][1]: bad.append("Linux used the bus inside the window: %s" % r["irq"])
    if r["ms"] >= 1000: bad.append("%.1f ms" % r["ms"])
    if r["lines_end"] != 3: bad.append("a line stayed low")
    n = {"ee": 0, "ina": 0, "tca": 0}
    for i, (a7, wr, nrd, st) in enumerate(r["sent"]):
        why = R.check(a7, wr, nrd, r["sw0"])
        if why: bad.append("transfer %d is off the list: %s" % (i, why))
        if a7 in (0x43, 0x44, 0x13, 0x14) or (a7 == 0x74 and any(x & 4 for x in wr)): bad.append("transfer %d touches the power devices" % i)
        if a7 in R.EEPROM: n["ee"] += nrd
        elif a7 == R.INA: n["ina"] += nrd
        elif a7 == R.TCA: n["tca"] += nrd
    if n != {"ee": 1024, "ina": 6, "tca": 2}: bad.append("bytes read by the chip: %s" % n)
    if r["sent"][0][:3] != [R.SWITCH, [], 1]: bad.append("the first transfer is not a read of the switch")
    return bad


def i2c(recs, want):
    """Lines for one run; the last one is the verdict."""
    out, ok = [], True
    for khz in SPEEDS:
        w = [r for r in recs if r["khz"] == khz]
        res = [window(r) for r in w]
        good = sum(not b for b in res)
        one = len(w) == want and good == want
        ok &= one
        out.append("I2C %d kHz %s: %d of %d windows good, %d EEPROM bytes read, window at most %.0f ms" % (
            khz, "PASS" if one else "FAIL", good, want, sum(len(r["ee"]) // 2 for r in w), max([r["ms"] for r in w] or [0])))
        out += ["  window %d: %s" % (r["k"], "; ".join(b)) for r, b in zip(w, res) if b]
    if any(r["khz"] not in SPEEDS for r in recs): ok = False; out.append("FAIL a speed that is not in the plan")
    # control: the comparison must be able to fail. The EEPROM image turned by one byte must not be equal to itself
    ee = bytes.fromhex(recs[0]["linux"]["after"]["ee"]) if recs else b""
    differ = sum(x != y for x, y in zip(ee, ee[1:] + ee[:1]))
    used = sum(x != 0xFF for x in ee)
    c = differ >= 32
    ok &= c
    out.append("I2C control %s: the EEPROM holds %d bytes that are not 0xff, %d of 1024 differ after a turn by one byte (at least 32), sha256 %s" % ("PASS" if c else "FAIL", used, differ, hashlib.sha256(ee).hexdigest()[:16]))
    t = [r["tca"] for r in recs if not window(r)]
    v = [int(r["ina"]["02"], 16) * 1.25 for r in recs if not window(r)]
    if v: out.append("I2C values: INA226 bus voltage %.0f to %.0f mV, TCA6416A inputs %s" % (min(v), max(v), sorted(set("%02x%02x" % tuple(x) for x in t))))
    out.append("PARTS_JUDGE i2c %s" % ("PASS" if ok else "FAIL"))
    return out


# ---------------------------------------------------------------- UART
def uart_row(row, pc, board):
    """(good, text) from the result line of the PC script and the lines of the board script."""
    m = re.search(r"UART2 baud (\d+) format (\w+) sent (\d+) got (\d+) bad (\d+) first_bad -?\d+ driver rx (\d+) frame (\d+) overrun (\d+) parity (\d+) brk (\d+) buf_overrun (\d+) ", pc)
    c = re.search(r"COUNTS ready (\d+) ovr (\d+) framing (\d+) parity (\d+) both (\d+) break (\d+)", board)
    s = re.search(r"SETTING ([0-9a-f]{12})", board)
    if not m or not c or not s: return False, "no result line" if not m else "no counters from the board"
    p = dict(zip(("baud", "fmt", "sent", "got", "bad", "rx", "frame", "overrun", "parity", "brk", "buf"), [int(x) if x.isdigit() else x for x in m.groups()]))
    p["fmt"] = m.group(2)
    k = dict(zip(("ready", "ovr", "framing", "parity", "both", "break"), map(int, c.groups())))
    want = "%02x%02x%02x%02x%02x" % tuple([row["ticks"] >> 8, row["ticks"] & 255, int(row["chipfmt"][0]), "NOE".index(row["chipfmt"][1]), int(row["chipfmt"][2])])
    plan = p["baud"] == row["baud"] and p["fmt"] == row["fmt"] and p["sent"] == row["n"] and s.group(1)[:10] == want
    ok = plan and row["expect"](p, k) and p["overrun"] == p["buf"] == 0
    return ok, "%ssent %d got %d wrong %d; driver frame %d parity %d overrun %d break %d; chip %s" % (
        "" if plan else "NOT AS PLANNED, ", p["sent"], p["got"], p["bad"], p["frame"], p["parity"], p["overrun"] + p["buf"], p["brk"], " ".join("%s %d" % x for x in k.items() if x[0] != "ready"))


def uart(get):
    """get(name) -> (result line of the PC, text of the board script) for one row."""
    out, ok, n = [], True, 0
    for row in ROWS:
        good, text = uart_row(row, *get(row["name"]))
        ok &= good
        ctl = row["name"].startswith("ctl_")
        if good and not ctl: n += row["n"]
        out.append("UART %-15s %s %s%s" % (row["name"], "PASS" if good else "FAIL", "(control) " if ctl else "", text))
    out.append("UART bytes echoed without an error: %d" % n)
    out.append("PARTS_JUDGE uart %s" % ("PASS" if ok else "FAIL"))
    return out


def text(path):
    return open(path, errors="replace").read() if os.path.exists(path) else ""


# ---------------------------------------------------------------- the judge judged
def selftest():
    ee = bytes((i * 37 + (i >> 8) * 11 + 5) & 255 for i in range(1024))
    sw = [[0x74, [], 1, 0xA0]]
    sent = sw + [[0x74, [1], 0, 0xA0]] + sw + [[0x54 + b, [o], 128, 0xA0] for b in range(4) for o in (0, 128)] + [[0x74, [8], 0, 0xA0]] + sw \
        + [[0x40, [r], 2, 0xA0] for r in (2, 0xFE, 0xFF)] + [[0x20, [0], 2, 0xA0], [0x21, [], 0, 0xA1], [0x74, [8], 0, 0xA0]] + sw
    r = {"khz": 100, "k": 0, "err": None, "ee": ee.hex(), "ina": {"02": "2580", "fe": "5449", "ff": "2260"}, "tca": [0xCF, 0xFF], "absent": 0xA1, "sw0": 8, "sw1": 8,
         "irq": [100, 100], "ms": 210.0, "lines_end": 3, "sent": sent,
         "linux": {"before": {"ee": ee.hex(), "tca": [0xCF, 0xFF], "absent": -6, "mv": 12000}, "switch": 8, "after": {"ee": ee.hex(), "tca": [0xCF, 0xFF], "mv": 12010, "id": [0x5449, 0x2260]}}}
    base = []
    for khz in SPEEDS:
        for k in range(3):
            x = copy.deepcopy(r); x["khz"], x["k"] = khz, k; base.append(x)
    res, n = [], 0

    def expect(name, want, lines):
        nonlocal n
        got = lines[-1].split()[-1]; n += 1
        res.append(got == want)
        if got != want: print("SELFTEST wrong verdict for %s: %s" % (name, lines[-1]))

    def edit(name, f):
        x = copy.deepcopy(base); f(x[4]); expect(name, "FAIL", i2c(x, 3))

    def poke(x, *path):
        for p in path[:-2]: x = x[p]
        x[path[-2]] = path[-1]
    expect("good run", "PASS", i2c(base, 3))
    flip = lambda h, i: h[:2 * i] + "%02x" % (int(h[2 * i:2 * i + 2], 16) ^ 1) + h[2 * i + 2:]
    edit("one EEPROM bit", lambda x: poke(x, "ee", flip(x["ee"], 700)))
    edit("EEPROM changed for Linux", lambda x: poke(x, "linux", "after", "ee", flip(x["ee"], 3)))
    edit("EEPROM short", lambda x: poke(x, "ee", x["ee"][:-2]))
    edit("manufacturer ID", lambda x: poke(x, "ina", "fe", "5448"))
    edit("die ID", lambda x: poke(x, "ina", "ff", "2261"))
    edit("voltage 2 percent off", lambda x: poke(x, "ina", "02", "%04x" % int(0x2580 * 1.02)))
    edit("expander", lambda x: poke(x, "tca", [0xCF, 0xFE]))
    edit("empty address answers", lambda x: poke(x, "absent", 0xA0))
    edit("empty address answers Linux", lambda x: poke(x, "linux", "before", "absent", [0]))
    edit("switch not back", lambda x: poke(x, "linux", "switch", 1))
    edit("Linux used the bus", lambda x: poke(x, "irq", [100, 103]))
    edit("no interrupt count", lambda x: poke(x, "irq", [None, None]))
    edit("window too long", lambda x: poke(x, "ms", 1000.5))
    edit("line low at the end", lambda x: poke(x, "lines_end", 1))
    edit("error in the script", lambda x: poke(x, "err", "Fail: x"))
    edit("power device", lambda x: x["sent"].insert(5, [0x43, [0x8C], 2, 0xA0]))
    edit("channel 2", lambda x: x["sent"].insert(5, [0x74, [4], 0, 0xA0]))
    edit("write to the expander", lambda x: x["sent"].insert(5, [0x20, [6, 0], 0, 0xA0]))
    edit("write to the EEPROM", lambda x: x["sent"].insert(5, [0x54, [0, 0x55], 0, 0xA0]))
    edit("write to the INA226", lambda x: x["sent"].insert(5, [0x40, [0, 0x41, 0x27], 0, 0xA0]))
    edit("first transfer", lambda x: x["sent"].pop(0))
    x = copy.deepcopy(base); x.pop(); expect("a window is missing", "FAIL", i2c(x, 3))
    x = copy.deepcopy(base)
    for y in x: y["ee"] = y["linux"]["before"]["ee"] = y["linux"]["after"]["ee"] = "ff" * 1024
    expect("blank EEPROM", "FAIL", i2c(x, 3))
    expect("no record", "FAIL", i2c([], 3))

    def pcline(row, **e):
        v = dict(sent=row["n"], got=row["n"], bad=0, frame=0, overrun=0, parity=0, brk=0, buf=0); v.update(e)
        return "UART2 baud %d format %s sent %d got %d bad %d first_bad -1 driver rx %d frame %d overrun %d parity %d brk %d buf_overrun %d s 1.00 seed x" % (
            row["baud"], row["fmt"], v["sent"], v["got"], v["bad"], v["got"], v["frame"], v["overrun"], v["parity"], v["brk"], v["buf"])

    def bline(row, ovr=0, framing=0, parity=0, both=0, brk=0, setting=None):
        f = row["chipfmt"]; s = setting or "%02x%02x%02x%02x%02x01" % (row["ticks"] >> 8, row["ticks"] & 255, int(f[0]), "NOE".index(f[1]), int(f[2]))
        return "SETTING %s\nCOUNTS ready 1 ovr %d framing %d parity %d both %d break %d" % (s, ovr, framing, parity, both, brk)
    plan = {}
    for row in ROWS:
        n_ = row["n"]
        plan[row["name"]] = {"ctl_pc_parity": (pcline(row, got=0, bad=n_), bline(row, parity=255)), "ctl_pc_rate": (pcline(row, got=900, bad=n_, frame=12), bline(row, framing=200, both=3)),
                             "ctl_chip_parity": (pcline(row, parity=140), bline(row)), "ctl_chip_bit": (pcline(row, bad=16), bline(row))}.get(row["name"], (pcline(row), bline(row)))
    expect("good UART run", "PASS", uart(plan.get))
    rows = dict((r_["name"], r_) for r_ in ROWS)

    def uedit(name, key, pc=None, board=None):
        p = dict(plan); a, b = p[key]; p[key] = (pcline(rows[key], **pc) if pc is not None else a, bline(rows[key], **board) if board is not None else b); expect(name, "FAIL", uart(p.get))
    a = "921600_8E1"
    uedit("one wrong byte", a, dict(bad=1)); uedit("a byte lost", a, dict(got=rows[a]["n"] - 1, bad=1)); uedit("driver parity", a, dict(parity=1)); uedit("driver framing", a, dict(frame=1))
    uedit("driver overrun", a, dict(overrun=1)); uedit("buffer overrun", a, dict(buf=1)); uedit("break", a, dict(brk=1)); uedit("fewer bytes sent", a, dict(sent=100, got=100))
    uedit("chip overrun", a, None, dict(ovr=1)); uedit("chip parity", a, None, dict(parity=1)); uedit("chip framing", a, None, dict(framing=1)); uedit("another chip setting", a, None, dict(setting="001b08000101"))
    uedit("parity control silent", "ctl_chip_parity", dict()); uedit("byte control silent", "ctl_chip_bit", dict()); uedit("rate control silent", "ctl_pc_rate", dict(), dict()); uedit("chip parity control silent", "ctl_pc_parity", dict(), dict())
    p = dict(plan); p[a] = ("", plan[a][1]); expect("no result line", "FAIL", uart(p.get))
    p = dict(plan); p[a] = (plan[a][0], ""); expect("no counters", "FAIL", uart(p.get))
    p = dict(plan); p[a] = (plan["921600_8O1"][0], plan[a][1]); expect("the line of another row", "FAIL", uart(p.get))
    print("JUDGE_SELFTEST %s %d of %d cases" % ("PASS" if all(res) else "FAIL", sum(res), n))
    return 0 if all(res) else 1


def main(argv):
    if argv[1] == "selftest": return selftest()
    if argv[1] == "i2c": out = i2c([json.loads(x) for x in open(argv[2]) if x.strip()], int(argv[3]))
    else: out = uart(lambda name: (text(os.path.join(argv[2], "run_main", name + ".txt")), text(os.path.join(argv[2], "03_logs", "board_" + name + ".txt"))))
    print("\n".join(out))
    return 0 if out[-1].endswith("PASS") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
