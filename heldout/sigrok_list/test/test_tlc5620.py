# 칩이 TI TLC5620 DAC 를 부리는 호스트일 때, 데이터시트(SLAS081)의 직렬 낱말·LOAD·LDAC 동작과 시간으로 쓴 DAC 모델로 판정하고 sigrok 기대값을 남기는 시험
"""sigrok row tlc5620 (heldout/sigrok_list, batch A).

Model (TI TLC5620 datasheet SLAS081, serial interface and timing requirements): on each
falling CLK edge while LOAD is high, DATA shifts in (MSB first: A1, A0, RNG, D7..D0);
a falling LOAD edge latches the last 11 bits into the input latch of DAC A1 A0; if LDAC
is low then, that DAC's output follows at once, else all outputs take their input latches
on the next falling LDAC edge. Vo = REF x CODE / 256 x (1 + RNG). Recommended operating
conditions (SLAS081E): CLK frequency <= 1 MHz, tsu(DATA-CLK) 50 ns, tv(DATA-CLK) 50 ns,
tsu(CLK-LOAD) 50 ns, tsu(LOAD-CLK) 50 ns, tw(LOAD) 250 ns, tw(LDAC) 250 ns (LDAC low).
The table gives no CLK pulse width; the 50 ns check below is this test's own. Written from the datasheet, not from the decoder; expect.json uses the
decoder's text format (REF 3.3 V, its default) and its annotation spans for the order."""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load  # noqa: E402
from test import Bench  # noqa: E402

CLK, DATA, LOAD, LDAC = 0, 1, 2, 3
CLK_NS = 20
REF = 3.3
# ("w", dac 0-3, rng, code, defer) or ("u",)
CMDS = [("w", 0, 0, 0x80, 0), ("w", 1, 1, 0x40, 0), ("w", 2, 0, 0xFF, 1), ("w", 3, 1, 0x01, 1),
        ("u",), ("w", 0, 1, 0x33, 0), ("w", 1, 0, 0xC5, 1), ("w", 3, 0, 0x5A, 1), ("u",),
        ("w", 2, 1, 0x96, 0)]


def host_bytes(cmd):
    if cmd[0] == "u":
        return [0x02]
    _, dac, rng, code, defer = cmd
    return [(dac << 6) | (rng << 5) | defer, code]


def no_edge(e, c, ns):
    """True if line e does not change within ns of clock c."""
    return all(abs(x - c) * CLK_NS >= ns for x, _ in e.ev)


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_tlc5620(dut):
    b = Bench(dut)
    await b.start()
    lines = [Edges(b, p) for p in range(4)]
    with open(os.environ["ROW_FW"], encoding="utf8") as f:
        await load(b, f.read(), 1)
    host = Host(b)
    for c in CMDS:
        host.out += host_bytes(c)
    await host.wait_sent(timeout_us=50_000)
    await Timer(100, unit="us")
    await host.stop()
    assert (await late(b))[0] == 0

    # datasheet model on the recorded lines
    clk, data, ld, ldac = lines
    ev = sorted({c for e in lines for c, _ in e.ev})
    prev = [e.init for e in lines]
    shift, inl, outl, events = [], {}, {}, []
    last_fall = None
    for c in ev:
        now = [e.level_at(c) for e in lines]
        if prev[CLK] == 1 and now[CLK] == 0:
            assert now[LOAD] == 1, f"CLK fell with LOAD low at {c}"
            assert no_edge(data, c, 50), f"DATA set-up/hold < 50 ns at CLK fall {c}"
            if last_fall is not None and len(shift):
                assert (c - last_fall) * CLK_NS >= 1000, f"fCLK > 1 MHz at {c}"
            shift.append((now[DATA], c))
            last_fall = c
        if prev[CLK] != now[CLK] and len(clk.ev) > 1:
            i = [x for x, _ in clk.ev].index(c)
            if i:
                assert (c - clk.ev[i - 1][0]) * CLK_NS >= 50, f"CLK pulse < 50 ns at {c}"
        if prev[LOAD] == 1 and now[LOAD] == 0:
            assert len(shift) == 11, f"{len(shift)} bits before LOAD at {c}"
            assert (c - last_fall) * CLK_NS >= 50, "tsu(CLK-LOAD)"
            rise = next(x for x, v in ld.ev if x > c and v == 1)
            assert (rise - c) * CLK_NS >= 250, "LOAD low < 250 ns"
            bits = [v for v, _ in shift]
            dac, rng = bits[0] * 2 + bits[1], bits[2]
            code = int("".join(map(str, bits[3:])), 2)
            inl[dac] = (rng, code)
            if now[LDAC] == 0:
                outl[dac] = inl[dac]
            events.append(("load", dac, rng, code, now[LDAC], [x for _, x in shift], c))
            shift = []
        if prev[LOAD] == 0 and now[LOAD] == 1:
            nxt = [x for x, v in clk.ev if x > c and v == 0]
            assert not nxt or (nxt[0] - c) * CLK_NS >= 50, "tsu(LOAD-CLK)"
        if prev[LDAC] == 1 and now[LDAC] == 0:
            rise = [x for x, v in ldac.ev if x > c and v == 1]
            assert not rise or (rise[0] - c) * CLK_NS >= 250, "tw(LDAC) < 250 ns"
            outl = dict(inl)
            events.append(("ldac", dict(outl), c))
        prev = now
    # expected from the host commands
    want, w_in = [("ldac", {})], {}
    for cmd in CMDS:
        if cmd[0] == "u":
            want.append(("ldac", dict(w_in)))
        else:
            _, dac, rng, code, defer = cmd
            w_in[dac] = (rng, code)
            want.append(("load", dac, rng, code, defer))
    got = [e[:2] if e[0] == "ldac" else e[:5] for e in events]
    assert got == want, (got, want)
    volts = {"ABCD"[d]: round(REF * c / 256 * (1 + r), 3) for d, (r, c) in outl.items()}
    dut._log.info(f"tlc5620: {len(events)} events, outputs at the end {volts}")

    # what the decoder prints for reg-write, voltage-update, voltage-update-all
    anns, val, gain, first = [], {}, {}, None
    for e in events:
        if e[0] == "load":
            _, dac, rng, code, lv, fc, _c = e
            ss, es = 2 * fc[0], 2 * fc[10] + 2 * (fc[3] - fc[2])
            first = ss if first is None else first
            v = "%.2fV" % (REF * (code / 256) * (1 + rng))
            name = "DAC" + "ABCD"[dac]
            txt = (f"Setting {name} register value to {v}" if lv else f"Setting {name} voltage to {v}")
            anns.append((ss, es, txt))
            val["ABCD"[dac]], gain["ABCD"[dac]] = code, 1 + rng
        elif first is not None:
            s = " ".join("DAC%s=%s" % (d, "%.2fV" % (REF * (val[d] / 256) * gain[d]) if d in val else "?")
                         for d in "ABCD")
            anns.append((first, 2 * e[2], "Updating voltages: " + s))
            first = None
    anns.sort()
    fc = events[1][5]  # bits of the first word: flip D7 (bit 4 of 11) at its CLK fall
    out = os.environ["ROW_OUT"]
    with open(os.path.join(out, "expect.json"), "w") as f:
        json.dump({"pd": "tlc5620:clk=p0:data=p1:load=p2:ldac=p3",
                   "ann": "tlc5620=reg-write:voltage-update:voltage-update-all",
                   "expect": [t for _, _, t in anns],
                   "flip": {"ch": "p1", "t_ns": fc[3] * CLK_NS - 100, "dur_ns": 200},
                   "speed": "규격"}, f, ensure_ascii=False, indent=1)
    await ClockCycles(dut.clk, 10)
