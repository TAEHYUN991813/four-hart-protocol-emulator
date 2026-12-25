# 각 .ots 증명이 비트코인 블록에 대해 계산하는 merkle root 를 뽑아 블록 탐색기의 값과 대조하는 검사
import sys, json, os, re, subprocess, urllib.request, time
from opentimestamps.core.timestamp import DetachedTimestampFile
from opentimestamps.core.notary import BitcoinBlockHeaderAttestation
from opentimestamps.core.serialize import StreamDeserializationContext
root, rows_path, out_path = sys.argv[1:4]
rows = json.load(open(rows_path)); roots = {}
def api(h):
    if h not in roots:
        bh = urllib.request.urlopen(f"https://blockstream.info/api/block-height/{h}", timeout=30).read().decode().strip()
        j = json.loads(urllib.request.urlopen(f"https://blockstream.info/api/block/{bh}", timeout=30).read())
        roots[h] = (bh, j["merkle_root"]); time.sleep(0.3)
    return roots[h]
for r in rows:
    if not r.get("bitcoin_blocks"): continue
    with open(os.path.join(root, r["proof"]), "rb") as f:
        dt = DetachedTimestampFile.deserialize(StreamDeserializationContext(f))
    res = []
    for msg, att in dt.timestamp.all_attestations():
        if isinstance(att, BitcoinBlockHeaderAttestation):
            bh, mr = api(att.height)
            res.append({"height": att.height, "proof_root": msg[::-1].hex(), "explorer_root": mr, "match": msg[::-1].hex() == mr})
    r["bitcoin_check"] = res
json.dump(rows, open(out_path, "w"), indent=1)
chk = [a for r in rows for a in r.get("bitcoin_check", [])]
print(f"bitcoin attestations {len(chk)}, match {sum(a['match'] for a in chk)}, blocks {len(roots)}; proofs with a matching attestation {sum(1 for r in rows if any(a['match'] for a in r.get('bitcoin_check', [])))}")
