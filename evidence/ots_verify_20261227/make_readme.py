# 도장 검사 결과(ots_verify.json)와 실행 시각 표(runs.tsv)로 증거 폴더의 README.md 를 만드는 도구
"""usage: make_readme.py <ots_verify.json> <runs.tsv> <name of the evidence folder>  > README.md"""
import calendar, json, sys, time
data = json.load(open(sys.argv[1], encoding="utf8")); stamps = data["stamps"]; changed = data["changed_after_the_stamp"]
KST = 9 * 3600
utc = lambda z: calendar.timegm(time.strptime(z, "%Y-%m-%dT%H:%M:%SZ"))
kst = lambda s: calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M")) - KST
show = lambda t: time.strftime("%m-%d %H:%M", time.gmtime(t + KST))
first = {}
for s in stamps:
    for p in s["proofs"]:
        first[p] = min((utc(b["block_time_utc"]) for b in s["bitcoin"]), default=None)
files = len(first); inblock = [s for s in stamps if s["bitcoin"]]; pend = [s for s in stamps if not s["bitcoin"]]
blocks = {b["height"] for s in stamps for b in s["bitcoin"]}
absent = [c for c in changed if not c["stamped_bytes_kept_in"]]; kept = [c for c in changed if c["stamped_bytes_kept_in"]]
up = sum(s["from"].startswith("upgraded/") for s in stamps)
WHY = {"PREREG_k3b_v2_sub2.md": "the serial number of a debug probe", "PREREG_sdf_official_v4.md": "the name of an account and the address of a PC", "PREREG_mut_v4_ADD2.md": "the name of an account"}
join = lambda x: x[0] if len(x) == 1 else ", ".join(x[:-1]) + " and " + x[-1]
gone = f" {['No', 'One', 'Two', 'Three'][len(absent)]} of them {'is' if len(absent) == 1 else 'are'} here with something taken out, so the proof fits only the original: " + join([f"`{c['file']}` ({WHY[c['file'].rsplit('/', 1)[-1].removesuffix('.txt')]})" for c in absent]) + "." if absent else ""
span = lambda sec: f"{sec / 60:.0f} minutes" if sec < 5400 else f"{sec / 3600:.1f} hours" if sec < 48 * 3600 else f"{sec / 86400:.1f} days"
print(f"""# OpenTimestamps proofs of this repository, checked against their files and against Bitcoin

{files} proofs (`*.ots`) stamp {len(stamps)} different files: registrations, predictions, hash lists of scripts and tests, and the held-out commitments. (A file whose copy stands in more than one evidence folder counts once.) `ots_check.py` read them all from this repository's tree:

- **{len(stamps) - len(absent)} of the {len(stamps)} files are here with the stamped bytes.** {len(kept)} were changed later for other work and their stamped bytes are kept in `evidence/ots_verify_20261210/stamped_originals/`.{gone}
- **{len(inblock)} of the {len(stamps)} reach a Bitcoin block whose merkle root is the one the blockstream.info explorer gives** ({len(blocks)} blocks, `blocks.json`){f"; {len(pend)} {'was' if len(pend) == 1 else 'were'} not in a block yet when this was made" if pend else ""}. {up} proofs in the tree still hold only the promise of the calendar servers; the copies that reach a block are in `upgraded/`, named by the first 16 digits of the file's SHA-256, and the proofs in the tree are unchanged.

## What a proof shows, and what it does not

It shows that the file existed before the time of its block. The block comes some time after the stamp was asked for, here usually within three hours. So for a run that began minutes after its registration, the outside proof is later than the start, or even than the end, of the run; there the order rests on our own logs and git times. For the main registered runs (times in KST, UTC+9):

| Run | Block of its registration | First run | Last run | The outside proof puts the registration before |
|---|---|---|---|---|""")
for l in open(sys.argv[2], encoding="utf8"):
    if l.startswith("#") or not l.strip():
        continue
    what, proof, a, z, src = l.rstrip("\n").split("\t")
    if proof not in first:
        raise SystemExit("no such proof: " + proof)
    b, a = first[proof], kst(a); z = kst(z) if z != "-" else None
    if b is None: v = "nothing yet: not in a block"
    elif b < a: v = f"the first run, by {span(a - b)}"
    elif z and b < z: v = f"the end of the runs, not their start ({span(b - a)} after it)"
    else: v = "neither: the runs were over"
    print(f"| {what} | {show(b) if b else '-'} | {show(a)} | {show(z) if z else '-'} | {v} |")
print("""
In the sealed trials the order inside a run does not rest on the time stamp: the host printed the SHA-256 of its numbers before the chip answered, and the log holds every seal, answer and opened envelope.

## Check one yourself

```sh
pip install opentimestamps-client
ots --no-bitcoin verify -f heldout/commitment_v4.json heldout/commitment_v4.json.ots
python3 """ + sys.argv[3] + """/ots_check.py . /tmp/ots --upgraded """ + sys.argv[3] + """/upgraded   # all of them; asks blockstream.info for the blocks
```

`ots verify` without `--no-bitcoin` needs a Bitcoin node. Some stamped Markdown files are kept as `X.md.txt`; give the file with `-f`.""")
