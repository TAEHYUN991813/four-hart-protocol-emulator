# clock phase 시험의 판정기 출력에서 표와 문장에 쓸 수를 꺼내고 영어 구절로 바꾸는 함수들 (build_evidence_phase.py 와 apply_phase_docs.py 가 함께 씀)
import re

CLOCKS = (1125, 2250, 3000, 4500, 5000, 5500)


def mhz(khz):
    s = f"{khz / 1000:.3f}".rstrip("0")
    return s + "0" if s.endswith(".") else s


def enum(items):
    items = [str(x) for x in items]
    return ", ".join(items[:-1]) + " and " + items[-1] if len(items) > 1 else "".join(items)


def clocks_of(n):
    return f"{n} clock{'' if n == 1 else 's'} ({20 * n} ns)"


class Facts:
    """What judge_phase.py printed: rows[name] = dict(role, verdict, text, pairs [(n, wrong)], ends [(lo, hi, offset)]); common["rows" or "every"] = (ranges, latest first, earliest last)."""

    def __init__(self, judge):
        self.rows, pairs, ends, self.common = {}, {}, {}, {}
        for line in judge.split("\n"):
            w = line.split()
            if line.startswith("COUNT common "):
                self.common[w[2]] = tuple(map(int, w[3:6]))
            elif line.startswith("COUNT ") and w[2] == "pairs":
                pairs.setdefault(w[1], []).append((int(w[3]), int(w[5])))
            elif line.startswith("COUNT ") and w[3] != "flipped":
                ends.setdefault(w[1], []).append(tuple(map(int, w[3:6])))
            m = re.match(r"ROW (\S+) \[(\w+)\] (PASS|FAIL): (.*)$", line)
            if m:
                self.rows[m[1]] = dict(role=m[2], verdict=m[3], text=m[4], pairs=pairs.get(m[1], []), ends=ends.get(m[1], []))
        self.judge = re.search(r"^PHASE_JUDGE (PASS|FAIL)$", judge, re.M)[1]

    def count(self, name):
        """(wrong reads, reads) of all runs of a row"""
        p = self.rows[name]["pairs"] if name in self.rows else []
        return sum(w for _, w in p), sum(n for n, _ in p)

    def cell(self, prog, phase, khz):
        w, n = self.count(f"{prog}_p{phase}_{khz}")
        return f"{w:,} of {n:,}" if n else "no count"

    def ends(self, phase, khz):
        r = self.rows.get(f"tuned_p{phase}_{khz}")
        return r["ends"][0] if r and r["ends"] else None

    def total(self, prefix):
        c = [self.count(n) for n in self.rows if n.startswith(prefix)]
        return sum(w for w, _ in c), sum(n for _, n in c)

    def one_offset(self, which="rows"):
        """Is there one offset inside all ranges? In words, with its size."""
        n, first, last = self.common[which]
        what = f"all {'twelve' if n == 12 else n} ranges"
        if last < first:
            return f"no single setting lies inside {what}; it misses by {clocks_of(first - last)}: the latest range begins at {first:+d}, the earliest ends at {last:+d}"
        k = last - first + 1
        if k == 1:
            return f"one single setting ({first:+d}) lies inside {what}, with no clock to spare"
        return f"{k} settings ({first:+d} to {last:+d}) lie inside {what}"

    def missed(self):
        """[(row, reason in words)] for every row that did not pass"""
        out = []
        for name, r in self.rows.items():
            if r["verdict"] == "PASS":
                continue
            w, n = self.count(name)
            m = re.fullmatch(r"(tuned|fixed)_p(\d)_(\d+)", name)
            where = f" at {mhz(int(m[3]))} MHz in phase {m[2]}" if m else ""
            who = "the program that searches first" if name.startswith("tuned") or name == "hidden" else "the fixed setting" if m else f"the control `{name}`"
            if not n:
                why = f"{who} left no complete record{where}"
            elif r["role"] in ("right", "hidden") and w:
                why = f"{who} had {w:,} wrong reads of {n:,}{where}" + (" with the hidden settings" if name == "hidden" else "")
            elif r["role"] == "wrong" and w * 2 < n:
                why = f"{who} had only {w:,} wrong reads of {n:,}{where}, where at least half had to be wrong"
            else:
                why = f"a check of the record failed for {who}{where}"
            out.append((name, why))
        return out
