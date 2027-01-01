# 공개 난수(drand)에서 처음 보는 프로토콜의 규격(sheet)과 레슨·시험 payload 를 규칙 by-ear-v1 로 뽑고 다시 계산해 확인하는 도구
# SPDX-License-Identifier: Apache-2.0
"""Draws the protocols of rules.md (rule by-ear-v1). Python 3, no other package, no network.

  draw.py commit  --draw-utc T -n N [-o FILE]     the commitment: hashes of rules.md and of the tools, the beacon round
  draw.py draw    COMMITMENT BEACON -o FILE        the record of all protocols; BEACON is the answer of the URL in the commitment
  draw.py verify  RECORD                          draws again from the values in the record and compares, offline. That the
                                                  values are the beacon's own is a second check; verify prints its command
  draw.py show    RECORD ID                       one protocol as text
  draw.py pilot   --seed TEXT -n N -o FILE        a record drawn from a text; it says "pilot" and is for trials only
  draw.py selftest                                checks the draw on fixed inputs

Rule by-ear-v1:
  seed    = SHA-256("by-ear-v1|" + rules_sha256 + "|" + round + "|" + randomness + "|" + number), hex in lower case,
            number = 1, 2, ... of the protocol. Each protocol has its own stream, so none depends on another or on N.
            A pilot has "by-ear-v1|pilot|" + text + "|" + number instead.
  stream  = the word stream of tools/heldout.py (rule heldout-v1), from that seed
  below n = a word x is used only if x < 2^64 - (2^64 mod n); the result is x mod n
  Order   : shape, pins, idle, slot_ns, head, length, mask, check, order, parity, the fields of the code, stuff, start,
            tail, jitter, gap, lesson, speak, understand, damaged, wave_seed. The code below is the exact order.
  slot_ns = 600 * 50^(x / 2^64), rounded to 0.1
  start   : first which kind of the shape's kinds (empty, burst, sync), then its numbers
  payload : first its size, 1 to 10, then its bytes. The lesson takes the eight payloads as they fall. A payload of the
            test (speak, understand, damaged) that this protocol already has, in the lesson or in the test, is drawn again,
            size and bytes, until it is new.

A record is one JSON object: rule, round, randomness, signature, previous_signature, commitment (a pilot: rule, pilot) and
protocols, a list of

  {"id": "e0001", "shape": "clock3", "sheet": {...}, "jitter": 0.03, "gap": 71,
   "lesson": ["8 payloads in hex"], "speak": ["8 more"], "understand": ["8 more"],
   "damaged": [["payload in hex", number of the bit to turn over], ...],   4 pairs, or [] without a check;
                                                                           bit 0 is the highest bit of the first byte
   "wave_seed": 1234567890}                                                for the jitter of the device

A sheet has the fields of rules.md that its code uses, and no others:

  {"pins": [3], "idle": 1, "slot_ns": 2604.2, "head": [165], "length": "none", "mask": 0,
   "check": {"kind": "sum", "cover": "all", "start": 0},
   "order": "lsb", "parity": "even", "stuff": "none", "code": "word", "start": [], "tail": 0, "one": 1, "stop": 2}

  check   "none"; sum, negsum, xor: kind, cover, start; crc8: kind, cover, poly, init, mirror (true or false), xorout;
          crc16: the same and first ("high" or "low")
  stuff   "none" or {"after": 5, "of": "equal"}
  level   one = 0 or 1                 toggle, edges  on = 0 or 1          halves  one = "10" or "01"
  pulse   zero = [a, b], one = [a, b]  pairs          nothing more
  clocked one = 0 or 1, clock = {"idle": 0, "edge": "late"}, select = "none" or {"active": 0, "lead": 2, "trail": 1};
          no start and no tail
All numbers are JSON integers, except slot_ns and jitter.
"""
import argparse
import hashlib
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import heldout as H  # noqa: E402

RULE = "by-ear-v1"
FILES = {"rules": "examples/by_ear/rules.md", "tool": "examples/by_ear/draw.py", "stream_tool": "tools/heldout.py"}
CHAIN = dict(name="drand", chain_hash="8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce", genesis_time=1595431050, period=30)
SHAPES = ("word", "level", "toggle", "halves", "edges", "pulse", "pairs", "clock2", "clock3")


class Dice:
    """Uniform choices from the word stream of one seed."""

    def __init__(self, text):
        self.words = H.words(hashlib.sha256(text.encode()).digest())

    def below(self, n):
        x = next(self.words)
        while x >= (1 << 64) - (1 << 64) % n:
            x = next(self.words)
        return x % n

    def between(self, low, high):
        return low + self.below(high - low + 1)

    def one_of(self, values):
        return values[self.below(len(values))]

    def take(self, values):
        """One of the list, which loses it."""
        return values.pop(self.below(len(values)))


def draw_check(d):
    kind = d.one_of(("none", "sum", "negsum", "xor", "crc8", "crc16"))
    if kind == "none":
        return "none"
    c = {"kind": kind, "cover": d.one_of(("all", "payload"))}
    top = 0xFFFF if kind == "crc16" else 0xFF
    start = lambda: (0, top, None)[d.below(3)]
    value = lambda v: d.below(top + 1) if v is None else v
    if kind in ("sum", "negsum", "xor"):
        c["start"] = value(start())
        return c
    c["poly"] = 2 * d.below((top + 1) // 2) + 1
    c["init"] = value(start())
    c["mirror"] = d.one_of((False, True))
    c["xorout"] = value(start())
    if kind == "crc16":
        c["first"] = d.one_of(("high", "low"))
    return c


def draw_start(d, kinds):
    kind = d.one_of(kinds)
    if kind == "burst":
        return [d.between(4, 16), d.between(2, 8)]
    if kind == "sync":
        return [1] * d.one_of((4, 6, 8, 10, 12)) + [d.between(2, 4), d.between(2, 4)]
    return []


def draw_sheet(d, shape):
    code = "clocked" if shape in ("clock2", "clock3") else shape
    free = list(range(8))
    s = {"pins": [d.take(free) for _ in range({"clock2": 2, "clock3": 3}.get(shape, 1))], "idle": d.below(2)}
    s["slot_ns"] = round(600 * 50 ** (next(d.words) / 2 ** 64), 1)
    s["head"] = [d.below(256) for _ in range(d.below(3))]
    s["length"] = d.one_of(("none", "payload", "rest"))
    s["mask"] = d.between(1, 255) if d.below(2) else 0
    s["check"] = draw_check(d)
    s["order"] = d.one_of(("msb", "lsb"))
    s["parity"] = "none" if code == "pairs" else d.one_of(("none", "even", "odd"))
    own = {}
    if code in ("word", "level", "clocked"):
        own["one"] = d.below(2)
    if code == "word":
        own["stop"] = d.between(1, 2)
    if code in ("toggle", "edges"):
        own["on"] = d.below(2)
    if code == "halves":
        own["one"] = d.one_of(("10", "01"))
    if code == "pulse":
        symbols = [[a, b] for a in range(1, 7) for b in range(1, 7)]
        own["zero"] = d.take(symbols)
        own["one"] = d.take(symbols)
    if code == "clocked":
        own["clock"] = {"idle": d.below(2), "edge": d.one_of(("late", "early"))}
        own["select"] = {"active": d.below(2), "lead": d.between(1, 4), "trail": d.between(1, 4)} if shape == "clock3" else "none"
    s["stuff"] = "none"
    if code in ("level", "toggle"):
        s["stuff"] = {"after": d.between(3, 7), "of": d.one_of(("equal", "ones") if own.get("on") == 0 else ("equal",))}
    s["code"] = code
    if code != "clocked":
        s["start"] = draw_start(d, {"word": ("empty",), "edges": ("empty", "burst", "sync"), "pulse": ("empty", "burst", "sync")}.get(code, ("burst", "sync")))
        zero_too = code == "pairs" or code == "pulse" and own["zero"][0] != own["one"][0]
        s["tail"] = 0 if code == "word" else d.between(0 if zero_too else 1, 4)
    s.update(own)
    return s


def draw_protocol(source, number):
    d = Dice(f"{source}|{number}")
    p = {"id": f"e{number:04d}", "shape": d.one_of(SHAPES)}
    p["sheet"] = draw_sheet(d, p["shape"])
    p["jitter"] = d.below(6) / 100
    p["gap"] = d.between(40, 100)
    payload = lambda: bytes(d.below(256) for _ in range(d.between(1, 10))).hex()
    p["lesson"] = [payload() for _ in range(8)]
    seen = set(p["lesson"])

    def new():
        x = payload()
        while x in seen:
            x = payload()
        seen.add(x)
        return x
    p["speak"] = [new() for _ in range(8)]
    p["understand"] = [new() for _ in range(8)]
    damaged = [new() for _ in range(4 if p["sheet"]["check"] != "none" else 0)]
    p["damaged"] = [[x, d.below(4 * len(x))] for x in damaged]
    p["wave_seed"] = d.below(1 << 32)
    return p


def draw(source, n):
    return [draw_protocol(source, i + 1) for i in range(n)]


def beacon_source(c, randomness):
    if len(bytes.fromhex(randomness)) != 32:
        raise SystemExit("the randomness is 32 bytes in hex")
    return f"{RULE}|{c['rules_sha256']}|{c['round']}|{randomness.lower()}"


def pilot(text, n):
    return {"rule": RULE, "pilot": text, "protocols": draw(f"{RULE}|pilot|{text}", n)}


def commitment(draw_utc, n):
    c = {"rule": RULE, "protocols": n}
    for name, path in FILES.items():
        c[name], c[name + "_sha256"] = path, H.sha256_file(os.path.join(ROOT, path))
    r = H.round_at_or_after(H.parse_utc(draw_utc).timestamp(), CHAIN["genesis_time"], CHAIN["period"])
    c["beacon"] = dict(CHAIN, url=f"https://api.drand.sh/{CHAIN['chain_hash']}/public/{r}")
    c.update(draw_utc=draw_utc, round=r, round_utc=H.iso(H.round_time(r, CHAIN["genesis_time"], CHAIN["period"])))
    return c


def faults(c, bv):
    """What does not fit between a commitment, a beacon value and the files here."""
    now = commitment(c["draw_utc"], c["protocols"])
    bad = [f"{k}: {c.get(k)!r} in the commitment, {now[k]!r} here" for k in now if c.get(k) != now[k]]
    if bv["round"] != c["round"]:
        bad.append(f"beacon round {bv['round']}, the commitment fixed {c['round']}")
    if len(bv.get("signature") or "") != 192 or len(bv.get("previous_signature") or "") != 192:
        bad.append("the beacon value has no signature")
    elif hashlib.sha256(bytes.fromhex(bv["signature"])).hexdigest() != bv["randomness"].lower():
        bad.append("the randomness is not the SHA-256 of the signature")
    return bad


def write(obj, path):
    """JSON with one line for each protocol."""
    s = json.dumps({k: v for k, v in obj.items() if not isinstance(v, list)}, indent=1)
    if isinstance(obj["protocols"], list):
        s = s[:-2] + ',\n "protocols": [\n  ' + ",\n  ".join(json.dumps(p) for p in obj["protocols"]) + "\n ]\n}"
    s += "\n"
    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(s)
        print(f"wrote {path}, sha256 {hashlib.sha256(s.encode()).hexdigest()}")
    else:
        sys.stdout.write(s)


def show(p):
    lines = [f"{p['id']}  {p['shape']}", "", "sheet"] + [f"  {k:8} {json.dumps(v)}" for k, v in p["sheet"].items()]
    lines += ["", f"jitter {p['jitter']} of a slot, silence after a message {p['gap']} slots, wave_seed {p['wave_seed']}"]
    for part in ("lesson", "speak", "understand"):
        lines += ["", part] + ["  " + x for x in p[part]]
    lines += ["", "damaged"] + [f"  {x}  bit {b}" for x, b in p["damaged"]]
    return "\n".join(lines)


# SHA-256 of the 40 protocols that the text "selftest" gives. A change of the rule changes it.
VECTOR = "1a7ed677b91b719bb92d4894e17e8e5705b31e85db92a39d426bd0d730e8ea9d"


def selftest():
    bad = []
    say = lambda ok, text: ok or bad.append(text)
    a = draw("selftest", 40)
    say(hashlib.sha256(json.dumps(a).encode()).hexdigest() == VECTOR, "the draw is not the stored one: " + hashlib.sha256(json.dumps(a).encode()).hexdigest())
    say(a[:7] == draw("selftest", 7), "a protocol depends on how many are drawn")
    say(a[0] != draw("selftest2", 1)[0], "the source does not matter")
    n, count = 6000, {}
    for p in draw("many", n):
        s, c = p["sheet"], p["sheet"]["check"]
        kind = c if c == "none" else c["kind"]
        seen = {"shape": p["shape"], "idle": s["idle"], "heads": len(s["head"]), "length": s["length"], "masked": s["mask"] != 0, "check": kind,
                "order": s["order"], "jitter": p["jitter"], "gap": p["gap"], "data pin": s["pins"][0], "slot third": min(2, int(3 * math.log(s["slot_ns"] / 600, 50)))}
        seen["parity" if s["code"] != "pairs" else "no parity"] = s["parity"]
        if c != "none":
            seen["cover"] = c["cover"]
        if kind in ("crc8", "crc16"):
            seen["mirror"], seen[kind + " init"] = c["mirror"], {0: "0", (0xFFFF if kind == "crc16" else 0xFF): "ones"}.get(c["init"], "any")
            say(c["poly"] & 1 and c["poly"] >> (16 if kind == "crc16" else 8) == 0, f"poly {c['poly']}")
        if s["stuff"] != "none":
            seen["after"] = s["stuff"]["after"]
            if s.get("on") == 0:
                seen["of"] = s["stuff"]["of"]
            else:
                say(s["stuff"]["of"] == "equal", "stuffing after ones where ones make no pause")
        if "start" in s and s["code"] != "word":
            seen[s["code"] + " start"] = "empty" if not s["start"] else "burst" if len(s["start"]) == 2 else "sync"
            say(len(s["start"]) % 2 == 0, "start of odd length")
        if s["code"] == "pulse":
            say(s["zero"] != s["one"], "two equal symbols")
            say(s["tail"] or s["zero"][0] != s["one"][0], "no tail, and two symbols that differ only in the silence")
        for name, v in seen.items():
            count.setdefault(name, {}).setdefault(v, 0)
            count[name][v] += 1
        say(len(set(s["pins"])) == {"clock2": 2, "clock3": 3}.get(p["shape"], 1), "pins")
        say(600 <= s["slot_ns"] <= 30000, f"slot_ns {s['slot_ns']}")
        test = p["speak"] + p["understand"] + [x for x, _ in p["damaged"]]
        say(len(p["lesson"]) == len(p["speak"]) == len(p["understand"]) == 8 and len(p["damaged"]) == (0 if c == "none" else 4), "how many payloads")
        say(len(set(test)) == len(test) and not set(test) & set(p["lesson"]), "a payload of the test is not new")
        say(all(1 <= len(x) // 2 <= 10 for x in test + p["lesson"]) and all(0 <= b < 4 * len(x) for x, b in p["damaged"]), "size of a payload")
    sizes = {"shape": 9, "idle": 2, "heads": 3, "length": 3, "masked": 2, "check": 6, "order": 2, "jitter": 6, "gap": 61, "data pin": 8, "slot third": 3, "parity": 3,
             "no parity": 1, "cover": 2, "mirror": 2, "crc8 init": 3, "crc16 init": 3, "after": 5, "of": 2, "edges start": 3, "pulse start": 3}
    for name, c in count.items():
        want, total = sizes.get(name, 2), sum(c.values())
        say(len(c) == want and all(abs(v - total / want) < 5 * (total / want) ** 0.5 for v in c.values()), f"{name} not uniform: {c}")
    print("\n".join(dict.fromkeys(bad)) or f"SELFTEST PASS ({n} protocols, {len(count)} distributions)")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("commit"); p.add_argument("--draw-utc", required=True); p.add_argument("-n", type=int, required=True); p.add_argument("-o", "--output")
    p = sp.add_parser("draw"); p.add_argument("commitment"); p.add_argument("beacon"); p.add_argument("-o", "--output", required=True)
    p = sp.add_parser("verify"); p.add_argument("record")
    p = sp.add_parser("show"); p.add_argument("record"); p.add_argument("id")
    p = sp.add_parser("pilot"); p.add_argument("--seed", required=True); p.add_argument("-n", type=int, required=True); p.add_argument("-o", "--output", required=True)
    sp.add_parser("selftest")
    a = ap.parse_args()
    if a.cmd == "selftest":
        raise SystemExit(selftest())
    if a.cmd == "commit":
        return write(commitment(a.draw_utc, a.n), a.output)
    if a.cmd == "pilot":
        return write(pilot(a.seed, a.n), a.output)
    with open(a.commitment if a.cmd == "draw" else a.record, encoding="utf-8") as f:
        rec = json.load(f)
    if a.cmd == "show":
        found = [p for p in rec["protocols"] if p["id"] == a.id]
        return print(show(found[0]) if found else f"no protocol {a.id} in {a.record}")
    if a.cmd == "draw":
        with open(a.beacon, encoding="utf-8") as f:
            bv = json.load(f)
        bv = {k: bv[k].lower() if k != "round" else bv[k] for k in ("round", "randomness", "signature", "previous_signature")}
        bad = faults(rec, bv)
        if not bad:
            return write({"rule": RULE, **bv, "commitment": rec, "protocols": draw(beacon_source(rec, bv["randomness"]), rec["protocols"])}, a.output)
    elif "pilot" in rec:
        bad = [] if rec == pilot(rec["pilot"], len(rec["protocols"])) else ["the protocols of the record are not those of the pilot draw"]
        what = f"PILOT, drawn from the text {rec['pilot']!r}, not from a beacon"
    else:
        c = rec["commitment"]
        bad = faults(c, rec)
        if rec["rule"] != RULE or rec["protocols"] != draw(beacon_source(c, rec["randomness"]), c["protocols"]):
            bad.append("the protocols of the record are not those of the draw")
        what = f"round {c['round']} of {c['round_utc']}"
    if bad:
        print("\n".join("FAIL " + b for b in bad))
        raise SystemExit(1)
    print(f"VERIFY PASS ({len(rec['protocols'])} protocols, {what})")
    if "pilot" not in rec:
        b = rec["commitment"]["beacon"]
        print("They follow from the value in the record. That this value is the public beacon's own: compare it with\n"
              f"  {b['url']}\nor check its signature, offline (needs py_ecc):\n"
              f"  python3 tools/beacon_verify.py {a.record} --info heldout/chain_info.json --chain-hash {b['chain_hash']} --round {rec['round']}")


if __name__ == "__main__":
    main()
