# 주말 SU SPI 시험의 보드 로그(MISO)와 VCP 기록(MOSI)을 다시 세어 지도, 장기 실행, 틀림 시각, MOSI 대조와 기록 공백을 적는 스크립트
"""usage: python3 count_weekend.py <folder of this run>   (reads logs/weekend.log,
logs/vcp_weekend.txt.xz, logs/usb_kernel.txt; prints counts.txt).
The board clock was set to 2021-03-29 and has no link to the PC clock. The offset is fitted
here: after the VCP gap every transfer gives one VCP line, so the VCP lines after a PC time T
are the transfers after T - offset (LONG lines give the transfer count every 1000). Board
times below are given as PC times with the offset measured over ssh on 2026-11-21 (board and PC
epoch read three times: 50.3 s, round trip 0.78 s; the board shows UTC, the PC KST), 10 h 0 min
50.3 s; the fit must agree with it within 1.5 s. The board prints whole seconds, so a board
time t stands for t to t + 1 s and its PC time for t + 50.3 s to t + 51.3 s."""
import bisect, datetime as dt, lzma, os, re, statistics, sys
F = sys.argv[1]
DAY = dt.datetime(2026, 11, 20) - dt.datetime(2021, 3, 29)     # the date: the run began on 2026-11-20
LOG = open(os.path.join(F, "logs", "weekend.log")).read()
vts = []
with lzma.open(os.path.join(F, "logs", "vcp_weekend.txt.xz"), "rt", encoding="utf-8") as f:
    for raw in f:
        if "SPI 32 bytes" in raw:
            vts.append(dt.datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S"))
pts = [(dt.datetime.strptime(m[1] + " " + m[2], "%Y-%m-%d %H:%M:%S"), int(m[3]))
       for m in re.finditer(r"LONG (\S+) (\S+) n=(\d+) ok", LOG)]
e = re.search(r"LONG_END (\S+) (\S+) n=(\d+)", LOG)
pts.append((dt.datetime.strptime(e[1] + " " + e[2], "%Y-%m-%d %H:%M:%S"), int(e[3])))
def board_at(n):
    for (a, na), (b, nb) in zip(pts, pts[1:]):
        if na <= n <= nb:
            return a + dt.timedelta(seconds=(n - na) * (b - a).total_seconds() / (nb - na))
fit = []
for h in range(18, 14 + 24):                      # PC 2026-11-20 18:00 to 11-21 13:00, after the gap
    T = dt.datetime(2026, 11, 20) + dt.timedelta(hours=h)
    left = len(vts) - bisect.bisect_left(vts, T)
    fit.append((T - board_at(pts[-1][1] - left) - DAY).total_seconds())
MEASURED = 36050.3
assert all(abs(x - MEASURED) <= 1.5 for x in fit), fit
OFF = DAY + dt.timedelta(seconds=MEASURED)
print(f"board-to-PC offset fitted at {len(fit)} hours: 10 h + {min(fit) - 36000:.1f} to {max(fit) - 36000:.1f} s;"
      f" measured over ssh 10 h + {MEASURED - 36000:.1f} s, used (an offset of exactly 10 h would leave"
      f" {len(vts) - bisect.bisect_left(vts, dt.datetime(2026, 11, 20, 16, 40, 39))} VCP lines after 16:40:39 against"
      f" {pts[-1][1] - round(next(n for t, n in pts if t + DAY + dt.timedelta(hours=10) >= dt.datetime(2026, 11, 20, 16, 40, 39)))} or fewer transfers)\n")
want = list(range(32))
pc = lambda d, t: dt.datetime.strptime(d + " " + t, "%Y-%m-%d %H:%M:%S") + OFF
show = lambda t: t.strftime("%Y-%m-%d %H:%M:%S.") + str(t.microsecond // 100000)

def shift(got):
    """'late k': got is the 256 bits of 00..1f moved k bits earlier in the stream (each
    byte read k samples late, 00 02 04 .. for k = 1); 'early k' the other way."""
    g, w = int.from_bytes(bytes(got), "big"), int.from_bytes(bytes(want), "big")
    for k in range(1, 17):
        if g >> k == w & ((1 << (256 - k)) - 1):
            return f"late {k}"
        if g & ((1 << (256 - k)) - 1) == w >> k:
            return f"early {k}"
    return "other"


shifts = {}
# MAP: 20 runs per DIVI x SMP; DIFF lines classified by their shift against 00..1f
mp = {}
for l in open(os.path.join(F, "logs", "weekend.log")):
    m = re.match(r"MAP d(\d) smp(\d) run (\d+) (.*) (OK|DIFF)$", l.strip())
    if m:
        k = (int(m[1]), int(m[2])); mp.setdefault(k, [0, 0, 0])
        mp[k][0] += 1; mp[k][1] += m[5] == "OK"
        got = [int(x, 16) for x in m[4].split()] if m[4] != "TIMEOUT" else None
        assert (got == want) == (m[5] == "OK")
        mp[k][2] += got is None
        if got and got != want:
            shifts.setdefault(f"d{k[0]} smp{k[1]}", []).append(shift(got))
ms = re.search(r"MAP_START (\S+) (\S+)", LOG)
print(f"MAP (MISO, 32 bytes 00..1f), from {show(pc(ms[1], ms[2]))} PC time; the MOSI side of MAP is not judged")
print("| SCK | SMP 0 | SMP 1 | SMP 2 | SMP 3 |")
for divi in (4, 2, 1):
    print(f"| {50 / (2 * divi):g} MHz (DIVI {divi}) | " + " | ".join(
        f"{mp[(divi, s)][1]}/{mp[(divi, s)][0]}" for s in range(4)) + " |")
print("MAP timeouts", sum(v[2] for v in mp.values()))
for key, v in shifts.items():
    print(f"  wrong at {key}: " + ", ".join(f"{x} x{v.count(x)}" for x in sorted(set(v))))

# LONG: 12.5 MHz SMP 1
log = open(os.path.join(F, "logs", "weekend.log")).read()
st = re.search(r"LONG_START (\S+) (\S+)", log); en = re.search(r"LONG_END (\S+) (\S+) n=(\d+) ok=(\d+)", log)
t0, t1 = pc(st[1], st[2]), pc(en[1], en[2]); n, ok = int(en[3]), int(en[4])
bad = []
for m in re.finditer(r"LONG_BAD (\S+) n=(\d+) (.*)", log):
    # the LONG_BAD time has no date: the date of the first LONG line after it
    bad.append((m[1], int(m[2]), m[3]))
day0 = st[1]
badt = [pc(day0, b[0]) if pc(day0, b[0]) >= t0 else pc(day0, b[0]) + dt.timedelta(days=1) for b in bad]
print(f"\nLONG (SCK 12.5 MHz, SMP 1): {show(t0)} to {show(t1)} PC time ({(t1 - t0).total_seconds() / 3600:g} h)")
print(f"transfers {n}, right {ok}, wrong {n - ok}, LONG_BAD lines {len(bad)}, timeouts {sum(b[2] == 'TIMEOUT' for b in bad)}")
assert n - ok == len(bad)
for (tm, k, v), t in zip(bad, badt):
    print(f"  {show(t)}  n={k}  {v[:47]}...  {shift([int(x, 16) for x in v.split()])}")
print(f"wrong transfers between {show(min(badt))} and {show(max(badt))} ({(max(badt) - min(badt)).total_seconds():g} s); outside it: 0")
cad = []
prev = None
for m in re.finditer(r"LONG (\S+) (\S+) n=(\d+) ok=(\d+)", log):
    t = pc(m[1], m[2]); cad.append((t - prev).total_seconds() if prev else 0); prev = t
print(f"LONG lines every 1000 transfers: {len(cad)}, longest interval {max(cad):g} s")

# USB hub events on the PC
ev = [l.split()[0] for l in open(os.path.join(F, "logs", "usb_kernel.txt")) if re.search(r"usb 1-3\.4: USB disconnect", l)]
print("\nUSB hub 1-3.4 (with the ST-LINK of the NUCLEO) disconnected at", ", ".join(ev))
for e in ev:
    te = dt.datetime.strptime(e[:19], "%Y-%m-%dT%H:%M:%S")
    print(f"  {te}: first wrong transfer {(te - min(badt)).total_seconds() - 1:.1f} to {(te - min(badt)).total_seconds():.1f} s before, last {(max(badt) - te).total_seconds():.1f} to {(max(badt) - te).total_seconds() + 1:.1f} s after;"
          f" wrong transfers within 10 min: {sum(abs((t - te).total_seconds()) <= 600 for t in badt)}")

# MOSI: the G474's VCP lines
exp = "SPI 32 bytes: " + " ".join("%02x" % b for b in b"SU SPI 12.5 MHz from the PE chip")
lines = right = blank = 0; diff = []; logger = []; prev = None; gaps = []; first = last = None
with lzma.open(os.path.join(F, "logs", "vcp_weekend.txt.xz"), "rt", encoding="utf-8") as f:
    for i, raw in enumerate(f, 1):
        raw = raw.rstrip("\n"); t = dt.datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S"); rest = raw[20:]
        if rest.startswith("LOGGER"):
            logger.append(raw); continue
        if rest == "":
            blank += 1; continue
        assert "SPI 32 bytes: " in rest, raw
        lines += 1; first = first or t; last = t
        if prev and (t - prev).total_seconds() > 60: gaps.append((prev, t))
        prev = t
        if rest == exp: right += 1
        else: diff.append((i, raw))
print(f"\nMOSI (VCP lines 'SPI 32 bytes: ...', PC time): first {first}, last {last}")
print(f"lines {lines}, equal to 'SU SPI 12.5 MHz from the PE chip' {right}, other {len(diff)}; empty lines {blank}; logger lines {len(logger)}")
for i, raw in diff:
    print(f"  line {i}: {raw}")
print(f"lines in the first second ({first}): {sum(1 for t in vts if t == first)}, read at once when the logger opened")
for a, b in gaps:
    print(f"gap without lines: {a} to {b} ({(b - a).total_seconds():g} s)")
print(f"LONG transfers {n} minus VCP lines {lines}: {n - lines}")
for l in logger:
    print("  " + l)
