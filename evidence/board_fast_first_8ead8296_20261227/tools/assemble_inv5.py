#!/usr/bin/env python3
# 지어낸 프로토콜(5 차) 시험들을 보드 실행 하나로 묶는 도구: READY 행만, 입력 대조군은 1 bit 판 또는 첫 적재의 명령어 0~3 반전 판, 실행기 사본·판정기·이름 대조·등록문 초안·SHA256SUMS 까지 씀 (assemble_sg.py 사본) (sub2, 12-26)
"""usage: assemble_inv5.py <board_rest folder> "<closing time from date>" <stage dir> <source root> [--input-tries 0] [--out board_inv5]
Reads fetch/lm_inv5 (tools/inv5_fetch.sh) and <stage>/{tests.tsv,left.tsv} (tools/inv5_stage.py). Writes <out>/:
  replay/inv5_rows.tsv (controls 055, 000; own rows; ownin rows), replay/inv5_tests.tsv, boardtab/ play/ plan/ rexp/ log/ sim/,
  run_board_inv5.sh and run_replay_inv5_y03.sh (copies of the board_sg runners, differences in runner_diff_*.txt),
  tools/ (board_sg/tools, the judge byte for byte, and the inv5 tools), BIT_MD5, rows_inv5_summary.tsv, left_inv5.tsv,
  PREREG_board_inv5.md (draft), and, only if tools/inv5_namecheck.py passes, SHA256SUMS_board_inv5.txt.
--input-tries: the NEG_TRY values whose input control is taken (default 0,1 = the one-bit change, else words 0 to 3 of the
first load inverted; set by the director at 09:42 on 12-26, before any firmware existed)."""
import json, os, re, shutil, subprocess, sys, hashlib

arg = [x for x in sys.argv[1:]]
def opt(k, d):
    if k in arg:
        i = arg.index(k); v = arg[i + 1]; del arg[i:i + 2]; return v
    return d
TRIES = {int(x) for x in opt("--input-tries", "0,1").split(",")}; OUT = opt("--out", "board_inv5")
B, CLOSE, STAGE, SRC = os.path.abspath(arg[0]), arg[1], os.path.abspath(arg[2]), arg[3]
os.chdir(B); S = "fetch/lm_inv5"; D = OUT; SG = "board_sg"
T = [l.rstrip("\n").split("\t") for l in open(S + "/inv5_table.tsv")]
tests = {l.split("\t")[2]: l.rstrip("\n").split("\t") for l in open(STAGE + "/tests.tsv")}
take = [t for t in T if t[2] == "READY"]
left = [l.rstrip("\n").split("\t") for l in open(STAGE + "/left.tsv")] + [[t[6], t[1], t[2]] for t in T if t[2] != "READY"]
for d in ("replay", "boardtab", "play", "plan", "rexp", "log", "sim", "tools"):
    shutil.rmtree("%s/%s" % (D, d), ignore_errors=True); os.makedirs("%s/%s" % (D, d))
own, inn = [], []
for t in take:
    j = t[0]; i = tests[j][0]; fw = i + ".pe"
    txt = open("%s/log/%s.pipe.txt" % (S, j), errors="replace").read()
    m = re.search(r"^NEG_INPUT \S+ (.*)$", txt, re.M)   # 12-27 fix: the one-bit change (NEG_TRY 0) prints no "(try 0)" and was silently left out
    ntry = (re.search(r"\(try (\d)\)", m.group(1)) or [0, "0"])[1] if m else None
    tin = bool(m and int(ntry) in TRIES and re.search(r"^PREDICT %s__in " % j, txt, re.M))
    for k in [j] + ([j + "__in"] if tin else []):
        shutil.copy("%s/boardtab/%s.tsv" % (S, k), "%s/boardtab/" % D); shutil.copy("%s/play/%s.json" % (S, k), "%s/play/" % D)
        x = json.load(open("%s/plan/%s.json" % (S, k))); x["play_json"] = "nf/play/%s.json" % k
        json.dump(x, open("%s/plan/%s.json" % (D, k), "w"))
    for f in [j + ".json", j + "_neg.json"] + ([j + "__in.predict"] if tin else []):
        shutil.copy("%s/rexp/%s" % (S, f), "%s/rexp/" % D)
    shutil.copy("%s/log/%s.pipe.txt" % (S, j), "%s/log/" % D)
    shutil.copy("%s/sim/%s.done" % (S, j), "%s/log/%s.sim_done.txt" % (D, j))
    shutil.copy("%s/sim/%s.log" % (S, j), "%s/sim/%s.log" % (D, j))
    own.append((j, fw, t)); inn += [(j, fw, ntry)] if tin else []
if not own or not inn:
    sys.exit("ASSEMBLE_STOP own rows %d, input controls %d: the judge needs at least one of each" % (len(own), len(inn)))
shutil.copy(STAGE + "/tests.tsv", D + "/replay/inv5_tests.tsv")
L = ["# 지어낸 프로토콜(5 차) 행 표(12-26, sub2): 대조 055·000, own 행(기대값 음성 <기대값>_neg.json), ownin 행(1 bit 판, 안 되면 명령어 0~3 반전 판)", "job\tfirmware\tkind\tplay\tref\tila_pos",
     "055_jtag_idcode\tjtag_idcode.pe\tsigrok\tadd14c/boardtab/055_jtag_idcode.tsv\texpect/055_jtag_idcode.json\t1024", "000_abz\tabz.pe\tsigrok\tadd14c/boardtab/000_abz.tsv\texpect/000_abz.json\t1024"]
L += ["%s\t%s\town\tnf/boardtab/%s.tsv\tnf/rexp/%s.json\t1024" % (j, f, j, j) for j, f, _ in own]
L += ["%s__in\t%s\townin\tnf/boardtab/%s__in.tsv\tnf/rexp/%s.json\t1024" % (j, f, j, j) for j, f, _ in inn]
open("%s/replay/inv5_rows.tsv" % D, "w").write("\n".join(L) + "\n")

# runners: the board_sg copies, names only, plus the log fix of the replay runner (why_not_pass of board_sg run 2)
def mk(src, dst, subs, head):
    ls = open(src).read().split("\n")   # comment lines (the copy history) are kept as they are
    for a, b, n in subs:   # n None: any number of times
        c = sum(l.count(a) for l in ls if not l.startswith("#"))
        if n is not None and c != n:
            sys.exit("ASSEMBLE_STOP %s: %r found %d times, %s wanted" % (src, a, c, n))
        ls = [l if l.startswith("#") else l.replace(a, b) for l in ls]
    s = ls[0] + "\n" + head + "\n" + "\n".join(ls[1:])
    open(dst, "w").write(s); os.chmod(dst, 0o755)
nm = [("board_rest_v4_20261225/board_sg", "board_rest_v4_20261225/" + D, 1), ("board_sg", "board_inv5", None), ("sg_rows.tsv", "inv5_rows.tsv", None)]
src_b, src_r = SG + "/run_board_sg.sh", SG + "/run_replay_sg_y03.sh"
mk(src_b, D + "/run_board_inv5.sh",
   [("PREREG_board_sg.md", "PREREG_board_inv5.md", 1), ("SHA256SUMS_board_sg.txt", "SHA256SUMS_board_inv5.txt", 3),
    ("run_replay_sg_y03.sh", "run_replay_inv5_y03.sh", 2), ("sigrok list firmware replay on the v4 bit", "invented protocol (round 5) firmware replay on the v4 bit", 1)] + nm,
   "# [지어낸 프로토콜 5 차 사본 12-26, sub2, PREREG_board_inv5.md] run_board_sg.sh 에서 assemble_inv5.py 로 만듦. 폴더, 행 표 이름, 등록 파일 이름, 증거 폴더 이름, 행 실행기 이름, 보드 전 검사에 이름 대조 한 줄만 다름")
s = open(D + "/run_board_inv5.sh").read()   # the namecheck line, after the renames
a = '[ -f SHA256SUMS_board_inv5.txt.ots ] || stop "the registration is not stamped"\n'
assert s.count(a) == 1
s = s.replace(a, a + 'python3 -B tools/inv5_namecheck.py . replay/inv5_rows.tsv | tail -1 | grep -q "^NAMECHECK PASS" || stop "the row names do not agree (tools/inv5_namecheck.py)"\n')
open(D + "/run_board_inv5.sh", "w").write(s)
mk(src_r, D + "/run_replay_inv5_y03.sh",
   [("    rm -f $go", "    rm -f $go\n    : > $O/03_logs/${job}_w$w.ila.log   # inv5: empty the window log before each try (sigrok list replay, run 2: a retry read the first try's log)", 1)] + nm,
   "# [지어낸 프로토콜 5 차 사본 12-26, sub2, PREREG_board_inv5.md] run_replay_sg_y03.sh 에서 assemble_inv5.py 로 만듦. 폴더, 기본 행 표 이름, 무장 재시도 앞에 창 기록을 비우는 한 줄만 다름")
for a, b, f in ((src_b, D + "/run_board_inv5.sh", "runner_diff_board.txt"), (src_r, D + "/run_replay_inv5_y03.sh", "runner_diff_replay.txt")):
    r = subprocess.run(["diff", a, b], capture_output=True, text=True).stdout
    open("%s/%s" % (D, f), "w").write(r)
for f in os.listdir(SG + "/tools"):
    if not f.startswith("__"):
        shutil.copy(SG + "/tools/" + f, D + "/tools/")
for f in ("inv5_namecheck.py", "inv5_stage.py", "sim_inv5.sh", "inv5_prepare.sh", "inv5_fetch.sh", "assemble_inv5.py", "overlap_check.py", "pipe_rest.sh"):
    shutil.copy("tools/" + f, D + "/tools/")
shutil.copy(SG + "/BIT_MD5", D + "/BIT_MD5")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
assert sha(D + "/tools/judge_board_newfw.py") == sha("board3/tools/judge_board_newfw.py"), "judge differs from board3"

win = 2; summ = []
for j, f, t in own:
    d = json.load(open("%s/plan/%s.json" % (D, j))); n = sum(1 for l in open("%s/boardtab/%s.tsv" % (D, j)) if l[0] != "#"); win += len(d["windows"])
    io = [x for x in inn if x[0] == j]
    pr = open("%s/rexp/%s__in.predict" % (D, j)).read().split()[1] if io else "-"
    if io:
        win += len(json.load(open("%s/plan/%s__in.json" % (D, j)))["windows"])
    summ.append((j, tests[j][0], tests[j][1], f, int(d["end_clk"]), n, len(d["windows"]), pr + (" (try %s)" % io[0][2] if io else ""), t[5]))
open("%s/rows_inv5_summary.tsv" % D, "w").write("job\tid\ttest\tfirmware\tclocks\ttable_rows\twindows\tinput_control\toverlap\n" + "".join("%s\t%s\t%s\t%s\t%d\t%d\t%d\t%s\t%s\n" % x for x in summ))
open("%s/left_inv5.tsv" % D, "w").write("".join("\t".join(x) + "\n" for x in left))
nc = subprocess.run(["python3", "-B", "tools/inv5_namecheck.py", D, "replay/inv5_rows.tsv", "--stage", STAGE], capture_output=True, text=True).stdout
open("%s/log/namecheck.txt" % D, "w").write(nc)
prot = sorted({tests[j][0] for j, _, _ in own})
fwl = "\n".join("| `%s` | %s | %s |" % (i, next(tests[j][4] for j in tests if tests[j][0] == i).replace(" ", "<br>"),
                sum(1 for j, _, _ in own if tests[j][0] == i)) for i in prot)
tab = "\n".join("| `%s` | `%s` | %s | %s | %s | %s | %s | %s |" % (x[0], x[2], x[3], x[4], x[5], x[6], x[7], x[8]) for x in summ)
lt = "\n".join("| `%s` | %s | %s |" % tuple(x[:3]) for x in left) or "| - | - | none |"
mins = max(1, round(win * 73 / 124))
txt = f"""<!-- 지어낸 프로토콜(5 차)의 합격 펌웨어를 v4 재생기 비트로 재생하는 보드 시험의 사전 등록 초안: sigrok 목록 재생(board_sg)과 같은 규칙, 명단을 닫은 시각({CLOSE})까지 준비된 행을 보드 실행 전에 고정 (sub2) -->
# PREREG board_inv5: 지어낸 프로토콜 {len(prot)} 개의 시험 {len(own)} 행을 v4 비트로 재생하는 ZCU104 시험

보드 실행 전에 적었습니다. 행 명단은 {CLOSE} 에 닫았습니다(이 시각은 명단을 만든 도구가 받은 `date` 의 값). 이 문서와 `SHA256SUMS_board_inv5.txt` 의 파일은 도장 뒤에 바꾸지 않습니다. 도장과 보드 실행은 지휘가 합니다. 이 폴더는 `J/GATE/v3v4_20261222/board_rest_v4_20261225/{D}` 입니다(J = `<work>`).

## 1. 무엇을, 무엇으로

- 대상: `{SRC}` 의 프로토콜 가운데 지어낸 프로토콜 판정(`judge/result.txt` 의 `INVENTED_CHECK <id> PASS`)을 통과한 것의 펌웨어(`f/firmware/<id>.pe`, 있으면 `<id>_core1.pe`)입니다. 판정 기록(`judge/firmware.sha256`)과 sha256 이 같은 펌웨어만 씁니다. 시험은 얼린 시험 `frozen/test_<id>.py` 의 `cocotb.test` 함수 하나가 한 행이고, 얼린 파일은 모두 `SHA256SUMS_frozen_<id>`(도장 `.ots` 있음)와 sha256 이 같습니다(`tools/inv5_stage.py`).
- 기대값: 트리 e2efae78(`inv5_base` 와 src·`test/tb.v` 가 같음)의 시험대와 kit 의 `node.py`·`wires.py` 에 그 프로토콜의 얼린 시험과 펌웨어를 넣고, 비트와 같은 `-DSYNTHESIS` 를 더해 돌린 Icarus 11.0·cocotb 2.0.1 시뮬레이션(`tools/sim_inv5.sh`, 시험 하나씩, 그 시험이 이름으로 한 번 돌아 PASS 한 것만). 재생표, 창 계획, 기대값, 음성은 남은 펌웨어 재생·sigrok 목록 재생과 같은 도구와 규칙(`tools/pipe_rest.sh`, `tools/inv5_prepare.sh`)입니다.
- 비트: md5 8ead829630165cd6dbc4a3b185615acc(`BIT_MD5`), 앞선 재생과 같음.
- 실행기: `../board_sg` 의 `run_board_sg.sh`, `run_replay_sg_y03.sh` 사본입니다. 다른 점은 폴더, 행 표 이름, 등록 파일 이름, 증거 폴더 이름(`board_inv5_v4_<md5 8>_<시각>`), 보드 전 검사에 이름 대조(`tools/inv5_namecheck.py`) 한 줄, 그리고 행 실행기에서 무장 재시도마다 창 기록을 먼저 비우는 한 줄입니다(board_sg 2 차 실행의 NOTRUN 원인, `../stage/why_not_pass_sg.md`). 차이 전부: `runner_diff_board.txt`, `runner_diff_replay.txt`.

| 프로토콜 | 펌웨어 sha256 | 행 수 |
|---|---|---|
{fwl}

## 2. 규칙

sigrok 목록 재생과 같습니다(`tools/judge_board_newfw.py`, 바이트 그대로). 한 실행 PASS 는 055·000 PASS, own 행 모두 BOARD_OWN_JUDGE:PASS(불일치 0, 상태 98 % 이상), 기대값 음성 모두 FAIL, 입력 대조군 모두 CONTROL_OK(예측과 4 clock 안), INVALID 0. 전체 PASS 는 이어진 두 실행 모두 PASS. 첫 실행이 PASS 가 아니면 둘째를 하지 않습니다. 도구 오류(ILA 무장, 케이블, cs_server)로 INCOMPLETE 이면 전체를 한 번 더 하고, 두 번째도 INCOMPLETE 이면 멈춥니다. 행에 드는 조건도 같습니다: 시뮬레이션 PASS, RTL 재생 SAME, 모의 판정 PASS, 기대값 음성 FAIL, 입력 음성 FAIL, 재생표 262,144 행 이하, 그리고 시뮬레이션에서 칩과 시험 쪽이 같은 핀을 동시에 다른 값으로 모는 clock 이 0(이 시험대는 그때 칩의 값을 보이지만 재생은 그것을 재현하지 못함). 두 쪽이 같은 값으로 함께 모는 clock 은 행에서 빼지 않고(앞선 등록과 같음) 3 절의 겹침 열에 적습니다. 입력 대조군은 행마다 첫 적재의 1 bit 를 바꾼 판(시도 0)을 먼저 만들고, 그 판이 시뮬레이션에서 출력 차이를 내지 못하면 첫 적재의 명령어 0~3 을 반전한 판(시도 1)을 씁니다(`tools/make_negs_rest.py` 의 NEG_TRY 0, 1). 이 범위는 지휘가 정했고, 정한 때는 2026-12-26 09:42(지휘가 알린 시각), 펌웨어가 아직 하나도 없을 때입니다. 어느 행의 결과를 보고 넓힌 것이 아닙니다. 3 절의 시도 열이 행마다 쓴 판입니다. 행 표의 이름은 등록 전에 창 계획·재생표·보드 표·기대값·예측·파이프 기록·시험 목록의 이름과 대조했고(`log/namecheck.txt`), 보드 실행 전에 다시 대조합니다.

## 3. 행 `replay/inv5_rows.tsv`

own {len(own)} 행, 입력 대조군 {len(inn)} 개, 대조 055·000. 한 실행은 행 {len(own) + len(inn) + 2} 개, 창 {win} 개입니다.

| 행 | 시험 | 펌웨어 | clock 수 | 재생표 행 수 | 창 | 입력 대조군의 예측 첫 불일치 clock(시도) | 겹침 |
|---|---|---|---|---|---|---|---|
{tab}

## 4. 들지 않은 프로토콜·시험과 까닭

| 프로토콜 | 시험 | 까닭 |
|---|---|---|
{lt}

## 5. 실행과 시간

```
cd J/GATE/v3v4_20261222/board_rest_v4_20261225/{D}
PRECHECK_ONLY=1 bash run_board_inv5.sh      # 보드에 닿지 않음
bash run_board_inv5.sh
```

남은 펌웨어 1 차는 창 124 개에 73 분이었으므로, 한 실행 {mins} 분 안팎, 두 실행 {2 * mins} ~ {2 * mins + 10} 분으로 어림합니다. 시작 조건과 정지 조건은 앞선 재생과 같습니다.

## 6. 예측과 볼 수 없는 것

두 실행 모두 PASS, 입력 대조군의 첫 불일치는 3 절의 값과 4 clock 안. FPGA 에뮬레이션이고 입력은 시뮬레이션의 재생이며, 기대값은 RTL 시뮬레이션에서 나왔습니다. 프로토콜 규격과 그 판정은 지어낸 프로토콜 시험의 몫이고, 이 시험은 합격한 펌웨어가 칩의 FPGA 에서도 시뮬레이션과 같은 출력을 내는지를 봅니다.
"""
open("%s/PREREG_board_inv5.md" % D, "w").write(txt)
ok = nc.splitlines()[0].startswith("NAMECHECK PASS")
if ok:
    fl = sorted(os.path.relpath(os.path.join(r, f), D) for r, _, fs in os.walk(D) for f in fs
                if not f.startswith("SHA256SUMS_board_inv5") and not os.path.relpath(r, D).startswith("log/precheck"))
    open("%s/SHA256SUMS_board_inv5.txt" % D, "w").write("".join("%s  ./%s\n" % (sha(os.path.join(D, f)), f) for f in fl))
else:
    if os.path.exists(D + "/SHA256SUMS_board_inv5.txt"):
        os.remove(D + "/SHA256SUMS_board_inv5.txt")
print(nc.strip())
print("BOARD_INV5 protocols %d own %d ownin %d windows %d closed %s; left %d; sums %s" % (len(prot), len(own), len(inn), win, CLOSE, len(left), "written" if ok else "NOT written (names)"))
