# 사본 안의 .ots 증명 66 개를 파일 바이트와 대조하고 증명이 가리키는 비트코인 블록을 모으는 검사
import os, re, subprocess, sys, hashlib, json
O = os.environ.get("OTS", "ots")  # the OpenTimestamps client
root = sys.argv[1]
proofs = subprocess.run(["git", "-C", root, "ls-files", "*.ots"], capture_output=True, text=True).stdout.split()
rows = []
for p in proofs:
    tgt = re.sub(r"(\.upgraded)?\.ots$", "", p)
    full_t, full_p = os.path.join(root, tgt), os.path.join(root, p)
    if not os.path.exists(full_t):
        rows.append({"proof": p, "file": tgt, "verdict": "FILE_MISSING"}); continue
    info = subprocess.run([O, "info", full_p], capture_output=True, text=True)
    m = re.search(r"File sha256 hash: ([0-9a-f]{64})", info.stdout)
    sha = hashlib.sha256(open(full_t, "rb").read()).hexdigest()
    v = subprocess.run([O, "--no-bitcoin", "verify", "-f", full_t, full_p], capture_output=True, text=True)
    out = (v.stdout + v.stderr).strip()
    blocks = sorted(set(re.findall(r"BitcoinBlockHeaderAttestation\((\d+)\)", info.stdout)))
    pend = len(re.findall(r"PendingAttestation", info.stdout))
    ok = bool(m) and m.group(1) == sha and "does not match" not in out
    rows.append({"proof": p, "file": tgt, "sha256": sha, "proof_digest": m.group(1) if m else None,
                 "digest_match": ok, "bitcoin_blocks": blocks, "pending": pend, "verify_no_bitcoin": out.splitlines()[-1] if out else ""})
json.dump(rows, open(sys.argv[2], "w"), indent=1)
bad = [r for r in rows if not r.get("digest_match")]
print(f"OTS proofs {len(rows)}, digest match {len(rows)-len(bad)}, bad {len(bad)}; with bitcoin {sum(1 for r in rows if r.get('bitcoin_blocks'))}, pending only {sum(1 for r in rows if r.get('digest_match') and not r.get('bitcoin_blocks'))}")
for r in bad: print("BAD", r["proof"], r.get("verdict", ""), r.get("verify_no_bitcoin", "")[:100])
print("blocks", sorted({b for r in rows for b in r.get("bitcoin_blocks", [])}))
