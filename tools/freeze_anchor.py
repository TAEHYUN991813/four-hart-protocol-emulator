#!/usr/bin/env python3
# 동결 기록의 OpenTimestamps 증명이 닿는 비트코인 블록 시각을 추첨 round 시각과 비교해, git tag 시각 없이 동결 시점을 확인하는 검사 도구
"""Freeze anchor check: the time of the RTL freeze from the Bitcoin block of the freeze record's
OpenTimestamps proof, not from the date of a git tag.

  freeze_anchor.py check [--record R] [--ots P] [--tag TAG] [--blocks FILE] [--margin-h H]
  freeze_anchor.py selftest

A git tag's date is set by whoever makes the tag, and the tag of a repository published later
(a single commit) is younger than the draw. The record heldout/freeze_record_v1.json names the
frozen digest, the src/ and macro/ trees, the judges and the held-out commitment; its proof
heldout/freeze_record_v1.json.ots fixes the record's bytes in a Bitcoin block. `check` passes when

  1. the proof's file digest is the SHA-256 of the record,
  2. at TAG (default rtl-freeze-v1) the digest of src/ and macro/ (tools/freeze_check.py
     manifest), the src/ and macro/ trees, the judges and the commitment file have the hashes
     the record names, and the commitment's round_utc is the record's,
  3. at least one Bitcoin attestation of the proof gives the merkle root of its block, and
  4. that block's time plus the margin is before the round's time (default 2 h: a miner may
     set a block's time earlier than the moment it was mined, down to the median time of the
     11 blocks before it, so the block time alone is not an upper bound).

Block headers come from the blockstream.info explorer, or from --blocks, a JSON file
{"<height>": {"merkle_root": "<hex>", "time": <unix seconds>}} read from any other source.
Exit 0 PASS, 1 FAIL, 3 PENDING (no Bitcoin attestation yet: run `ots upgrade` on a copy of the
proof first). Needs the OpenTimestamps Python package (pip install opentimestamps-client).
tools/heldout.py is not changed: its hash is in the commitment and in the record.
"""
import argparse
import datetime
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))


def utc(s):
    return datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp()


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git_bytes(rev, path):
    r = subprocess.run(["git", "-C", ROOT, "show", f"{rev}:{path}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def git_tree(rev, path):
    r = subprocess.run(["git", "-C", ROOT, "rev-parse", f"{rev}:{path}"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def proof_attestations(ots_bytes):
    """(file digest hex, [(height, merkle root hex)]) of a detached proof; pending ones are left out."""
    try:
        from opentimestamps.core.timestamp import DetachedTimestampFile
        from opentimestamps.core.notary import BitcoinBlockHeaderAttestation
        from opentimestamps.core.serialize import BytesDeserializationContext
    except ImportError:
        sys.exit("needs the OpenTimestamps package: pip install opentimestamps-client")
    dt = DetachedTimestampFile.deserialize(BytesDeserializationContext(ots_bytes))
    atts = sorted({(a.height, msg[::-1].hex()) for msg, a in dt.timestamp.all_attestations()
                   if isinstance(a, BitcoinBlockHeaderAttestation)})
    return dt.file_digest.hex(), atts


def explorer_block(height):
    get = lambda u: urllib.request.urlopen(u, timeout=30).read().decode()
    h = get(f"https://blockstream.info/api/block-height/{height}").strip()
    j = json.loads(get(f"https://blockstream.info/api/block/{h}"))
    time.sleep(0.3)
    return {"merkle_root": j["merkle_root"], "time": j["timestamp"]}


def judge(record_sha, proof_digest, facts, atts, blocks, round_t, margin_s):
    """Verdict from plain values. facts: [(what, expected, found)]; atts: [(height, root)];
    blocks: {height: {"merkle_root", "time"}}. Returns (verdict, lines, anchor)."""
    bad, lines = [], []
    if proof_digest != record_sha:
        bad.append(f"the proof is of {proof_digest[:16]}..., the record is {record_sha[:16]}...")
    for what, exp, got in facts:
        if exp != got:
            bad.append(f"{what}: record {exp}, found {got}")
    anchor = None
    for height, root in atts:
        b = blocks.get(height)
        if b is None:
            bad.append(f"block {height}: no header")
        elif b["merkle_root"] != root:
            bad.append(f"block {height}: the proof gives merkle root {root[:16]}..., the block has {b['merkle_root'][:16]}...")
        else:
            lines.append(f"block {height} at {iso(b['time'])}: merkle root matches")
            if anchor is None or b["time"] < anchor["time"]:
                anchor = {"height": height, "time": b["time"]}
    if bad:
        return "FAIL", bad + lines, anchor
    if anchor is None:
        return "PENDING", lines + ["no Bitcoin attestation in the proof yet"], None
    if anchor["time"] + margin_s >= round_t:
        return "FAIL", lines + [f"anchor {iso(anchor['time'])} + {margin_s // 3600} h is not before the round {iso(round_t)}"], anchor
    return "PASS", lines, anchor


def cmd_check(a):
    rec_bytes = open(os.path.join(ROOT, a.record), "rb").read()
    rec = json.loads(rec_bytes)
    ots = a.ots or a.record + ".ots"
    proof_digest, atts = proof_attestations(open(os.path.join(ROOT, ots), "rb").read())
    import freeze_check
    _, digest = freeze_check.manifest(a.tag)
    hc = rec["heldout_commitment"]
    cbytes = git_bytes(a.tag, hc["file"]) or b""
    c_round_utc = json.loads(cbytes).get("round_utc") if cbytes else None
    facts = [("frozen digest at " + a.tag, rec["frozen_digest"], digest),
             ("src tree at " + a.tag, rec["src_tree"], git_tree(a.tag, "src")),
             ("macro tree at " + a.tag, rec["macro_tree"], git_tree(a.tag, "macro")),
             (hc["file"] + " at " + a.tag, hc["sha256"], hashlib.sha256(cbytes).hexdigest()),
             ("round_utc of " + hc["file"], hc["round_utc"], c_round_utc)]
    for path, sha in sorted(rec["judges"].items()):
        facts.append((path + " at " + a.tag, sha, hashlib.sha256(git_bytes(a.tag, path) or b"").hexdigest()))
    if a.blocks:
        blocks = {int(k): v for k, v in json.load(open(a.blocks)).items()}
    else:
        blocks = {h: explorer_block(h) for h in sorted({h for h, _ in atts})}
    verdict, lines, anchor = judge(hashlib.sha256(rec_bytes).hexdigest(), proof_digest, facts, atts,
                                   blocks, utc(hc["round_utc"]), int(a.margin_h * 3600))
    for l in lines:
        print(("FAIL: " if verdict == "FAIL" and not l.startswith("block ") else "") + l)
    tail = f" (anchor block {anchor['height']} at {iso(anchor['time'])}, round {hc['round_utc']})" if anchor else ""
    print(f"freeze anchor {a.tag}: {verdict}{tail}")
    raise SystemExit({"PASS": 0, "FAIL": 1, "PENDING": 3}[verdict])


def cmd_selftest(a):
    sha = hashlib.sha256(b"record").hexdigest()
    r = hashlib.sha256(b"root").hexdigest()
    rnd = utc("2026-12-13T03:00:00Z")
    early = {900: {"merkle_root": r, "time": utc("2026-12-10T06:00:00Z")}}
    facts = [("frozen digest", "a", "a")]
    cases = [
        ("early anchor", (sha, sha, facts, [(900, r)], early), "PASS"),
        ("late anchor (block after the round)", (sha, sha, facts, [(900, r)],
                                                 {900: {"merkle_root": r, "time": utc("2026-12-13T04:00:00Z")}}), "FAIL"),
        ("anchor inside the margin", (sha, sha, facts, [(900, r)],
                                      {900: {"merkle_root": r, "time": utc("2026-12-13T01:30:00Z")}}), "FAIL"),
        ("no Bitcoin attestation", (sha, sha, facts, [], {}), "PENDING"),
        ("merkle root differs", (sha, sha, facts, [(900, r)], {900: {"merkle_root": "00" * 32, "time": early[900]["time"]}}), "FAIL"),
        ("proof of other bytes", (sha, hashlib.sha256(b"other").hexdigest(), facts, [(900, r)], early), "FAIL"),
        ("frozen digest differs", (sha, sha, [("frozen digest", "a", "b")], [(900, r)], early), "FAIL"),
    ]
    bad = 0
    for name, args, want in cases:
        got = judge(*args, rnd, 7200)[0]
        bad += got != want
        print(f"{'ok ' if got == want else 'BAD'} {name}: {got} (want {want})")
    print("freeze anchor selftest:", "FAIL" if bad else "PASS", f"({len(cases) - bad} of {len(cases)})")
    raise SystemExit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("check")
    p.add_argument("--record", default="heldout/freeze_record_v1.json")
    p.add_argument("--ots")
    p.add_argument("--tag", default="rtl-freeze-v1")
    p.add_argument("--blocks")
    p.add_argument("--margin-h", type=float, default=2.0)
    p.set_defaults(f=cmd_check)
    sp.add_parser("selftest").set_defaults(f=cmd_selftest)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
