#!/usr/bin/env python3
# 공개 beacon 값으로 아직 없는 빠른 프로토콜 5 개의 성질(배선, 역할, 속도, 부호화, 검사식, 특징 둘)을 뽑는 도구(heldout/invented/draw_features.py 의 사본에 표와 수의 범위만 바꿈). 난수 흐름과 라운드 계산은 tools/heldout.py 의 것을 그대로 씀
"""Lottery of the features of the fast invented protocols (rule invented-fast-v1). Python 3, no other package, no network.

  draw_features.py commit  --draw-utc T [-o FILE]       the commitment: hashes of the table and of this tool, the beacon round
  draw_features.py draw    COMMITMENT --randomness HEX [--signature HEX] [-o FILE]
                                                        the features of all protocols from the beacon value
  draw_features.py verify  RECORD                       draws again from the record's beacon value and compares, offline
  draw_features.py show    RECORD ID                    the text of one protocol's features, as its author gets it
  draw_features.py selftest                             checks the draw on fixed inputs

Rule invented-fast-v1:
  seed    = SHA-256("invented-fast-v1|" + table_sha256 + "|" + round + "|" + randomness), hex in lower case
  stream  = the word stream of tools/heldout.py (rule heldout-v1), from that seed
  uniform = one of n: a word x is used only if x < 2^64 - (2^64 mod n); the result is x mod n
  There is one protocol per row of the axis "shape", in file order. For each one, in this order: role, rate, code, order,
  end, check, first twist, second twist (from the ones left), each uniform over the rows of the axis that go with the shape,
  in file order; then the numbers: bits before a stuffed bit 3 to 7, CRC width of 8, 11, 12 or 16, CRC polynomial (the middle
  bits uniform, highest and lowest bit 1), CRC start value all zeros or all ones, CRC input order, shift register length 7,
  9, 11 or 15 and its second tap (uniform over 1 to length - 1). All numbers are drawn for every protocol; a protocol uses
  those that its features name.
"""
import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import heldout as H  # noqa: E402

RULE = "invented-fast-v1"
TABLE = "heldout/invented_fast/features.tsv"
TOOL = "heldout/invented_fast/draw_features.py"
CHAIN = dict(name="drand", chain_hash="8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce", genesis_time=1595431050, period=30)
AXES = ("role", "rate", "code", "order", "end", "check")


def read_table(path):
    rows = [l.rstrip("\n").split("\t") for l in open(path, encoding="utf-8") if l.strip() and not l.startswith("#")]
    if rows[0] != ["axis", "id", "shapes", "text"] or any(len(r) != 4 for r in rows):
        raise SystemExit(f"{path}: not the expected table")
    t = {}
    for axis, i, shapes, text in rows[1:]:
        t.setdefault(axis, []).append((i, None if shapes in ("*", "-") else shapes.split(","), text))
    return t


def uniform(g, n):
    limit = (1 << 64) - ((1 << 64) % n)
    x = next(g)
    while x >= limit:
        x = next(g)
    return x % n


def draw(table, table_sha256, rnd, randomness):
    bytes.fromhex(randomness)
    g = H.words(hashlib.sha256(f"{RULE}|{table_sha256.lower()}|{int(rnd)}|{randomness.lower()}".encode()).digest())
    out = []
    for shape, _, _ in table["shape"]:
        fits = lambda axis: [i for i, s, _ in table[axis] if s is None or shape in s]
        p = {"id": "inv_" + shape.lower(), "shape": shape}
        for axis in AXES:
            c = fits(axis)
            p[axis] = c[uniform(g, len(c))]
        c = fits("twist")
        first = c.pop(uniform(g, len(c)))
        p["twists"] = [first, c[uniform(g, len(c))]]
        p["stuff_after"] = 3 + uniform(g, 5)
        w = (8, 11, 12, 16)[uniform(g, 4)]
        p["crc"] = {"width": w, "poly": hex(1 | uniform(g, 1 << (w - 1)) << 1), "start": ("zeros", "ones")[uniform(g, 2)],
                    "input": ("most significant bit first", "least significant bit first")[uniform(g, 2)]}
        n = (7, 9, 11, 15)[uniform(g, 4)]
        p["scrambler"] = {"length": n, "taps": [n, 1 + uniform(g, n - 1)]}
        out.append(p)
    return out


def commitment(draw_utc):
    r = H.round_at_or_after(H.parse_utc(draw_utc).timestamp(), CHAIN["genesis_time"], CHAIN["period"])
    t = os.path.join(ROOT, TABLE)
    return {"rule": RULE, "table": TABLE, "table_sha256": H.sha256_file(t), "protocols": len(read_table(t)["shape"]),
            "tool": TOOL, "tool_sha256": H.sha256_file(os.path.join(ROOT, TOOL)),
            "stream_tool": "tools/heldout.py", "stream_tool_sha256": H.sha256_file(os.path.join(ROOT, "tools/heldout.py")),
            "beacon": dict(CHAIN, url=f"https://api.drand.sh/{CHAIN['chain_hash']}/public/{r}"),
            "draw_utc": draw_utc, "round": r, "round_utc": H.iso(H.round_time(r, CHAIN["genesis_time"], CHAIN["period"]))}


def check(c):
    now = commitment(c["draw_utc"])
    return [f"{k}: {c.get(k)!r} in the commitment, {now[k]!r} here" for k in now if c.get(k) != now[k]]


def write(obj, path):
    s = json.dumps(obj, indent=1) + "\n"
    if path:
        open(path, "w", encoding="utf-8").write(s)
        print(f"wrote {path}, sha256 {hashlib.sha256(s.encode()).hexdigest()}")
    else:
        sys.stdout.write(s)


def show(p, table):
    text = lambda axis, i: next(t for j, _, t in table[axis] if j == i)
    lines = [f"Protocol {p['id']}", "", "- Wires: " + text("shape", p["shape"])]
    lines += [f"- {n}: {text(a, p[a])}" for n, a in (("Role of the chip", "role"), ("Speed", "rate"), ("Bits on the wire", "code"), ("Bit order", "order"), ("End of a frame", "end"), ("Check", "check"))]
    lines += ["- Special feature: " + text("twist", t) for t in p["twists"]]
    what = {"nrzi0": "A stuffed zero follows {} ones in a row.", "nrzi1": "A stuffed one follows {} zeros in a row.", "plain": "A stuffed bit of the opposite value follows {} equal bits in a row."}.get(p["code"])
    if what:
        lines.append("- " + what.format(p["stuff_after"]))
    if p["check"] in ("crc", "crcinv", "two"):
        c = p["crc"]
        lines.append(f"- Cyclic redundancy check: {c['width']} bits, polynomial {c['poly']} (without the highest term), start value all {c['start']}, input {c['input']}.")
    if "scr" in p["twists"]:
        s = p["scrambler"]
        lines.append(f"- Shift register: {s['length']} bits, new bit = exclusive or of stages {s['taps'][0]} and {s['taps'][1]}.")
    return "\n".join(lines)


def selftest():
    t = read_table(os.path.join(ROOT, TABLE)); h = "00" * 32; bad = []
    a = draw(t, h, 1, "11" * 32)
    if a != draw(t, h, 1, "11" * 32): bad.append("not deterministic")
    if a == draw(t, h, 2, "11" * 32): bad.append("the round does not matter")
    count = {}
    for r in range(3000):
        for p in draw(t, h, r, "22" * 32):
            for axis in AXES:
                fit = [i for i, s, _ in t[axis] if s is None or p["shape"] in s]
                if p[axis] not in fit: bad.append(f"{p['shape']} drew {axis} {p[axis]}")
                count.setdefault((p["shape"], axis), {}).setdefault(p[axis], 0); count[p["shape"], axis][p[axis]] += 1
            if p["twists"][0] == p["twists"][1] or any(s is not None and p["shape"] not in s for i, s, _ in t["twist"] if i in p["twists"]): bad.append(f"{p['shape']} twists {p['twists']}")
            c = p["crc"]; v = int(c["poly"], 16)
            if not v & 1 or v >> c["width"] or not 1 <= p["scrambler"]["taps"][1] < p["scrambler"]["length"] or not 3 <= p["stuff_after"] <= 7: bad.append("numbers out of range")
    for (shape, axis), c in count.items():
        n = len([1 for i, s, _ in t[axis] if s is None or shape in s])
        if len(c) != n or any(abs(v - 3000 / n) > 5 * (3000 / n) ** 0.5 for v in c.values()): bad.append(f"{shape} {axis} not uniform: {c}")
    print("\n".join(dict.fromkeys(bad)) or f"SELFTEST PASS ({len(a)} protocols, 3000 draws)")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("commit"); p.add_argument("--draw-utc", required=True); p.add_argument("-o", "--output")
    p = sp.add_parser("draw"); p.add_argument("commitment"); p.add_argument("--randomness", required=True); p.add_argument("--signature"); p.add_argument("-o", "--output")
    p = sp.add_parser("verify"); p.add_argument("record")
    p = sp.add_parser("show"); p.add_argument("record"); p.add_argument("id")
    sp.add_parser("selftest")
    a = ap.parse_args()
    table = read_table(os.path.join(ROOT, TABLE))
    if a.cmd == "selftest":
        raise SystemExit(selftest())
    if a.cmd == "commit":
        return write(commitment(a.draw_utc), a.output)
    if a.cmd == "show":
        rec = json.load(open(a.record, encoding="utf-8"))
        return print(show(next(p for p in rec["protocols"] if p["id"] == a.id), table))
    rec = json.load(open(a.record if a.cmd == "verify" else a.commitment, encoding="utf-8"))
    c = rec["commitment"] if a.cmd == "verify" else rec
    bv = rec["beacon_value"] if a.cmd == "verify" else {"round": c["round"], "randomness": a.randomness.lower(), "signature": (a.signature or "").lower()}
    bad = check(c)
    if bv["round"] != c["round"]:
        bad.append(f"beacon round {bv['round']}, the commitment fixed {c['round']}")
    if bv.get("signature") and hashlib.sha256(bytes.fromhex(bv["signature"])).hexdigest() != bv["randomness"].lower():
        bad.append("the randomness is not the SHA-256 of the signature")
    got = draw(table, c["table_sha256"], bv["round"], bv["randomness"])
    if a.cmd == "verify" and got != rec["protocols"]:
        bad.append("the protocols of the record are not those of the draw")
    if bad:
        print("\n".join("FAIL " + b for b in bad)); raise SystemExit(1)
    if a.cmd == "verify":
        return print(f"VERIFY PASS ({len(got)} protocols, round {c['round']} of {c['round_utc']})")
    write({"commitment": c, "beacon_value": bv, "protocols": got}, a.output)


if __name__ == "__main__":
    main()
