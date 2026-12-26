# 자기 조정 시험의 판정기 출력에서 표와 문장에 쓸 수를 꺼내고 영어 구절로 바꾸는 함수들 (build_evidence_selftune.py 와 apply_selftune_docs.py 가 함께 씀)
import re

PROGS = {"fall": "waits for the falling clock edge", "rise": "answers at the rising clock edge", "shifter": "lets the chip's shifter answer", "tuned": "measured its host first"}


def mhz(khz):
    s = f"{khz / 1000:.3f}".rstrip("0")
    return s + "0" if s.endswith(".") else s


def enum(items):
    items = [str(x) for x in items]
    return ", ".join(items[:-1]) + " and " + items[-1] if len(items) > 1 else "".join(items)


def at(clocks):
    return enum(mhz(k) for k in clocks) + " MHz"


class Facts:
    """What judge_tune.py printed: rows[name] = dict(role, verdict, failed_check, text, pairs [(n, wrong)], ends [(lo, hi, offset)])."""

    def __init__(self, judge):
        self.rows, pairs, ends = {}, {}, {}
        for line in judge.split("\n"):
            w = line.split()
            if line.startswith("COUNT ") and w[2] == "pairs":
                pairs.setdefault(w[1], []).append((int(w[3]), int(w[5])))
            elif line.startswith("COUNT ") and w[3] != "flipped":
                ends.setdefault(w[1], []).append(tuple(map(int, w[3:6])))
            m = re.match(r"ROW (\S+) \[(\w+)\] (PASS|FAIL|REPORTED)( \(check failed\))?: (.*)$", line)
            if m:
                self.rows[m[1]] = dict(role=m[2], verdict=m[3], failed_check=bool(m[4]), text=m[5], pairs=pairs.get(m[1], []), ends=ends.get(m[1], []))
        self.judge = re.search(r"^TUNE_JUDGE (PASS|FAIL)$", judge, re.M)[1]

    def row(self, prog, khz):
        return self.rows.get(f"{prog}_{khz}")

    def clocks(self, prog):
        """the clocks (kHz) at which a program ran and gave a count, rising"""
        return sorted(int(n.split("_")[1]) for n, r in self.rows.items() if re.fullmatch(prog + r"_\d+", n) and r["pairs"])

    def wrong(self, prog, khz):
        return sum(w for _, w in self.row(prog, khz)["pairs"])

    def good(self, prog, khz):
        """no wrong read in any of its runs, and no check of the judge failed"""
        r = self.row(prog, khz)
        return bool(r and r["pairs"]) and self.wrong(prog, khz) == 0 and not r["failed_check"] and not (r["verdict"] == "FAIL" and r["role"] != "decide_wrong")

    def up_to(self, prog):
        """(highest clock such that it and all lower ones that ran were right, or None; the lowest clock with a wrong read, or None)"""
        best = bad = None
        for k in self.clocks(prog):
            if not self.good(prog, k):
                bad = k
                break
            best = k
        return best, bad

    def cell(self, prog, khz):
        """wrong reads / 2,000 of the first run at this clock; of all runs at it if a later one had a wrong read"""
        r = self.row(prog, khz)
        if not r:
            return "not run"
        n, wrong = r["pairs"][0] if r["pairs"] else (0, 0)
        if any(w for _, w in r["pairs"][1:]):
            n, wrong = map(sum, zip(*r["pairs"]))
        return f"{wrong:,} / {n:,}" if n else "no count"

    def says(self, prog):
        """right at 1.125 MHz and wrong at 2.25 and 3.0 MHz; wrong: at least half of the reads"""
        part = {"right": [], "not always right": [], "wrong": [], "right in its reads, but with a failed check,": []}
        for k in self.clocks(prog):
            w, n = self.wrong(prog, k), sum(c for c, _ in self.row(prog, k)["pairs"])
            part["right" if self.good(prog, k) else "wrong" if w * 2 >= n else "not always right" if w else "right in its reads, but with a failed check,"].append(k)
        return enum(f"{word} at {at(ks)}" for word, ks in part.items() if ks) or "without a count"

    def missed(self):
        """[(row, reason in words)] for every deciding row or control that did not pass"""
        out = []
        for n, r in self.rows.items():
            if r["verdict"] != "FAIL":
                continue
            prog, _, k = n.partition("_")
            wrong, total = sum(w for _, w in r["pairs"]), sum(c for c, _ in r["pairs"])
            clock = f" at {mhz(int(k))} MHz" if k.isdigit() else ""
            if not r["pairs"]:
                why = f"no complete record{clock}"
            elif r["role"] == "decide_right" and wrong:
                why = f"the program that {PROGS[prog]} had {wrong:,} wrong reads of {total:,}{clock}"
            elif r["role"] == "decide_wrong" and wrong * 2 < total:
                why = f"the program that {PROGS[prog]} had {f'only {wrong:,} wrong reads of' if wrong else 'no wrong read in'} {total:,}{clock}, where at least half had to be wrong"
            elif r["role"] == "control_wrong" and wrong * 2 < total:
                why = f"the control with a wrong setting had {f'only {wrong:,} wrong reads of' if wrong else 'no wrong read in'} {total:,}{clock}"
            elif r["role"] == "control_flip" and "turned bit" in r["text"]:
                why = f"the bit turned on purpose did not show as it should{clock}"
            else:
                why = f"a check of the record failed{clock}"
            out.append((n, why))
        return out
