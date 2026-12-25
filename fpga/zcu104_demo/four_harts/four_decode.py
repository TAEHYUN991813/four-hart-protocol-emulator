# 네 hart 동시 실행 시험의 capture entry 를 SPI, UART, WS2812, DShot 신호로 풀고 단독 실행과 모양, 대조군, 반복을 확인하는 판독 모듈(시뮬과 판정 도구가 같이 씀)
"""Decoding and checks of the four-hart runs, from the capture entries alone (pins, dt).

Times are clocks from the first entry (docs/capture.md: dt + 1 clocks per entry at
prescale 0). Each pin's edges are its changes between entries; the level before the
first entry is taken to be that of the first entry, so no edge is made up at clock 0.
Firmware timing (50 MHz, one tick = 2 clocks): UART 50 ticks a bit (100 clocks); WS2812
slots of 8 ticks, a 0 is 16 clocks high, a 1 is 32, a bit 64; DShot600 a 0 is 32 clocks
high, a 1 is 62, a bit 84.
"""
MOSI, MISO, SCK, CS, UTX, DIN, P6, DP = range(8)
PROTO_PINS = {"spi": (MOSI, MISO, SCK, CS), "uart": (UTX,), "ws2812": (DIN,), "dshot": (DP,)}
UART_BIT = 100


def dshot_csum(v):
    return (v ^ (v >> 4) ^ (v >> 8)) & 0x0F


def times(entries):
    out, t = [], 0
    for i, (pins, dt) in enumerate(entries):
        if i:
            t += dt + 1
        out.append((t, pins))
    return out


def edges(entries, pin):
    tp = times(entries)
    if not tp:
        return [], 0
    out, last = [], (tp[0][1] >> pin) & 1
    for t, pins in tp[1:]:
        lv = (pins >> pin) & 1
        if lv != last:
            out.append((t, lv))
            last = lv
    return out, tp[-1][0]


def level_at(ed, first, t):
    lv = first
    for c, v in ed:
        if c > t:
            break
        lv = v
    return lv


def pulses(ed):
    """(rise, width) of every complete high pulse."""
    out, rise = [], None
    for t, v in ed:
        if v == 1:
            rise = t
        elif rise is not None:
            out.append((rise, t - rise))
            rise = None
    return out


def spi(entries):
    cs, _ = edges(entries, CS)
    sck, _ = edges(entries, SCK)
    mo, _ = edges(entries, MOSI)
    first = times(entries)[0][1]
    bits = []
    for t, v in sck:
        if v == 1 and level_at(cs, (first >> CS) & 1, t) == 0:
            bits.append(level_at(mo, (first >> MOSI) & 1, t - 1))
    return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) - 7, 8)]


def uart(entries):
    ed, end = edges(entries, UTX)
    first = (times(entries)[0][1] >> UTX) & 1
    out, i = [], 0
    allp = ([(0, first)] if first == 0 else []) + ed
    while i < len(allp):
        t0, v = allp[i]
        if v != 0:
            i += 1
            continue
        stop = t0 + UART_BIT * 9 + UART_BIT // 2
        if stop > end:
            break
        val = 0
        for k in range(8):
            val |= level_at(ed, first, t0 + UART_BIT * (k + 1) + UART_BIT // 2) << k
        out.append((val, level_at(ed, first, stop)))
        while i < len(allp) and allp[i][0] <= stop:
            i += 1
    return out


def frames(ps, gap, nbits, thresh):
    """Groups of pulses whose rises are at most `gap` apart; complete groups of nbits only."""
    groups, cur = [], []
    for r, w in ps:
        if cur and r - cur[-1][0] > gap:
            groups.append(cur)
            cur = []
        cur.append((r, w))
    if cur:
        groups.append(cur)
    out = []
    for g in groups:
        if len(g) == nbits:
            out.append(([1 if w > thresh else 0 for _, w in g], sorted({w for _, w in g}),
                        sorted({b[0] - a[0] for a, b in zip(g, g[1:])})))
    return out, len(groups)


def ws2812(entries, nbytes):
    ed, _ = edges(entries, DIN)
    fr, ngroups = frames(pulses(ed), 200, 8 * nbytes, 24)
    out = []
    for bits, widths, gaps in fr:
        out.append(([int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)], widths, gaps))
    return out


def dshot(entries):
    ed, _ = edges(entries, DP)
    fr, _ = frames(pulses(ed), 200, 16, 47)
    return [(int("".join(map(str, bits)), 2), widths, gaps) for bits, widths, gaps in fr]


def shape(entries, pins):
    """Edges of the pins relative to the first of them, and the clock of the last entry."""
    ev = sorted((t, p, v) for p in pins for t, v in edges(entries, p)[0])
    if not ev:
        return [], 0
    t0 = ev[0][0]
    return [(t - t0, p, v) for t, p, v in ev], times(entries)[-1][0] - t0


def same_shape(a, b):
    """Equal over the span both records cover."""
    (ea, enda), (eb, endb) = a, b
    end = min(enda, endb)
    return [e for e in ea if e[0] <= end] == [e for e in eb if e[0] <= end], end


def check(imgs, got):
    """Every check on the results of one set of runs; {"ok": bool, "lines": [...]}."""
    ex = imgs["expect"]
    lines, ok = [], True

    def say(good, text):
        nonlocal ok
        ok &= bool(good)
        lines.append(("ok    " if good else "WRONG ") + text)

    for name, r in got.items():
        st0 = r["status0"]
        say(r["cap_count"] >= 512 and st0[0] & 3 == 0,
            "%s: capture full by itself (%d entries, state %d)" % (name, r["cap_count"], st0[0] & 3))
    for name in ("joint_a", "solo_spi", "joint_a_again"):
        r = got[name]
        b = spi(r["entries"])
        say(b[:len(ex["spi_mosi"])] == ex["spi_mosi"] and len(b) == len(ex["spi_mosi"]),
            "%s: SPI MOSI %s" % (name, " ".join("%02x" % x for x in b)))
        say(r["spi_rx"] == [0xFF] * 8, "%s: SPI bytes stored %s (MISO pulled up)" % (name, r["spi_rx"]))
    for name in ("joint_a", "solo_uart", "joint_a_again"):
        u = uart(got[name]["entries"])
        say([v for v, _ in u] == ex["uart"] and all(s == 1 for _, s in u),
            "%s: UART %s" % (name, " ".join("%02x/%d" % x for x in u)))
    for name in ("joint_b", "solo_ws2812", "ctl_nop_b"):
        w = ws2812(got[name]["entries"], len(ex["ws2812"]))
        say(len(w) >= 1 and all(b == ex["ws2812"] and ws == [16, 32] and g == [64] for b, ws, g in w),
            "%s: WS2812 %d frames %s" % (name, len(w), [(" ".join("%02x" % x for x in b), ws, g) for b, ws, g in w]))
    for name in ("joint_b", "solo_dshot", "ctl_nop_b"):
        d = dshot(got[name]["entries"])
        say(len(d) >= 2 and all(v == ex["dshot"] and ws == [32, 62] and g == [84] for v, ws, g in d),
            "%s: DShot %d frames, values %s" % (name, len(d), sorted({"%04x" % v for v, _, _ in d})))
    for proto, solo, joint in (("spi", "solo_spi", "joint_a"), ("uart", "solo_uart", "joint_a"),
                               ("ws2812", "solo_ws2812", "joint_b"), ("dshot", "solo_dshot", "joint_b")):
        pins = PROTO_PINS[proto]
        same, end = same_shape(shape(got[joint]["entries"], pins), shape(got[solo]["entries"], pins))
        say(same, "%s: edges in %s the same as alone over %d clocks" % (proto, joint, end))
    a, c = got["joint_b"]["entries"], got["ctl_nop_b"]["entries"]
    da = [t for t, _ in edges(a, DP)[0]]
    dc = [t for t, _ in edges(c, DP)[0]]
    shifts = sorted({y - x for x, y in zip(da, dc)})
    wa, wc = edges(a, DIN)[0], edges(c, DIN)[0]
    n = min(len(wa), len(wc))
    say(shifts and 0 not in shifts and len(shifts) == 1 and wa[:n] == wc[:n],
        "control (nop in front of DShot): DShot edges moved by %s clocks, WS2812 edges %s"
        % (shifts, "unchanged" if wa[:n] == wc[:n] else "CHANGED"))
    say(got["joint_a_again"]["entries"] == got["joint_a"]["entries"], "repetition: joint_a again, the same entries")
    return {"ok": ok, "lines": lines}
