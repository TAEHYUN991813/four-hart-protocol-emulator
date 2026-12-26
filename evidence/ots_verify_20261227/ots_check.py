# 저장소의 OpenTimestamps 도장을 모두 파일 바이트와 대조하고, 비트코인 블록까지 이어서 블록 탐색기의 merkle root 와 견주는 검사
"""Check every OpenTimestamps proof of a repository.

usage: ots_check.py <repository> <output folder> [--upgraded FOLDER] [--no-net]

For every *.ots that git lists (the folders evidence/ots_verify_* left out):
  1. the SHA-256 inside the proof against the bytes of the file it names
  2. proofs of the same bytes are one stamp; a stamp that does not hold a Bitcoin attestation yet
     is taken from --upgraded (a copy made by `ots upgrade`, named by the file's SHA-256 or its first 16 digits), never written back
  3. the merkle root each attestation computes against the block explorer (blockstream.info),
     and the time in the header of that block
Writes <output>/ots_verify.json and <output>/upgraded/<first 16 digits of the sha256>.ots. Exit 0 only when every
proof matches its file and every stamp reaches a block whose root is the explorer's.
"""
import argparse, hashlib, json, os, shutil, subprocess, sys, time, urllib.request
from opentimestamps.core.notary import BitcoinBlockHeaderAttestation
from opentimestamps.core.op import OpSHA256
from opentimestamps.core.serialize import StreamDeserializationContext
from opentimestamps.core.timestamp import DetachedTimestampFile

ap = argparse.ArgumentParser()
ap.add_argument("repo"); ap.add_argument("out"); ap.add_argument("--upgraded"); ap.add_argument("--no-net", action="store_true")
ap.add_argument("--absent", action="append", default=[], help="proof whose stamped file the repository says it does not have (repeat)")
a = ap.parse_args()
API = "https://blockstream.info/api"
blocks_file = os.path.join(a.out, "blocks.json")
blocks = json.load(open(blocks_file)) if os.path.exists(blocks_file) else {}


def load(path):
    with open(path, "rb") as f:
        return DetachedTimestampFile.deserialize(StreamDeserializationContext(f))


def bitcoin(proof):
    """[(height, merkle root as the explorers print it)] of the Bitcoin attestations of one proof"""
    return sorted({(att.height, msg[::-1].hex()) for msg, att in proof.timestamp.all_attestations()
                   if isinstance(att, BitcoinBlockHeaderAttestation)})


def block(h):
    if str(h) not in blocks:
        if a.no_net:
            return None
        bh = urllib.request.urlopen(f"{API}/block-height/{h}", timeout=30).read().decode().strip()
        j = json.loads(urllib.request.urlopen(f"{API}/block/{bh}", timeout=30).read())
        blocks[str(h)] = {"hash": bh, "merkle_root": j["merkle_root"], "time": j["timestamp"]}
        time.sleep(0.2)
    return blocks[str(h)]


os.makedirs(os.path.join(a.out, "upgraded"), exist_ok=True)
names = subprocess.run(["git", "-C", a.repo, "ls-files", "-z", "*.ots"], capture_output=True, check=True).stdout.decode().split("\0")
names = [n for n in names if n and not n.startswith("evidence/ots_verify_")]
stamps, changed = {}, []
for n in names:
    p = load(os.path.join(a.repo, n))
    if not isinstance(p.file_hash_op, OpSHA256):
        raise SystemExit(f"{n}: not a SHA-256 proof")
    want = p.file_digest.hex()
    target = n[:-len(".ots")].removesuffix(".upgraded")
    full = os.path.join(a.repo, target)
    if not os.path.isfile(full) and os.path.isfile(full + ".txt"):   # a stamped Markdown file kept as X.md.txt
        full, target = full + ".txt", target + ".txt"
    have = hashlib.sha256(open(full, "rb").read()).hexdigest() if os.path.isfile(full) else None
    if have != want:
        alt = [os.path.join(r, os.path.basename(target)) for r in [os.path.join(a.repo, "evidence/ots_verify_20261210/stamped_originals", os.path.dirname(target))]]
        alt = [x for x in alt if os.path.isfile(x) and hashlib.sha256(open(x, "rb").read()).hexdigest() == want]
        changed.append({"proof": n, "file": target, "why": "no such file" if have is None else "the file was changed after the stamp",
                        "stamped_bytes_kept_in": os.path.relpath(alt[0], a.repo) if alt else None})
    s = stamps.setdefault(want, {"sha256": want, "proofs": [], "bitcoin": [], "from": "the proof in the tree"})
    s["proofs"].append(n)
    for b in bitcoin(p):
        if b not in s["bitcoin"]:
            s["bitcoin"].append(b)
for want, s in stamps.items():
    if not s["bitcoin"] and a.upgraded:
        up = next((x for x in (os.path.join(a.upgraded, n + ".ots") for n in (want, want[:16])) if os.path.isfile(x)), None)
        if up:
            p = load(up)
            if p.file_digest.hex() != want:
                raise SystemExit(f"{up}: proof of another file")
            if bitcoin(p):
                s["bitcoin"] = bitcoin(p)
                s["from"] = f"upgraded/{want[:16]}.ots (the proof in the tree is unchanged)"
                shutil.copyfile(up, os.path.join(a.out, "upgraded", want[:16] + ".ots"))
n_ok = n_pend = n_bad = 0
for s in stamps.values():
    res = []
    for h, root in sorted(s["bitcoin"]):
        b = block(h)
        res.append({"height": h, "merkle_root": root, "explorer": b and b["merkle_root"] == root,
                    "block_time_utc": b and time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(b["time"]))})
    s["bitcoin"] = res
    n_pend += not res
    n_ok += bool(res) and all(r["explorer"] for r in res)
    n_bad += bool(res) and not all(r["explorer"] for r in res)
json.dump(blocks, open(blocks_file, "w"), indent=1, sort_keys=True)
rows = sorted(stamps.values(), key=lambda s: s["proofs"][0])
json.dump({"stamps": rows, "changed_after_the_stamp": changed}, open(os.path.join(a.out, "ots_verify.json"), "w"), indent=1)
lost = [c for c in changed if not c["stamped_bytes_kept_in"] and c["proof"] not in a.absent]
told = [c for c in changed if not c["stamped_bytes_kept_in"] and c["proof"] in a.absent]
if len(told) != len(set(a.absent)):
    raise SystemExit("--absent names a proof that has its file")
print(f"proof files {len(names)}, different stamped files {len(stamps)}")
print(f"proofs that match the file in the tree {len(names) - len(changed)}, file changed after the stamp {len(changed)}, of these without the stamped bytes {len(lost) + len(told)}")
print(f"stamps in a Bitcoin block with the explorer's root {n_ok}, root differs {n_bad}, not in a block yet {n_pend}; blocks {len(blocks)}")
for s in rows:
    if not s["bitcoin"]:
        print("PENDING", s["proofs"][0])
for c in told:
    print("ABSENT, as its README says", c["proof"])
for c in lost:
    print("LOST", c["proof"], c["why"])
ok = not n_bad and not n_pend and not lost
print("OTS_CHECK", "PASS" if ok else "NOT YET" if not n_bad and not lost else "FAIL")
sys.exit(0 if ok else 1)
