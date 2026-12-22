#!/usr/bin/env python3
# held-out 추첨에 쓴 drand 값을 체인 정보 해시, BLS 서명, randomness 순으로 오프라인 검증하는 도구
"""Check a drand beacon value offline, down to its BLS signature (docs/flexibility.md, section 3).

  beacon_verify.py VALUE --info INFO (--commitment C | --chain-hash H [--round R])
  beacon_verify.py VALUE --info INFO --fetch [--chain-hash H] --round R

VALUE is a drand round as a relay serves it ({"round", "randomness", "signature",
"previous_signature"}) or a held-out record of tools/heldout.py (its "beacon_value"; the
commitment is then taken from the record unless --commitment is given). INFO is the chain's
`info` ({"public_key", "period", "genesis_time", "hash", "groupHash", "schemeID", ...}). The
expected chain hash and round come from the commitment (or --chain-hash and --round).

Checks, all offline:
  (a) chain:      SHA-256(period as 4 bytes BE || genesis_time as 8 bytes BE || public_key ||
                  groupHash) equals the info's hash and the expected chain hash; the scheme is
                  pedersen-bls-chained (public key in G1, signature in G2)
  (b) signature:  the BLS signature verifies under the public key for the message
                  SHA-256(previous_signature || round as 8 bytes BE), DST
                  BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_NUL_; the round is the expected one
  (c) randomness: randomness = SHA-256(signature)

--fetch reads the info and the round from two relays (api.drand.sh and
drand.cloudflare.com), requires them to agree byte for byte in the fields used, writes them to
--save DIR when given, then checks them as above. Without --fetch there is no network access.

The BLS check needs py_ecc (pure Python), an optional dependency, installed outside the system
Python, for example:
    python3 -m venv .venv-bls && .venv-bls/bin/pip install py_ecc
    .venv-bls/bin/python tools/beacon_verify.py ...
Exit status: 0 PASS, 1 FAIL, 3 py_ecc missing (nothing is reported as PASS then), 2 usage.
A record of tools/heldout.py draw has no previous_signature (the tool is sealed by its hash in
the commitment and is not changed): copy it from the relay's answer into "beacon_value" when the
record is filled; tools/heldout.py verify ignores the extra field.
"""
import argparse
import hashlib
import json
import os
import struct
import sys
import urllib.request

SCHEME = "pedersen-bls-chained"
RELAYS = ("https://api.drand.sh", "https://drand.cloudflare.com")
EXIT_NO_BLS = 3


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def chain_hash_of(info):
    """drand chain hash of a chain info (beacon id "default", default scheme)."""
    return hashlib.sha256(struct.pack(">I", int(info["period"])) + struct.pack(">q", int(info["genesis_time"]))
                          + bytes.fromhex(info["public_key"]) + bytes.fromhex(info["groupHash"])).hexdigest()


def chained_message(previous_signature, rnd):
    return hashlib.sha256(bytes.fromhex(previous_signature) + int(rnd).to_bytes(8, "big")).digest()


def fetch(path):
    got = []
    for base in RELAYS:
        req = urllib.request.Request(f"{base}/{path}", headers={"User-Agent": "beacon_verify"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                got.append((base, json.loads(r.read().decode())))
        except (OSError, ValueError) as e:
            print(f"FAIL: fetch {base}/{path}: {e}")
            print("beacon_verify: FAIL")
            raise SystemExit(1)
    return got


def agree(got, fields, problems, what):
    first = got[0][1]
    for base, d in got[1:]:
        for k in fields:
            if str(d.get(k)).lower() != str(first.get(k)).lower():
                problems.append(f"{what}: {k} from {base} differs from {got[0][0]}")
    return first


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("value", nargs="?", help="drand round JSON or heldout record (not with --fetch)")
    ap.add_argument("--info", help="chain info JSON (not with --fetch)")
    ap.add_argument("--commitment", help="heldout commitment: expected chain hash and round")
    ap.add_argument("--chain-hash"); ap.add_argument("--round", type=int)
    ap.add_argument("--fetch", action="store_true", help="read info and round from two relays")
    ap.add_argument("--save", help="with --fetch: directory to write the fetched JSON to")
    a = ap.parse_args()

    problems = []
    c = load_json(a.commitment) if a.commitment else None
    if a.fetch:
        if a.value or a.info:
            ap.error("--fetch reads VALUE and INFO itself")
        ch = a.chain_hash or (c["beacon"]["chain_hash"] if c else None)
        rnd = a.round if a.round is not None else (c["round"] if c else None)
        if not ch or rnd is None:
            ap.error("--fetch needs the chain hash and the round")
        infos = fetch(f"{ch}/info")
        vals = fetch(f"{ch}/public/{rnd}")
        info = agree(infos, ("public_key", "period", "genesis_time", "hash", "groupHash", "schemeID"),
                     problems, "info")
        v = agree(vals, ("round", "randomness", "signature", "previous_signature"), problems, "round")
        if a.save:
            os.makedirs(a.save, exist_ok=True)
            for kind, got in (("info", infos), (f"round_{rnd}", vals)):
                for base, d in got:
                    p = os.path.join(a.save, f"{kind}_{base.split('//')[1]}.json")
                    with open(p, "w", encoding="utf-8") as f:
                        json.dump(d, f)
                        f.write("\n")
                    print("wrote", p)
        src = "fetched"
    else:
        if not a.value or not a.info:
            ap.error("VALUE and --info are required without --fetch")
        info = load_json(a.info)
        d = load_json(a.value)
        if "beacon_value" in d:
            v = d["beacon_value"]
            if c is None:
                c = d["commitment"]
        else:
            v = d
        src = a.value
    exp_hash = (a.chain_hash or (c["beacon"]["chain_hash"] if c else "")).lower()
    exp_round = a.round if a.round is not None else (c["round"] if c else None)
    if not exp_hash or exp_round is None:
        ap.error("the expected chain hash and round: give --commitment, or --chain-hash and --round")

    # (a) chain
    h = chain_hash_of(info)
    if h != str(info.get("hash", "")).lower():
        problems.append(f"chain info: computed hash {h} differs from its hash field {info.get('hash')}")
    if h != exp_hash:
        problems.append(f"chain info hashes to {h}, the expected chain is {exp_hash}")
    if info.get("schemeID") != SCHEME:
        problems.append(f"scheme {info.get('schemeID')!r}: this tool checks {SCHEME} only")
    # (c) randomness
    sig = str(v.get("signature", "")).lower()
    if not sig:
        problems.append("no signature in the value")
    elif hashlib.sha256(bytes.fromhex(sig)).hexdigest() != str(v.get("randomness", "")).lower():
        problems.append("randomness is not SHA-256 of the signature")
    if v.get("round") != exp_round:
        problems.append(f"value round {v.get('round')}, expected {exp_round}")
    prev = str(v.get("previous_signature", "")).lower()
    if not prev:
        problems.append("no previous_signature: the chained message cannot be formed")

    # (b) signature
    try:
        from py_ecc.bls import G2Basic
    except ImportError:
        print("NOT CHECKED: py_ecc is not installed, so the BLS signature cannot be checked.")
        print("  python3 -m venv .venv-bls && .venv-bls/bin/pip install py_ecc")
        print("  then run this tool with .venv-bls/bin/python")
        for p in problems:
            print("FAIL:", p)
        print("beacon_verify: NOT CHECKED (exit 3)")
        raise SystemExit(EXIT_NO_BLS)
    assert G2Basic.DST == b"BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_NUL_"
    if sig and prev:
        try:
            ok = G2Basic.Verify(bytes.fromhex(info["public_key"]), chained_message(prev, v["round"]),
                                bytes.fromhex(sig))
        except Exception as e:  # noqa: BLE001  a malformed point is a failed signature
            ok = False
            problems.append(f"BLS verify raised {type(e).__name__}: {e}")
        if not ok:
            problems.append(f"BLS signature does not verify for round {v.get('round')} "
                            "under the chain's public key")

    print(f"value {src}: round {v.get('round')}, randomness {str(v.get('randomness'))[:16]}...")
    print(f"chain {h[:16]}... scheme {info.get('schemeID')}, public key {info['public_key'][:16]}...")
    for p in problems:
        print("FAIL:", p)
    print("beacon_verify:", "FAIL" if problems else "PASS")
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
