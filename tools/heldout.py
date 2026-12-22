#!/usr/bin/env python3
# 봉인 held-out 후보 목록을 해시하고 공개 beacon 값으로 프로토콜을 뽑고 결과 기록을 오프라인으로 검증하는 도구
"""Sealed held-out draw for docs/flexibility.md (rule heldout-v1). Python 3, no other package,
no network: every beacon value is given on the command line or read from a record.

  heldout.py hash      LIST                          sha256 and ids of a candidate list
  heldout.py round     --draw-utc T --genesis G --period P
                                                     first beacon round at or after T
  heldout.py commit    LIST --k K --draw-utc T --chain-hash H --genesis G --period P [-o FILE]
                                                     the commitment to publish before the freeze
  heldout.py draw      COMMITMENT --randomness HEX [--round R] [--signature HEX] [-o FILE]
                                                     picks from the beacon value; a record to fill
  heldout.py seal      --salt S ID...                sha256 that seals picks chosen by a person
  heldout.py verify    RECORD [--git]                checks a filled record, offline
  heldout.py selftest                                checks the draw on fixed inputs

Rule heldout-v1:
  seed   = SHA-256("heldout-v1|" + list_sha256 + "|" + round + "|" + randomness), hex in lower case
  stream = SHA-256(seed || counter as 8 bytes big-endian), counter 0, 1, ...; 64-bit big-endian words
  draw k = partial Fisher-Yates over the candidate ids in file order; each index uniform by
           rejection (a word x is used only if x < 2^64 - (2^64 mod n))
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import subprocess
import sys

RULE = "heldout-v1"
OUTCOMES = ("pass", "partial", "fail", "not started")
TOOL = os.path.abspath(__file__)


def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def read_ids(path):
    """Candidate ids in file order: the first column of every line that is not a comment,
    after the header line."""
    ids, header = [], None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            cols = line.split("\t")
            if header is None:
                header = cols
                if cols[0] != "id":
                    raise SystemExit(f"{path}: first line after the comments must be the header")
                continue
            if len(cols) != len(header):
                raise SystemExit(f"{path}: {cols[0]!r} has {len(cols)} columns, header {len(header)}")
            ids.append(cols[0])
    if len(set(ids)) != len(ids):
        raise SystemExit(f"{path}: an id appears twice")
    return ids


def parse_utc(text):
    t = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise SystemExit(f"{text}: give the time zone, for example 2027-01-04T00:00:00Z")
    return t.astimezone(dt.timezone.utc)


def round_at_or_after(t_unix, genesis, period):
    """drand numbering: round 1 is emitted at the genesis time, round r at genesis + (r-1)*period."""
    if t_unix <= genesis:
        return 1
    return math.ceil((t_unix - genesis) / period) + 1


def round_time(r, genesis, period):
    return genesis + (r - 1) * period


def seed_of(list_sha256, rnd, randomness):
    text = f"{RULE}|{list_sha256.lower()}|{int(rnd)}|{randomness.lower()}"
    return hashlib.sha256(text.encode()).digest()


def words(seed):
    ctr = 0
    while True:
        block = hashlib.sha256(seed + ctr.to_bytes(8, "big")).digest()
        for i in range(0, 32, 8):
            yield int.from_bytes(block[i:i + 8], "big")
        ctr += 1


def draw(ids, k, list_sha256, rnd, randomness):
    if not 1 <= k <= len(ids):
        raise SystemExit(f"k = {k} with {len(ids)} candidates")
    bytes.fromhex(randomness)  # must be hex
    items = list(ids)
    g = words(seed_of(list_sha256, rnd, randomness))
    for j in range(k):
        n = len(items) - j
        limit = (1 << 64) - ((1 << 64) % n)
        x = next(g)
        while x >= limit:
            x = next(g)
        r = j + x % n
        items[j], items[r] = items[r], items[j]
    return items[:k]


def iso(t_unix):
    return dt.datetime.fromtimestamp(t_unix, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cmd_hash(a):
    ids = read_ids(a.list)
    print(f"sha256 {sha256_file(a.list)}")
    print(f"candidates {len(ids)}: {' '.join(ids)}")


def cmd_round(a):
    t = parse_utc(a.draw_utc).timestamp()
    r = round_at_or_after(t, a.genesis, a.period)
    print(f"round {r} at {iso(round_time(r, a.genesis, a.period))}")


def cmd_commit(a):
    ids = read_ids(a.list)
    t = parse_utc(a.draw_utc).timestamp()
    r = round_at_or_after(t, a.genesis, a.period)
    c = {
        "rule": RULE,
        "list": a.list,
        "list_sha256": sha256_file(a.list),
        "candidates": len(ids),
        "k": a.k,
        "tool": "tools/heldout.py",
        "tool_sha256": sha256_file(TOOL),
        "beacon": {
            "name": "drand",
            "chain_hash": a.chain_hash,
            "genesis_time": a.genesis,
            "period": a.period,
            "url": f"https://api.drand.sh/{a.chain_hash}/public/{r}",
        },
        "draw_utc": a.draw_utc,
        "round": r,
        "round_utc": iso(round_time(r, a.genesis, a.period)),
    }
    if not 1 <= a.k <= len(ids):
        raise SystemExit(f"k = {a.k} with {len(ids)} candidates")
    out = json.dumps(c, indent=2) + "\n"
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(out)
        print(f"wrote {a.output}, sha256 {hashlib.sha256(out.encode()).hexdigest()}")
    else:
        sys.stdout.write(out)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check_commitment(c, problems, base="."):
    if c.get("rule") != RULE:
        problems.append(f"rule {c.get('rule')!r}, this tool is {RULE}")
    lp = os.path.join(base, c["list"])
    if not os.path.exists(lp):
        problems.append(f"list {lp} not found")
        return None
    h = sha256_file(lp)
    if h != c["list_sha256"]:
        problems.append(f"list sha256 {h} differs from the commitment {c['list_sha256']}")
    th = sha256_file(TOOL)
    if th != c.get("tool_sha256"):
        problems.append(f"tools/heldout.py sha256 {th} differs from the commitment {c.get('tool_sha256')}")
    b = c["beacon"]
    t = parse_utc(c["draw_utc"]).timestamp()
    r = round_at_or_after(t, b["genesis_time"], b["period"])
    if r != c["round"]:
        problems.append(f"round {c['round']} in the commitment, {r} computed from draw_utc")
    ids = read_ids(lp)
    if len(ids) != c["candidates"]:
        problems.append(f"{len(ids)} candidates, the commitment says {c['candidates']}")
    return ids


def cmd_draw(a):
    c = load_json(a.commitment)
    problems = []
    ids = check_commitment(c, problems)
    rnd = a.round if a.round is not None else c["round"]
    if rnd != c["round"]:
        problems.append(f"round {rnd} given, the commitment fixed {c['round']}")
    if a.signature and hashlib.sha256(bytes.fromhex(a.signature)).hexdigest() != a.randomness.lower():
        problems.append("randomness is not SHA-256 of the signature")
    if problems or ids is None:
        for p in problems:
            print("FAIL:", p)
        raise SystemExit(1)
    picks = draw(ids, c["k"], c["list_sha256"], rnd, a.randomness)
    rec = {
        "commitment": c,
        "beacon_value": {"round": rnd, "randomness": a.randomness.lower(),
                         "signature": (a.signature or "").lower()},
        "picks": picks,
        "freeze": {"tag": "TODO", "commit": "TODO", "tag_utc": "TODO", "src_digest": "TODO"},
        "public_anchor": "TODO: where and when the commitment was public before round_utc",
        "results": [dict(id=p, outcome="not started", started_utc="", first_pass_utc="",
                         hours="", firmware=[], words="", tests="", controls="", board="",
                         commits=[], failures=[]) for p in picks],
    }
    out = json.dumps(rec, indent=2) + "\n"
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(out)
        print(f"wrote {a.output}")
    print("picks:", " ".join(picks))


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True)


def cmd_verify(a):
    rec = load_json(a.record)
    problems, notes = [], []
    c = rec["commitment"]
    ids = check_commitment(c, problems)
    method = rec.get("method", "beacon")
    if method == "chosen":
        verify_chosen(rec, c, ids, problems, notes)
    else:
        verify_beacon(rec, c, ids, problems, notes)
    fz = rec.get("freeze", {})
    try:
        tag_t = parse_utc(fz["tag_utc"]).timestamp()
        limit = rec.get("chosen_utc") if method == "chosen" else c["round_utc"]
        if tag_t >= parse_utc(limit).timestamp():
            problems.append(f"freeze {fz['tag_utc']} is not before the draw {limit}")
    except (KeyError, ValueError, TypeError, SystemExit):
        problems.append("freeze.tag_utc (or chosen_utc) missing or not a UTC time")
    notes.append("times from git are set by whoever commits; check the public anchor by hand: "
                 + str(rec.get("public_anchor")))
    check_results(rec, fz, a.git, problems)
    for n in notes:
        print("NOTE:", n)
    for p in problems:
        print("FAIL:", p)
    print("verify:", "FAIL" if problems else "PASS")
    raise SystemExit(1 if problems else 0)


def seal_of(salt, picks):
    return hashlib.sha256((salt + "\n" + "\n".join(picks) + "\n").encode()).hexdigest()


def cmd_seal(a):
    print(f"sealed_sha256 {seal_of(a.salt, a.ids)}")


def verify_chosen(rec, c, ids, problems, notes):
    picks = rec.get("picks", [])
    notes.append(f"picks chosen by a person ({rec.get('chooser', 'chooser not named')}), "
                 "weaker than the beacon: the chooser knows the design")
    if len(picks) != c["k"] or len(set(picks)) != len(picks):
        problems.append(f"{len(picks)} picks, distinct required, k = {c['k']}")
    if ids is not None and not set(picks) <= set(ids):
        problems.append(f"picks not in the list: {sorted(set(picks) - set(ids))}")
    if rec.get("sealed_sha256"):
        if seal_of(rec.get("salt", ""), picks) != rec["sealed_sha256"]:
            problems.append("picks and salt do not give sealed_sha256")
    else:
        notes.append("no sealed_sha256: the picks were not sealed before they were revealed")


def verify_beacon(rec, c, ids, problems, notes):
    bv = rec["beacon_value"]
    if bv["round"] != c["round"]:
        problems.append(f"beacon round {bv['round']}, the commitment fixed {c['round']}")
    if bv.get("signature"):
        if hashlib.sha256(bytes.fromhex(bv["signature"])).hexdigest() != bv["randomness"].lower():
            problems.append("randomness is not SHA-256 of the signature")
        notes.append("the BLS signature itself is not checked here (needs the drand public key and a "
                     "BLS library, see docs/flexibility.md)")
    else:
        notes.append("no signature recorded: the randomness is taken as given")
    if ids is not None:
        picks = draw(ids, c["k"], c["list_sha256"], bv["round"], bv["randomness"])
        if picks != rec["picks"]:
            problems.append(f"picks {rec['picks']} differ from the draw {picks}")


def check_results(rec, fz, use_git, problems):
    seen = {r.get("id") for r in rec.get("results", [])}
    for p in rec.get("picks", []):
        if p not in seen:
            problems.append(f"no result entry for {p}")
    for r in rec.get("results", []):
        if r.get("outcome") not in OUTCOMES:
            problems.append(f"{r.get('id')}: outcome {r.get('outcome')!r} not one of {OUTCOMES}")
        if r.get("outcome") in ("pass", "partial") and not r.get("commits"):
            problems.append(f"{r.get('id')}: {r['outcome']} without commits")
        if r.get("outcome") == "fail" and not r.get("failures"):
            problems.append(f"{r.get('id')}: fail without a failure entry")
        if use_git and r.get("commits"):
            tag = fz.get("tag")
            for cm in r["commits"]:
                d = git("diff", "--name-only", tag, cm, "--", "src", "macro")
                if d.returncode != 0:
                    problems.append(f"{r['id']}: git diff {tag} {cm} failed: {d.stderr.strip()}")
                elif d.stdout.strip():
                    problems.append(f"{r['id']}: {cm} changes frozen files: {d.stdout.split()}")


# Fixed inputs for selftest. The randomness is an arbitrary test value, not a beacon output.
ST_IDS = [f"p{i:02d}" for i in range(28)]
ST_SHA = hashlib.sha256(b"selftest list").hexdigest()
ST_RAND = hashlib.sha256(b"selftest randomness").hexdigest()
# The draw of 6 at round 1000 from the inputs above. Changing the rule changes this vector,
# so a changed tool cannot pass for heldout-v1.
ST_VECTOR = ["p04", "p26", "p27", "p18", "p20", "p21"]


def cmd_selftest(a):
    bad = 0
    picks = draw(ST_IDS, 6, ST_SHA, 1000, ST_RAND)
    again = draw(ST_IDS, 6, ST_SHA, 1000, ST_RAND)
    other = draw(ST_IDS, 6, ST_SHA, 1001, ST_RAND)
    print("picks", " ".join(picks))
    checks = [
        ("same inputs give the same picks", picks == again),
        ("another round gives other picks", picks != other),
        ("picks are distinct candidates", len(set(picks)) == 6 and set(picks) <= set(ST_IDS)),
        ("picks match the stored vector", ST_VECTOR == picks),
        ("round 1 at genesis", round_at_or_after(100, 100, 3) == 1),
        ("round just after genesis", round_at_or_after(101, 100, 3) == 2),
        ("round on a period boundary", round_at_or_after(106, 100, 3) == 3),
        ("round time inverse", round_time(round_at_or_after(1000, 100, 3), 100, 3) >= 1000),
    ]
    # uniformity: first pick over many seeds, each candidate within 4 sigma of the mean
    n, trials = 7, 7000
    counts = [0] * n
    for i in range(trials):
        counts[int(draw([str(j) for j in range(n)], 1, ST_SHA, i, ST_RAND)[0])] += 1
    mean, sd = trials / n, math.sqrt(trials * (1 / n) * (1 - 1 / n))
    checks.append(("first pick roughly uniform", all(abs(x - mean) < 4 * sd for x in counts)))
    for name, ok in checks:
        print("PASS" if ok else "FAIL", name)
        bad += not ok
    print("selftest:", "FAIL" if bad else "PASS")
    raise SystemExit(1 if bad else 0)



def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("hash"); p.add_argument("list"); p.set_defaults(f=cmd_hash)
    p = sp.add_parser("round")
    p.add_argument("--draw-utc", required=True); p.add_argument("--genesis", type=int, required=True)
    p.add_argument("--period", type=int, required=True); p.set_defaults(f=cmd_round)
    p = sp.add_parser("commit"); p.add_argument("list"); p.add_argument("--k", type=int, required=True)
    p.add_argument("--draw-utc", required=True); p.add_argument("--chain-hash", required=True)
    p.add_argument("--genesis", type=int, required=True); p.add_argument("--period", type=int, required=True)
    p.add_argument("-o", "--output"); p.set_defaults(f=cmd_commit)
    p = sp.add_parser("draw"); p.add_argument("commitment"); p.add_argument("--randomness", required=True)
    p.add_argument("--round", type=int); p.add_argument("--signature"); p.add_argument("-o", "--output")
    p.set_defaults(f=cmd_draw)
    p = sp.add_parser("seal"); p.add_argument("--salt", required=True); p.add_argument("ids", nargs="+")
    p.set_defaults(f=cmd_seal)
    p = sp.add_parser("verify"); p.add_argument("record"); p.add_argument("--git", action="store_true")
    p.set_defaults(f=cmd_verify)
    p = sp.add_parser("selftest"); p.set_defaults(f=cmd_selftest)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
