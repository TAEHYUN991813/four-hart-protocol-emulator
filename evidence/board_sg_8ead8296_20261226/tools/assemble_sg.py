#!/usr/bin/env python3
# sigrok 목록 행의 보드 묶음(board_sg)을 만드는 도구: linux-mini 의 sg_table.tsv 에서 READY 인 행만, 입력 대조군은 1 bit 판만, 등록문까지 씀 (assemble_board3.py·write_prereg3.py 의 사본) (sub2, 12-26)
"""usage: assemble_sg.py <board_rest folder> "<closing time from date>"   (reads fetch/lm/sg_table.tsv and fetch/lm/{boardtab,play,plan,rexp,log})"""
import json, os, re, shutil, sys

B = os.path.abspath(sys.argv[1]); CLOSE = sys.argv[2]; os.chdir(B); S = "fetch/lm"; D = "board_sg"
T = [l.rstrip("\n").split("\t") for l in open(S + "/sg_table.tsv")]
take = [t[0] for t in T if t[2] == "READY"]; left = [(t[0], t[2]) for t in T if t[2] != "READY"]
for d in ("replay", "boardtab", "play", "plan", "rexp", "log"):
    shutil.rmtree("%s/%s" % (D, d), ignore_errors=True); os.makedirs("%s/%s" % (D, d))
own, inn = [], []
for j in take:
    t = open("%s/log/%s.pipe.txt" % (S, j), errors="replace").read(); row = j[3:]; fw = row + ".pe"
    try0 = bool(re.search(r"^NEG_INPUT \S+ load.*top bit", t, re.M))
    for k in [j] + ([j + "__in"] if try0 else []):
        shutil.copy("%s/boardtab/%s.tsv" % (S, k), "%s/boardtab/" % D); shutil.copy("%s/play/%s.json" % (S, k), "%s/play/" % D)
        x = json.load(open("%s/plan/%s.json" % (S, k))); x["play_json"] = "nf/play/%s.json" % k; json.dump(x, open("%s/plan/%s.json" % (D, k), "w"))
    for f in [j + ".json", j + "_neg.json"] + ([j + "__in.predict"] if try0 else []): shutil.copy("%s/rexp/%s" % (S, f), "%s/rexp/" % D)
    shutil.copy("%s/log/%s.pipe.txt" % (S, j), "%s/log/" % D)
    own.append((j, fw)); inn += [(j, fw)] if try0 else []
L = ["# sigrok 목록 행 표(12-26, sub2): 대조 055·000, own 행(기대값 음성 <기대값>_neg.json), ownin 행(1 bit 판만)", "job\tfirmware\tkind\tplay\tref\tila_pos",
     "055_jtag_idcode\tjtag_idcode.pe\tsigrok\tadd14c/boardtab/055_jtag_idcode.tsv\texpect/055_jtag_idcode.json\t1024", "000_abz\tabz.pe\tsigrok\tadd14c/boardtab/000_abz.tsv\texpect/000_abz.json\t1024"]
L += ["%s\t%s\town\tnf/boardtab/%s.tsv\tnf/rexp/%s.json\t1024" % (j, f, j, j) for j, f in own]
L += ["%s__in\t%s\townin\tnf/boardtab/%s__in.tsv\tnf/rexp/%s.json\t1024" % (j, f, j, j) for j, f in inn]
open("%s/replay/sg_rows.tsv" % D, "w").write("\n".join(L) + "\n")
win = 2; summ = []
for j, f in own:
    d = json.load(open("%s/plan/%s.json" % (D, j))); n = sum(1 for _ in open("%s/boardtab/%s.tsv" % (D, j))); win += len(d["windows"])
    pr = open("%s/rexp/%s__in.predict" % (D, j)).read().split()[1] if (j, f) in inn else "-"
    if (j, f) in inn: win += len(json.load(open("%s/plan/%s__in.json" % (D, j)))["windows"])
    summ.append((j, f, d["end_clk"], n, len(d["windows"]), pr))
open("%s/rows_sg_summary.tsv" % D, "w").write("job\tfirmware\tclocks\ttable_rows\twindows\tinput_control\n" + "".join("%s\t%s\t%s\t%d\t%d\t%s\n" % x for x in summ))
tab = "\n".join("| `%s` | %s | %s | %s | %s | %s |" % x for x in summ)
lt = "\n".join("| `%s` | %s |" % (j, w) for j, w in left) or "| - | none |"
mins = max(1, round(win * 73 / 124))
txt = f"""<!-- sigrok 목록의 새 펌웨어를 v4 재생기 비트로 재생하는 보드 시험의 사전 등록: 남은 펌웨어 재생과 같은 규칙, 명단을 닫은 시각({CLOSE})까지 준비된 행을 보드 실행 전에 고정 (sub2) -->
# PREREG board_sg: sigrok 목록의 새 펌웨어 {len(own)} 행을 v4 비트로 재생하는 ZCU104 시험

보드 실행 전에 적었습니다. 행 명단은 {CLOSE} 에 닫았습니다(이 시각은 명단을 만든 도구가 받은 `date` 의 값). 이 문서와 `SHA256SUMS_board_sg.txt` 의 파일은 도장 뒤에 바꾸지 않습니다. 도장과 보드 실행은 지휘가 합니다. 이 폴더는 `J/GATE/v3v4_20261222/board_rest_v4_20261225/board_sg` 입니다(J = `<work>`).

## 1. 무엇을, 무엇으로

- 대상: 저장소 커밋 f2c7d505 의 `heldout/sigrok_list/` 가운데 sigrok 판정을 통과한 새 펌웨어 20 개(`fw/<행>.pe`; `iec` 는 저장소 `firmware/` 의 사본이라 빼고, `lpc` 는 판정이 DIFFERS 라 뺌). 시험은 행마다 하나(`test/test_<행>.py`)이고, 재생표도 행마다 하나입니다.
- 기대값: f2c7d505 의 src·test·firmware·tools 와 그 행의 시험을, `run_row.sh` 와 같은 꼴(작업 트리의 사본, `ROW_FW` 로 펌웨어)로 비트와 같은 `-DSYNTHESIS` 를 더해 돌린 Icarus 11.0·cocotb 2.0.1 시뮬레이션(`tools/sim_sigrok.sh`). 재생표, 창 계획, 기대값, 음성은 남은 펌웨어 재생과 같은 도구와 규칙(`../board1/PREREG_board_rest1.md` 2 절, `tools/sg_prepare.sh`)입니다.
- 비트: md5 8ead829630165cd6dbc4a3b185615acc(`BIT_MD5`), 앞선 재생과 같음.
- 실행기: `../board3` 의 `run_board_rest3.sh`, `run_replay_rest3_y03.sh` 사본입니다. 다른 점은 폴더, 행 표 이름, 등록 파일 이름, 증거 폴더 이름(`board_sg_v4_<md5 8>_<시각>`)뿐입니다. 차이 전부: `runner_diff_board.txt`(18 줄), `runner_diff_replay.txt`(8 줄).

## 2. 규칙

남은 펌웨어 재생 1·2·3 차와 같습니다(`tools/judge_board_newfw.py`, 바이트 그대로). 한 실행 PASS 는 055·000 PASS, own 행 모두 BOARD_OWN_JUDGE:PASS(불일치 0, 상태 98 % 이상), 기대값 음성 모두 FAIL, 입력 대조군 모두 CONTROL_OK(예측과 4 clock 안), INVALID 0. 전체 PASS 는 이어진 두 실행 모두 PASS. 첫 실행이 PASS 가 아니면 둘째를 하지 않습니다. 행에 드는 조건도 같습니다: RTL 재생 SAME, 모의 판정 PASS, 기대값 음성 FAIL, 입력 음성 FAIL, 시뮬레이션에서 칩과 시험 쪽이 같은 핀을 동시에 다른 값으로 모는 clock 이 0, 재생표 262,144 행 이하. 입력 대조군은 1 bit 판만 넣습니다.

## 3. 행 `replay/sg_rows.tsv`

own {len(own)} 행, 입력 대조군 {len(inn)} 개, 대조 055·000. 한 실행은 행 {len(own) + len(inn) + 2} 개, 창 {win} 개입니다.

| 행 | 펌웨어 | clock 수 | 재생표 행 수 | 창 | 입력 대조군의 예측 첫 불일치 clock |
|---|---|---|---|---|---|
{tab}

## 4. 들지 않은 행과 까닭

| 행 | 까닭 |
|---|---|
{lt}

## 5. 실행과 시간

```
cd J/GATE/v3v4_20261222/board_rest_v4_20261225/board_sg
PRECHECK_ONLY=1 bash run_board_sg.sh      # 보드에 닿지 않음
bash run_board_sg.sh
```

남은 펌웨어 1 차는 창 124 개에 73 분이었으므로, 한 실행 {mins} 분 안팎, 두 실행 {2 * mins} ~ {2 * mins + 10} 분으로 어림합니다. 시작 조건과 정지 조건은 앞선 재생과 같습니다.

## 6. 예측과 볼 수 없는 것

두 실행 모두 PASS, 입력 대조군의 첫 불일치는 3 절의 값과 4 clock 안. FPGA 에뮬레이션이고 입력은 시뮬레이션의 재생이며, 기대값은 RTL 시뮬레이션에서 나왔습니다. 프로토콜 규격과 sigrok 판정은 `heldout/sigrok_list/` 의 몫이고, 이 시험은 그 펌웨어가 칩의 FPGA 에서도 시뮬레이션과 같은 출력을 내는지를 봅니다.
"""
open("%s/PREREG_board_sg.md" % D, "w").write(txt)
print("BOARD_SG own %d ownin %d windows %d closed %s; left %d" % (len(own), len(inn), win, CLOSE, len(left)))
