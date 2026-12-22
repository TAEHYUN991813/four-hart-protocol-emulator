# 차등 시험이 실제로 실행한 명령, 플래그 결과, 분기, stall, 두 hart 동시 접근을 세는 기능 커버리지
"""Functional coverage of the differential test.

The machine calls exec() after every instruction it runs (completed or stalled), mem() for
every load and store and host_push() for every byte the host offers. Bins are tuples; the
goal is the set of bins in GOALS (reachable outcomes only), and missing() lists the bins
not hit yet. Counts are kept so the table in docs/iss.md can show how often each was hit.
"""
from collections import Counter

from .isa import NOT_MODELED, ROWS

# Flag results (Z, C) each flag-writing instruction can produce. sub/cmp/cmpi cannot give
# Z=1 with C=1 (equal operands never borrow). Instructions that keep C list Z only.
ZC_ALL = {(0, 0), (0, 1), (1, 0), (1, 1)}
ZC_SUB = {(0, 0), (0, 1), (1, 0)}
FLAG_GOALS = {
    "addi": ZC_ALL, "add": ZC_ALL, "shl": ZC_ALL, "shr": ZC_ALL,
    "cmpi": ZC_SUB, "sub": ZC_SUB, "cmp": ZC_SUB,
    "mov": {0, 1}, "and": {0, 1}, "or": {0, 1}, "xor": {0, 1}, "test": {0, 1},
    "shin": {0, 1}, "shin.lsb": {0, 1},
    "rxb.nb": {0, 1}, "txb.nb": {0, 1}, "rxb": {0}, "txb": {0},
    "waitp.to": {0, 1}, "waitp.to.frz": {0, 1}, "rxwait": {1},
    # waitp2.to: Z=1 only on a timeout, and then C=0 (C = 1: the second pin woke it)
    "waitp2.to": {(0, 0), (0, 1), (1, 0)},
    # extended instructions: a result of 0 with C=1 is possible for all but par (parity of 0
    # is 0)
    "adc": ZC_ALL, "sbc": ZC_ALL, "cpc": ZC_ALL, "rlc": ZC_ALL, "rrc": ZC_ALL,
    "par": {(0, 0), (0, 1), (1, 0)},
}
KEEPS_C = {"mov", "and", "or", "xor", "test", "shin", "shin.lsb", "rxb.nb", "txb.nb", "rxb",
           "txb", "waitp.to", "waitp.to.frz", "rxwait"}
BRANCHES = ("jz", "jnz", "jc", "jnc", "djnz")
CARRY_IN = ("adc", "sbc", "cpc", "rlc", "rrc")  # instructions that read C
DRIVES = ("rel", "low", "high")  # a hart's drive of one pin
STALLS = ("twait", "waitp", "waitp2", "rxb", "txb")
# First and last byte of every region of the load/store map, and the last absolute address.
ADDR_EDGES = (0x00, 0x1F, 0x20, 0x7F, 0x9F, 0xA0, 0xFF)


def _goals():
    g = set()
    for row in ROWS:
        # the tick generator's rows (int6) are goals of the tick runs only (TICK_GOALS), the
        # shift unit's (int7) of the shift unit runs only (SU_GOALS)
        if row.name not in NOT_MODELED and row.group not in ("tick", "su"):
            g.add(("op", row.name))
    for name, combos in FLAG_GOALS.items():
        for zc in combos:
            g.add(("flags", name, zc))
    for b in BRANCHES:
        g |= {("branch", b, "taken"), ("branch", b, "not")}
    for s in STALLS:
        g.add(("stall", s))
    for n in range(1, 9):
        g |= {("crc", "msb", n), ("crc", "lsb", n)}
    g |= {("twait", "late"), ("twait", "ontime_at_once"), ("twait", "ontime_after_stall"),
          ("waitp.to", "timeout_after_stall"), ("waitp.to", "match_after_stall"),
          ("waitp.frz", "match"),
          # waitp2: woken by the first pin, the second or both in one tick, right away or
          # after waiting, and the timeout after waiting
          ("waitp2", "a"), ("waitp2", "b"), ("waitp2", "ab"), ("waitp2", "a_after_stall"),
          ("waitp2", "b_after_stall"), ("waitp2", "timeout_after_stall"),
          ("waitp2.frz", "match"),
          ("timer", "tset0"), ("timer", "tset1"), ("timer", "tsetr"), ("timer", "read_frozen"),
          ("timer", "read_counting")}
    for kind in ("ld", "st"):
        for mode, regions in (("abs", ("dm_lo", "fb")), ("ind", ("dm_lo", "fb", "dm_hi"))):
            for reg in regions:
                g.add(("mem", kind, mode, reg))
    for kind in ("ld", "st"):
        for addr in ADDR_EDGES:
            g.add(("addr", kind, addr))
    g |= {("pin", "od_release"), ("pin", "od_drive_low"), ("pin", "pushpull")}
    for name in CARRY_IN:
        g |= {("carry_in", name, 0), ("carry_in", name, 1)}
    g |= {("jtab", "first"), ("jtab", "later")}
    g |= {("tpre", n) for n in range(8)}
    g |= {("twait", "late_prescaled"), ("twait", "ontime_prescaled"),
          ("waitp.to", "timeout_prescaled"), ("timer", "read_prescaled")}
    # The drive of a pin by the hart that just wrote it, against the other hart's drive of
    # the same pin (docs/dual_role.md): all nine pairs, so low against high is in it.
    g |= {("pin2", a, b) for a in DRIVES for b in DRIVES}
    g |= {("host", "push_ok"), ("host", "push_dropped_full"), ("host", "pause_resume"),
          ("host", "soft_reset_while_running")}  # the last two are counted by the test bench
    g |= {("2hart", e) for e in (
        "st_then_ld_same_addr_next_clock", "ld_then_st_same_addr_next_clock",
        "st_both_same_addr_adjacent", "txb_both_adjacent", "rxb_both_adjacent",
        "pins_both_adjacent", "crc_both_adjacent", "one_stalls_other_runs",
        "both_stalled_adjacent", "call_while_other_in_sub")}
    return g


GOALS = _goals()
# Goals of a run whose programs use the tick generator (tools/peiss/gen.py, tick=True).
TICK_GOALS = {("op", r.name) for r in ROWS if r.group == "tick"} | {
    ("stall", "twait.f"), ("twait.f", "tick"), ("twait.f.nb", "tick"), ("twait.f.nb", "none")}
# Goals of a run whose programs use the shift unit (gen.py su=True): every form done by the
# owner, refused (.nb) and stalled (blocking), and the forms of the hart that does not own it.
SU_GOALS = {("op", r.name) for r in ROWS if r.group == "su"} | {
    ("stall", "pbread"), ("stall", "pbwrite")} | {
    (r.name, o) for r in ROWS if r.group == "su" for o in ("done", "other")} | {
    ("pbread.nb", "refused"), ("pbwrite.nb", "refused")}
PIN_WRITERS = {"low", "high", "rel", "shout", "shout.lsb", "shout.od", "shout.lsb.od", "wrp",
               "woe"}


class Coverage:
    def __init__(self):
        self.hits = Counter()
        self._last = None      # (clock, hart, row name, stalled) of the previous instruction
        self._last_mem = None  # (clock, hart, kind, addr)
        self._stalled = [None, None]  # pc of a stall in the hart's previous tick
        self._in_sub = [False, False]

    def exec(self, m, h, row, args, stall):
        name = row.name
        hits = self.hits
        hits[("op", name)] += 1
        prev_stall_pc = self._stalled[h.id]
        self._stalled[h.id] = h.pc if stall else None
        if stall:
            hits[("stall", stall)] += 1
        else:
            if name in FLAG_GOALS:
                key = int(h.z) if name in KEEPS_C else (int(h.z), int(h.c))
                hits[("flags", name, key)] += 1
            if name in BRANCHES:
                hits[("branch", name, m.outcome)] += 1
            after_stall = prev_stall_pc == h.pc
            if name in CARRY_IN:
                hits[("carry_in", name, int(m.c_in))] += 1
            if name in ("twait.f", "twait.f.nb"):
                hits[(name, m.outcome)] += 1
            if row.group == "su":
                hits[(name, m.outcome)] += 1
            if name == "twait":
                if m.outcome == "late":
                    hits[("twait", "late")] += 1
                else:
                    hits[("twait", "ontime_after_stall" if after_stall else "ontime_at_once")] \
                        += 1
                if h.psc:
                    hits[("twait", ("late" if m.outcome == "late" else "ontime") + "_prescaled")] \
                        += 1
            elif name.startswith("waitp2"):
                hits[("waitp2", m.outcome)] += 1
                if after_stall:
                    hits[("waitp2", m.outcome + "_after_stall")] += 1
                if ".frz" in name and m.outcome != "timeout":
                    hits[("waitp2.frz", "match")] += 1
            elif name.startswith("waitp"):
                if ".to" in name and after_stall:
                    hits[("waitp.to", m.outcome + "_after_stall")] += 1
                if ".to" in name and m.outcome == "timeout" and h.psc:
                    hits[("waitp.to", "timeout_prescaled")] += 1
                if ".frz" in name and m.outcome == "match":
                    hits[("waitp.frz", "match")] += 1
            elif name in ("crc", "crc.lsb"):
                hits[("crc", "lsb" if name == "crc.lsb" else "msb", args[1])] += 1
            elif name == "tset":
                if args[0] in (0, 1):
                    hits[("timer", f"tset{args[0]}")] += 1
            elif name == "tsetr":
                hits[("timer", "tsetr")] += 1
            elif name in ("tgeth", "tgetl"):
                hits[("timer", "read_frozen" if h.frz else "read_counting")] += 1
                if h.psc:
                    hits[("timer", "read_prescaled")] += 1
            elif name == "tpre":
                hits[("tpre", args[0])] += 1
            elif name == "jtab":
                hits[("jtab", "first" if h.r[args[0]] == 0 else "later")] += 1
            elif name in ("ld", "st", "ld[]", "st[]"):
                hits[("mem", name[:2], "ind" if name.endswith("]") else "abs", m.outcome)] += 1
            elif name.startswith("shout") or name in ("low", "high", "rel"):
                pin = args[-1]
                hits[("pin2", self._drive(h, pin), self._drive(m.harts[1 - h.id], pin))] += 1
                if name == "rel" or (".od" in name and h.oe >> pin & 1 == 0):
                    hits[("pin", "od_release")] += 1
                elif ".od" in name:
                    hits[("pin", "od_drive_low")] += 1
                else:
                    hits[("pin", "pushpull")] += 1
            elif name in ("call", "ret"):
                self._in_sub[h.id] = name == "call"
                if name == "call" and self._in_sub[1 - h.id]:
                    hits[("2hart", "call_while_other_in_sub")] += 1
        last = self._last
        if last is not None and last[0] == m.clock - 1 and last[1] != h.id:
            lname, lstall = last[2], last[3]
            if not stall and not lstall:
                if name in ("txb", "txb.nb") and lname in ("txb", "txb.nb") \
                        and m.outcome == "sent":
                    hits[("2hart", "txb_both_adjacent")] += 1
                if name in ("rxb", "rxb.nb") and lname in ("rxb", "rxb.nb") \
                        and m.outcome == "got":
                    hits[("2hart", "rxb_both_adjacent")] += 1
                if name in PIN_WRITERS and lname in PIN_WRITERS:
                    hits[("2hart", "pins_both_adjacent")] += 1
                if name.startswith("crc") and lname.startswith("crc"):
                    hits[("2hart", "crc_both_adjacent")] += 1
            if lstall and not stall:
                hits[("2hart", "one_stalls_other_runs")] += 1
            if lstall and stall:
                hits[("2hart", "both_stalled_adjacent")] += 1
        self._last = (m.clock, h.id, name, bool(stall))

    @staticmethod
    def _drive(h, pin):
        if not h.oe >> pin & 1:
            return "rel"
        return "high" if h.out >> pin & 1 else "low"

    def mem(self, clock, hart, kind, addr):
        if addr in ADDR_EDGES:
            self.hits[("addr", kind, addr)] += 1
        last = self._last_mem
        if last is not None and last[0] == clock - 1 and last[1] != hart and last[3] == addr:
            if last[2] == "st" and kind == "ld":
                self.hits[("2hart", "st_then_ld_same_addr_next_clock")] += 1
            elif last[2] == "ld" and kind == "st":
                self.hits[("2hart", "ld_then_st_same_addr_next_clock")] += 1
            elif last[2] == "st" and kind == "st":
                self.hits[("2hart", "st_both_same_addr_adjacent")] += 1
        self._last_mem = (clock, hart, kind, addr)

    def host_push(self, accepted):
        self.hits[("host", "push_ok" if accepted else "push_dropped_full")] += 1

    def merge(self, other):
        self.hits.update(other.hits)

    def missing(self):
        return sorted((g for g in GOALS if self.hits[g] == 0), key=str)

    def done(self):
        return not self.missing()

    def summary(self):
        hit = sum(1 for g in GOALS if self.hits[g])
        return f"{hit}/{len(GOALS)} goal bins"

    def table(self):
        """Rows (group, bin, hits) of the goal bins, for the report."""
        rows = []
        for g in sorted(GOALS, key=str):
            rows.append((g[0], " ".join(str(x) for x in g[1:]), self.hits[g]))
        return rows
