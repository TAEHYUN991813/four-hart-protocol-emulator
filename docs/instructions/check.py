# 명령어 카드를 어셈블러와 기준 모델로 확인하고 README 의 표를 만드는 도구
# SPDX-License-Identifier: Apache-2.0
"""python3 docs/instructions/check.py          every card and program on the reference model (tools/peiss), and the tables of README.md
python3 docs/instructions/check.py write    makes the tables of README.md again

test_cards.py runs the same cards on the circuit. Needs Python 3 only.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "..", "tools")
sys.path[:0] = [HERE, TOOLS]
import peasm  # noqa: E402
from cards import CARDS  # noqa: E402
from peiss.machine import Chip  # noqa: E402

REST = {f"r{i}": 0xB0 + i for i in range(8)}    # what a register holds if the card does not say
MARK, FAR, SAVE, MAIN = 7, 512, 0x10, 28        # the pin that frames the example, the label of ljmp, where the results are stored, the first word of a card
PINS = "".join(f".equ P{i}, {i}\n" for i in range(8))              # the names of the pins, as a program gives them
FLAGS = {(0, 0): "ldi r0, 1 / addi r0, 1", (1, 0): "ldi r0, 0 / addi r0, 0",
         (0, 1): "ldi r0, 255 / addi r0, 2", (1, 1): "ldi r0, 255 / addi r0, 1"}    # (Z, C)


def words(text):
    """'r0=44 C=1 P0=z' -> {'r0': 44, 'C': 1, 'P0': 'z'}; every other word is for the reader."""
    return {k: v if v == "z" else int(v, 0) for k, v in re.findall(r"\b(r[0-7]|[ZC]|m\d+|P[0-7]|gpo|gpi|sent)=(z|0b[01]+|0x[0-9A-Fa-f]+|\d+)", text)}


def lines(part):
    return [x.strip() for x in part.split(" / ")] if part else []


SAVES = [f"st r{i}, {SAVE + i}" for i in range(8)]
COMMON = ["jmp main", "went_on:", *SAVES, "ldi r0, 1", "jmp done", "went_there:", *SAVES, "ldi r0, 2",
          "done:", f"st r0, {SAVE + 8}", "ldi r0, 0", "jnz nz", "ldi r0, 2", "nz: jnc nc", "addi r0, 1", f"nc: st r0, {SAVE + 9}", "halt", f".org {MAIN}", "main:"]


def program(card, flags):
    """The program around the example. Words 0 to 27 are the same for every card: they store the registers, the exit and the flags in the memory.
    From word 28 on: start values, the example between two changes of P7."""
    b = words(card["before"])
    z, c = b.get("Z", flags[0]), b.get("C", flags[1])
    start, end = (["low P7"], ["high P7"]) if card.get("mark", True) else ([], [])
    t = [*COMMON, *[f"ldi {r}, {b.get(r, REST[r])}" for r in REST], *lines(card.get("setup")), "st r0, 30",   # r0 is needed for the flags
         *lines(FLAGS[z, c]), "ld r0, 30", "nop", "nop",
         *start, *card["example"], *end, *lines(card.get("probe")), "jmp went_on"]
    if any("there" in x for x in card["example"]):
        t += ([f".org {FAR}"] if card.get("far") else []) + ["there:", *end, "jmp went_there"]
    return PINS + "\n".join(t + lines(card.get("sub"))) + "\n"


def memory(card):
    return {int(k[1:]): v for k, v in words(card["before"]).items() if k[0] == "m"}


def device(card):
    """{pin: level} that the other device drives from the start on; P1=1 in the text means it holds the line."""
    return {int(k[1:]): v for k, v in words(card["before"].split(", then")[0]).items() if k[0] == "P" and k != "P0"}


def judge(card, flags, got):
    """What is wrong with the results of one run. got: saved (the 10 bytes), mem {addr: byte}, out, oe (pins at the end), gpo, sent [bytes],
    start, end (clock numbers of the two changes of P7), p0 [clocks of the changes of P0 in between], halted."""
    if card.get("stops"):
        return [] if got["halted"] and got["end"] is None else ["the hart did not stop"]
    want, b, bad = words(card["after"]), words(card["before"]), []
    free = card.get("free", "").split()
    regs = {**REST, **{k: v for k, v in b.items() if k in REST}, **{k: v for k, v in want.items() if k in REST}}
    for i, v in enumerate(got["saved"][:8]):
        if v != regs[f"r{i}"] and f"r{i}" not in free:
            bad.append(f"r{i} is {v:#04x}, not {regs[f'r{i}']:#04x}")
    goes = 2 if "there" in card["after"] else 1
    if got["saved"][8] != goes:
        bad.append(f"went to exit {got['saved'][8]}, not {goes}")
    zc = {"Z": got["saved"][9] >> 1, "C": got["saved"][9] & 1}
    for k, j in (("Z", 0), ("C", 1)):
        w = want.get(k, b.get(k, flags[j]))
        if zc[k] != w and k not in free:
            bad.append(f"{k} is {zc[k]}, not {w}")
    for k, v in want.items():
        if k[0] == "m" and got["mem"][int(k[1:])] != v:
            bad.append(f"byte {k[1:]} is {got['mem'][int(k[1:])]}, not {v}")
        if k[0] == "P":
            p = int(k[1:])
            now = got["out"] >> p & 1 if got["oe"] >> p & 1 else "z"
            if now != v:
                bad.append(f"{k} is {now}, not {v}")
    if "gpo" in want and got["gpo"] != want["gpo"]:
        bad.append(f"gpo is {got['gpo']:#x}")
    if "sent" in want and got["sent"] != [want["sent"]]:
        bad.append(f"the host got {got['sent']}")
    if card.get("mark", True) and not card.get("launch"):
        took = got["end"] - got["start"]
        ticks = card.get("ticks", len(card["example"]))
        if ticks is not None and took != 2 * (ticks + 1):
            bad.append(f"took {took / 2 - 1} ticks, not {ticks}")
        if "clocks" in card and not card["clocks"][0] <= took <= card["clocks"][1]:
            bad.append(f"took {took} clocks, not {card['clocks']}")
    if "edge" in card and (not got["p0"] or got["p0"][0] - got["start"] != card["edge"]):
        bad.append(f"P0 changed {[x - got['start'] for x in got['p0']]} clocks after the start, not {card['edge']}")
    if "width" in card and (len(got["p0"]) < 2 or not card["width"][0] <= got["p0"][-1] - got["p0"][-2] <= card["width"][1]):
        bad.append(f"P0 changed at {got['p0']}, not with a distance of {card['width']} clocks")
    return bad


def run_model(card, flags):
    """One card on the reference model."""
    w0 = peasm.assemble(program(card, flags))[0]
    w1 = peasm.assemble("\n".join(lines(card.get("core1", "halt"))))[0]
    shm = [0] * 1024
    for a, v in memory(card).items():
        shm[a] = v
    m = Chip(w0, w1, shm0=shm)
    oe = out = 0
    for p, v in device(card).items():
        oe, out = oe | 1 << p, out | v << p
    gpi, todo, host = words(card["before"]).get("gpi", 0), list(card.get("device", [])), list(card.get("host", []))
    got = dict(start=None, end=None, p0=[], sent=[])
    m.step(soft_rst=True, run=0, ext_out=out, ext_oe=oe, gpi=gpi)
    last = (1, 1)
    for _ in range(6000):
        if got["start"] is not None:
            for d in [d for d in todo if m.clock - got["start"] >= d[0]]:
                todo.remove(d)
                out = out & ~(1 << d[1]) | d[2] << d[1]
        push = host.pop(0) if host and got["start"] is not None and m.clock - got["start"] > 60 else None
        popped = m.step(run=0b0101, ext_out=out, ext_oe=oe, gpi=gpi, host_push=push, host_pop=True)
        if popped is not None:
            got["sent"].append(popped)
        bus = m.bus(out, oe)
        now = (bus >> MARK & 1, bus & 1)
        if now[0] != last[0]:
            got["start" if not now[0] else "end"] = m.clock
        if now[1] != last[1] and got["start"] is not None and (got["end"] is None or card.get("late")):
            got["p0"].append(m.clock)
        last = now
        if m.harts[0].halted:
            break
    for _ in range(4):
        popped = m.step(run=0b0101, ext_out=out, ext_oe=oe, gpi=gpi, host_pop=True)
        if popped is not None:
            got["sent"].append(popped)
    core = m.cores[0]
    got.update(saved=core.shm[SAVE:SAVE + 10], mem=core.shm, out=m.pin_out, oe=m.pin_oe, gpo=core.gpo, halted=m.harts[0].halted)
    return got


# ---- the three programs: (file, start of the memory, where the result is, the result)
def _sum(d): return list(sum(d).to_bytes(2, "little"))


LIST = [100, 200, 50, 7]
PROGRAMS = [("sum.pe", [len(LIST), *LIST], _sum(LIST)), ("sum.pe", [1, 9], _sum([9])), ("sum.pe", [15, *[255] * 15], _sum([255] * 15)),
            ("largest.pe", [len(LIST), *LIST], [max(LIST)]), ("largest.pe", [3, 9, 9, 250], [250]), ("largest.pe", [1, 0], [0]),
            ("multiply.pe", [200, 123], list((200 * 123).to_bytes(2, "little"))), ("multiply.pe", [255, 255], list((255 * 255).to_bytes(2, "little"))),
            ("multiply.pe", [0, 77], [0, 0])]


def source(name):
    with open(os.path.join(HERE, name), encoding="utf8") as f:
        return f.read()


def run_program(name, mem):
    """Runs a program on the model; returns (memory, [(pc, registers and flags before the instruction)], ticks)."""
    m = Chip(peasm.assemble(source(name))[0], [1], shm0=mem + [0] * (1024 - len(mem)))
    m.step(soft_rst=True, run=0)
    h, steps = m.harts[0], []
    while not h.halted and len(steps) < 5000:
        if m.clock % 2:
            steps.append((h.pc, list(h.r), int(h.z), int(h.c)))
        m.step(run=1)
    return m.cores[0].shm, steps


# ---- the tables of README.md
def code(s): return "`" + s + "`"


def nice(text):
    """'r0=200 r1=100' -> two lines, 'r0 = 200' and 'r1 = 100', that do not break inside; text stays."""
    text = re.sub(r"\bm(\d+)=", r"byte&nbsp;\1=", text)
    text = re.sub(r"(?<=[0-9A-Fz]),? (?=(?:r[0-7]|[ZC]|byte&nbsp;\d+|P[0-7]|gpo|gpi|sent)=)", "<br>", text)
    text = re.sub(r"(?<=\d),? (?=goes to there|then )", "<br>", text)
    return re.sub(r"(?<=\w)=(?=[\w])", "&nbsp;=&nbsp;", text)


def example(c):
    """The lines of an example, each with its word. The label there is word 20 and twice word 30 (600 for ljmp and lcall)."""
    shown = c["example"] + [x for x in lines(c.get("sub")) if x[0] != "."]
    far = c["name"].startswith("l") and c["name"][1:5] in ("jmp ", "call")
    out = []
    for x in shown:
        if x.startswith("twice:"):
            out.append(f".org {600 if far else 30}")
        out.append(x)
    if any("there" in x for x in c["example"]):
        out += [f".org {600 if far else 20}", "there: nop"]
    at, k = {}, 0
    for x in out:                              # the word number of each shown line: one word a line
        if x.startswith(".org"):
            k = int(x[5:])
        else:
            at[x], k = k, k + 1
    ws = peasm.assemble(PINS + "\n".join(out) + "\n")[0]
    return "<br>".join(("...<br>" if x.startswith("twice:") else "") + f"{code(x)} {ws[at[x]]:04X}" for x in shown)


def table(title):
    out, on, idiom = [], False, title == "Lines that belong together"
    for c in CARDS:
        if "group" in c:
            on = c["group"] == title
            if on and idiom:
                out += ["| To do this | Write | Before | After |", "|---|---|---|---|"]
            elif on:
                out += [c["text"], "", "| Instruction | What it does | Example&nbsp;and&nbsp;its&nbsp;word | Before | After | Use it for |", "|---|---|---|---|---|---|"]
        elif on:
            after = nice(c["after"]) + (f"<br>({c['note']})" if c.get("note") else "")
            before = "<br>".join(x for x in (nice(c["before"]), c.get("given")) if x)
            if idiom:
                row = c["name"], "<br>".join(code(x) for x in c["example"]), before, after
            else:
                ex = f"in [{c['see']}](../../firmware/{c['see']})" if c.get("see") else example(c)
                name, _, operands = c["name"].partition(" ")       # a long name may break after the first word only
                gap = " " if len(c["name"]) > 12 else "\u00a0"
                row = code((name + gap + operands.replace(" ", "\u00a0")).strip()), c["does"], ex, before, after, c["use"]
            out.append("| " + " | ".join(row).replace("  ", " ") + " |")
    return "\n".join(out)


def listing(name):
    """Address, word, its four groups of bits, the line and its comment."""
    text = source(name)
    ws = peasm.assemble(text)[0]
    out = ["| Address | Word | In bits | Line of the program | What it does |", "|---|---|---|---|---|"]
    k = 0
    for raw in text.splitlines():
        line, _, note = raw.partition(";")
        if line.strip():
            w = ws[k]
            b = f"{w:016b}"
            out.append(f"| {k} | `{w:04X}` | `{b[:4]} {b[4:8]} {b[8:12]} {b[12:]}` | {code(' '.join(line.split()))} | {note.strip()} |")
            k += 1
    assert k == len(ws)
    return "\n".join(out)


def rounds():
    """The registers of sum.pe each time the loop ends."""
    labels = peasm.assemble(source("sum.pe"))[1]
    last = labels["next"] + 4
    out = ["| Round | `r4`, the byte | `r1` x 256 + `r0`, the sum | `C` after `add` | `r2`, the address | `r3`, bytes left |", "|---|---|---|---|---|---|"]
    mem, steps = run_program("sum.pe", PROGRAMS[0][1])
    n = 0
    for i, (pc, r, z, c) in enumerate(steps):
        if pc == last:
            n += 1
            after_add = steps[i - 2][3]
            nr = steps[i + 1][1]
            out.append(f"| {n} | {nr[4]} | {nr[1]} x 256 + {nr[0]} = {nr[1] * 256 + nr[0]} | {after_add} | {nr[2]} | {nr[3]} |")
    return "\n".join(out) + f"\n\nThe whole program takes {len(steps)} instructions, one tick each: {len(steps) * 40 / 1000:g} us."


def page():
    """README.md with every generated part made again."""
    with open(os.path.join(HERE, "README.md"), encoding="utf8") as f:
        text = f.read()

    def part(m):
        kind, _, arg = m.group(1).partition(" ")
        body = {"cards": table, "listing": listing, "rounds": lambda _: rounds()}[kind](arg)
        return f"<!-- made by check.py: {m.group(1)} -->\n{body}\n<!-- end -->"
    return text, re.sub(r"<!-- made by check\.py: ([^>]*?) -->\n.*?<!-- end -->", part, text, flags=re.S)


def mnemonics():
    """Every instruction name that tools/peasm.py takes, read from its tables and its text."""
    names = set(peasm.SYS) | set(peasm.SYS_RD) | set(peasm.ALU) | set(peasm.BR) | set(peasm.PIN_REG) | set(peasm.CRC_RR) | set(peasm.CRC_RD) | set(peasm.ALU_C) | set(peasm.ROT_C)
    with open(os.path.join(TOOLS, "peasm.py"), encoding="utf8") as f:
        text = f.read()
    for a in re.findall(r'\bm == "(\w+)"', text):
        names.add(a)
    for a in re.findall(r"\bm in \(([^)]*)\)", text):
        names |= set(re.findall(r'"(\w+)"', a))
    return names


def main():
    if sys.argv[1:] == ["write"]:
        new = page()[1]
        with open(os.path.join(HERE, "README.md"), "w", encoding="utf8") as f:
            f.write(new)
        print("tables written")
        return 0
    bad = runs = 0
    todo = [c for c in CARDS if "name" in c]
    for c in todo:
        if c.get("model", True) and c["example"]:
            for flags in FLAGS:
                wrong = judge(c, flags, run_model(c, flags))
                runs += 1
                bad += bool(wrong)
                if wrong:
                    print(f"WRONG {c['name']} with Z, C = {flags}: {'; '.join(wrong)}")
    for name, mem, want in PROGRAMS:
        got = run_program(name, list(mem))[0][16:16 + len(want)]
        runs += 1
        if got != want:
            bad += 1
            print(f"WRONG {name} {mem}: {got}, not {want}")
    have = {c["name"].split()[0].split(".")[0] for c in todo if not c.get("idiom")}
    missing = mnemonics() - have
    if missing:
        bad += 1
        print("no card for", *sorted(missing))
    old, new = page()
    if old != new:
        bad += 1
        print("the tables of README.md are not those of the cards: python3 docs/instructions/check.py write")
    print(f"{len(todo)} cards for the {len(mnemonics())} instructions of the assembler, {runs} runs on the model, {bad} wrong")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
