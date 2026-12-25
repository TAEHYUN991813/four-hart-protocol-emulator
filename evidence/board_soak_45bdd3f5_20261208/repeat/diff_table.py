# DIFF 회차마다 시간순 첫 SWD 오류의 종류와 여분 edge 모형(대상 1->0 자리 edge 추가) 적합 여부를 표로 만드는 판정기
import json, sys, itertools, re
EXP = {"dpidr": 0x2BA01477, "dpidr_again": 0x2BA01477, "ctrlstat": 0xF0000040, "ap_idr": 0x24770011}
def bits(v): return [(v >> i) & 1 for i in range(32)]
def par(v): return bin(v).count("1") & 1
def fit_data(good, got, perr, kmax=3):
    t = bits(good) + [par(good), 1, 1, 1, 1]; r = bits(got) + [par(got) ^ perr]
    for k in range(1, kmax + 1):
        hits = [S for S in itertools.combinations(range(1, 33), k)
                if [t[j + sum(s <= j for s in S)] for j in range(33)] == r]
        if hits:
            fh = [S for S in hits if all(t[s-1] == 1 and t[s] == 0 for s in S)]
            return f"k={k} S={(fh or hits)[0]} {'1->0' if fh else 'NOT_1->0'} ({len(fh)} of {len(hits)} equal fits at 1->0)"
    return "UNEXPLAINED k<=3"
def first_err(run):
    for key, v in run.items():
        if not isinstance(v, dict) or "ack" not in v: continue
        a = v["ack"]
        if a != 1:
            kind = f"ACK{a}" if a is not None else "NO_REPLY"
            fit = ("single edge at ACK bit1 (target 1->0) gives ACK5" if a == 5 else "-")
            return key, kind, fit
        if "value" in v and key in EXP and (v["value"] != EXP[key] or v["perr"]):
            kind = "ACK1 parity" if v["perr"] else ("0x0" if v["value"] == 0 else "ACK1 value")
            return key, kind + f" {v['value']:#010x}", fit_data(EXP[key], v["value"], int(v["perr"]))
    return None
print("| run | dir | HALF | first error transfer | kind | single-edge model |")
print("|---|---|---|---|---|---|")
for line in open(sys.argv[1]):
    m = re.search(r"(\S+#\d+) DIFF rc \d+ (\S+)", line)
    if not m: continue
    tag, O = m.groups()
    found = False
    for l in open(O + "/03_logs/f446.jsonl"):
        run = json.loads(l)["run"]
        if run.get("mode") != "swd": continue
        e = first_err(run)
        if e:
            found = True
            print(f"| {tag} | {O.rsplit('_',1)[-1]} | {run['half']} | {e[0]} | {e[1]} | {e[2]} |")
    if not found: print(f"| {tag} | {O.rsplit('_',1)[-1]} | - | no swd error (diff elsewhere) | - | - |")
