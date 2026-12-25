# PS I2C v2 ADD1 보드 시험(고친 자료 생성기)의 원문(PS 쪽 업체 드라이버 기록, I2C_PATTERN 줄, 보드 프로그램 줄, current, clk)만 읽어 판정기 없이 다시 세는 독립 재계산
"""Independent recount of the PS I2C v2 ADD1 board run (chip eeprom24.pe against the PS I2C0 + iicps, corrected data generator).

Reads only the raw files of the run folder; imports no judge (judge_i2c_v2_add1.py), no board program and not i2c_pattern.py:
the generator and the pattern check of the ADD1 registration are written out here again (one random.Random(seed), 256 draws;
at least 100 distinct values; for each address bit stuck at 0, stuck at 1, inverted, and a one-page shift, the image read through
that wrong address must differ: 25 alias images).
From the PS driver's own log (`> command` / `BM_...` lines of i2c_100k_bm.txt, i2c_400k_bm.txt, c1_bm.txt, c2_bm.txt):
  - detect: the eight one-byte reads at 0x50..0x57, answered (BM_R ok) or not;
  - first read: the wr_rd replies that make the first 256 bytes, against the fill of the run's seed. The registered generator
    (ps_i2c_board.py `fill`) is `[random.Random(seed).randrange(256) for _ in range(256)]`: a new generator for every byte, so the
    fill is ONE byte value repeated 256 times (seed 1 at 100 kHz, 2 at 400 kHz); this recount uses it as written and prints the value;
  - write: the page writes that were acknowledged (BM_W ok) must be 32 pages of 8 bytes that together are the fill of seed + 1000;
    the NACKed tries (BM_W fail / BM_WR fail) are counted as polls;
  - second read: the next 256 bytes read, against what was written.
The chip's own array is read by the board program, not by the PS driver; its comparisons (I2C_CHIP, I2C_PG16) are quoted from
the board program's lines. C1: the PS driver's one 16-byte write at 0x10 (seed 3 + 2000). C2: SDA held low, every detect read
and the read fail.
usage: recount_ps_i2c_v2_add1.py <run folder>
"""
import os, random, re, sys

RUN = sys.argv[1]
L = os.path.join(RUN, "03_logs")


def text(f):
    p = os.path.join(L, f)
    return open(p, errors="replace").read() if os.path.isfile(p) else ""


def fill(seed):
    r = random.Random(seed)                                             # ADD1 (i2c_pattern.py): one generator, 256 draws
    return [r.randrange(256) for _ in range(256)]


def alias_images(data):
    out = []
    for b in range(8):
        m = 1 << b
        for name, f in (("stuck 0", lambda a: a & ~m), ("stuck 1", lambda a: a | m), ("inverted", lambda a: a ^ m)):
            out.append(("bit %d %s" % (b, name), [data[f(a)] for a in range(256)]))
    out.append(("one page shift", [data[(a + 8) % 256] for a in range(256)]))
    return out


def pattern(data):
    al = alias_images(data)
    same = [n for n, img in al if img == data]
    return "%d distinct values, %d alias images, %d of them equal to the data%s" % (len(set(data)), len(al), len(same), (" (" + ", ".join(same) + ")") if same else "")


def pairs(t):
    """(command, reply) of a driver log, in order"""
    out, cmd = [], None
    for l in t.split("\n"):
        if l.startswith("> "):
            cmd = l[2:].strip()
        elif l.startswith("BM_") and cmd is not None:
            out.append((cmd, l.strip())); cmd = None
    return out


def init_line(t):
    m = re.search(r"^BM_INIT .*$", t, re.M)
    return m.group(0) if m else "BM_INIT missing"


def detect(pr):
    row, rest = [], []
    for c, r in pr:
        m = re.match(r"read (5[0-7]) 1$", c)
        if m and len(row) < 8:
            row.append(m.group(1) if r.startswith("BM_R ok") else "--")
        else:
            rest.append((c, r))
    return row, rest


def reads(pr, n):
    """the first n bytes of acknowledged wr_rd replies at the start of pr, the NACKed tries, and what is left"""
    data, polls, i = [], 0, 0
    while i < len(pr) and len(data) < n and pr[i][0].startswith("wr_rd"):
        r = pr[i][1].split()
        if r[:2] == ["BM_WR", "ok"]:
            data += list(bytes.fromhex(r[2]))
        else:
            polls += 1
        i += 1
    return data, polls, pr[i:]


def writes(pr):
    pages, polls, i = {}, 0, 0
    while i < len(pr) and pr[i][0].startswith("write"):
        c, r = pr[i]
        h = c.split()[2]
        if r.startswith("BM_W ok"):
            pages[int(h[:2], 16)] = list(bytes.fromhex(h[2:]))
        else:
            polls += 1
        i += 1
    return pages, polls, pr[i:]


def diff(a, b):
    d = [k for k in range(min(len(a), len(b))) if a[k] != b[k]]
    return "equal" if not d and len(a) == len(b) else "DIFFERENT (%d of %d bytes, lengths %d %d)" % (len(d), min(len(a), len(b)), len(a), len(b))


out = []
for tag, seed in (("100k", 1), ("400k", 2)):
    t = text("i2c_%s_bm.txt" % tag)
    if not t:
        out.append("%s: no driver log" % tag); continue
    board = text("i2c_%s.txt" % tag)
    pr = pairs(t)
    row, pr = detect(pr)
    r1, p1, pr = reads(pr, 256)
    pages, pw, pr = writes(pr)
    r2, p2, pr = reads(pr, 256)
    new = fill(seed + 1000)
    wrote = [v for o in sorted(pages) for v in pages[o]]
    okpages = sorted(pages) == list(range(0, 256, 8)) and all(len(v) == 8 for v in pages.values())
    chipl = re.search(r"^I2C_CHIP .*$", board, re.M)
    out.append("%s: %s" % (tag, init_line(t)))
    out.append("%s: detect 50..57 answered %d of 8 (%s)" % (tag, sum(1 for x in row if x != "--"), " ".join(row)))
    for kind, sd in (("fill", seed), ("written", seed + 1000)):
        m = re.search(r"^I2C_PATTERN %s seed (\d+) ([0-9a-f]+)$" % kind, board, re.M)
        line = list(bytes.fromhex(m.group(2))) if m else []
        out.append("%s: I2C_PATTERN %s seed %s: %s fill(%d); pattern check of fill(%d): %s"
                   % (tag, kind, m.group(1) if m else "missing", "equal to" if line == fill(sd) else "NOT equal to", sd, sd, pattern(fill(sd))))
    out.append("%s: first read %d bytes vs fill(seed %d): %s (NACKed tries %d)" % (tag, len(r1), seed, diff(r1, fill(seed)), p1))
    out.append("%s: write: %d pages acknowledged, %s, data vs fill(seed %d): %s; NACKed tries %d" % (
        tag, len(pages), "32 pages of 8 at 0x00..0xF8" if okpages else "NOT 32 pages of 8", seed + 1000, diff(wrote, new), pw))
    out.append("%s: second read %d bytes vs written: %s (NACKed tries %d)" % (tag, len(r2), diff(r2, new), p2))
    out.append("%s: chip array (board program's line): %s" % (tag, chipl.group(0) if chipl else "missing"))
    wl = re.search(r"^I2C_WRITE .*$", board, re.M)
    out.append("%s: NACKed tries in the whole test (first read + write + second read): %d; the board program's write line (time from its clock): %s"
               % (tag, p1 + pw + p2, wl.group(0) if wl else "missing"))
# C1: one 16-byte message at 0x10
t = text("c1_bm.txt")
if t:
    pr = pairs(t)
    w = [(c, r) for c, r in pr if c.startswith("write")]
    block = fill(3 + 2000)[:16]
    ok = [c for c, r in w if r.startswith("BM_W ok")]
    data = list(bytes.fromhex(ok[0].split()[2][2:])) if ok else []
    off = int(ok[0].split()[2][:2], 16) if ok else -1
    out.append("C1: the PS driver wrote %d byte(s) in one message at 0x%02X, acknowledged: %s; data vs fill(3 + 2000)[:16]: %s; NACKed tries %d"
               % (len(data), off, "yes" if ok else "no", diff(data, block), sum(1 for c, r in w if not r.startswith("BM_W ok"))))
    m = re.search(r"^I2C_PG16 .*$", text("c1.txt"), re.M)
    out.append("C1: chip array (board program's line): %s" % (m.group(0) if m else "missing"))
    out.append("C1: block %d distinct of 16, first 8 vs last 8 %s" % (len(set(block)), "differ in all 8" if all(x != y for x, y in zip(block[:8], block[8:])) else "SAME AT SOME BYTE"))
    m = re.search(r"^I2C_PG16_ROLL .*\(0x10\.\.0x17 ([0-9a-f]{16}), block\[0:8\] ([0-9a-f]{16}), block\[8:16\] ([0-9a-f]{16}); (.*)\)$", text("c1.txt"), re.M)
    if m:
        out.append("C1: board program's I2C_PG16_ROLL: chip 0x10..0x17 = %s, block[8:16] from the generator = %s, block[0:8] = %s -> %s; %s"
                   % (m.group(1), bytes(block[8:]).hex(), bytes(block[:8]).hex(),
                      "the last 8 overwrote the first 8" if m.group(1) == bytes(block[8:]).hex() and m.group(2) == bytes(block[:8]).hex() and m.group(3) == bytes(block[8:]).hex() else "NOT as predicted", m.group(4)))
    else:
        out.append("C1: I2C_PG16_ROLL line missing")
# C2: SDA held low
t = text("c2_bm.txt")
if t:
    pr = pairs(t)
    row, pr = detect(pr)
    rd = [r for c, r in pr if c.startswith("wr_rd")]
    sent = sum(1 for l in t.split("\n") if l.startswith("> wr_rd"))
    tmo = [l.strip() for l in t.split("\n") if l.startswith("BM_TIMEOUT")]
    out.append("C2: SDA held low: detect 50..57 answered %d of 8 (%s); %s; read commands sent %d, replies %d, acknowledged %d"
               % (sum(1 for x in row if x != "--"), " ".join(row), "; ".join(tmo) or "no driver timeout", sent, len(rd),
                  sum(1 for r in rd if r.startswith("BM_WR ok"))))
cur = [l.split("\t") for l in text("current.tsv").split("\n") if l.strip()]
if cur:
    out.append("CURRENT 3.3 V mA: %s (%d samples %s to %s)" % (sorted({int(c[3]) for c in cur}), len(cur), cur[0][1], cur[-1][1]))


def clocks(t):
    return {w[0]: w[4] for w in (x.split() for x in t.split("\n")) if len(w) >= 5 and w[1].isdigit() and w[4].isdigit()}


a, b = text("clk_start.txt"), text("clk_end.txt")
if a and b:
    out.append("CLK start vs end: file %s; clock rows %d %d, rates %s" % ("byte for byte the same" if a == b else "DIFFERENT",
               len(clocks(a)), len(clocks(b)), "same" if clocks(a) == clocks(b) else "DIFFERENT"))
print("\n".join(out))
