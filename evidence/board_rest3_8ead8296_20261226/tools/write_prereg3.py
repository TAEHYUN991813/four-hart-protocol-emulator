#!/usr/bin/env python3
# board3 의 등록문 PREREG_board_rest3.md 를 행 표·요약·빠진 행 목록과, 명단을 닫은 시각(date 로 읽은 값, 인자)으로 쓰는 도구 (sub2, 12-26)
"""usage: write_prereg3.py "<closing time from date>"   (run in board3; reads rows_rest3_summary.tsv, replay/rest3_rows.tsv, /dev/shm/left3.txt)"""
import csv, json, sys

CLOSE = sys.argv[1]; HM = CLOSE.split()[1][:5]
S = list(csv.DictReader(open("rows_rest3_summary.tsv"), delimiter="\t"))
R = [l.split("\t") for l in open("replay/rest3_rows.tsv") if not l.startswith("#") and not l.startswith("job\t")]
win = sum(len(json.load(open("plan/%s.json" % r[0]))["windows"]) for r in R if r[2] in ("own", "ownin")) + 2
ins = [r[0] for r in R if r[2] == "ownin"]
tab = "\n".join("| `%s` | %s | %s | %s | %s | %s |" % (r["job"], r["firmware"], r["clocks"], r["table_rows"], r["windows"], r["input_control"]) for r in S)
left = [l.rstrip("\n").split(" ", 2)[1:] for l in open("/dev/shm/left3.txt") if l.startswith("LEFT")]


def why(w):
    if w.startswith("pipeline not finished") or w.startswith("no overlap result"):
        return "time: the simulation, the pipeline or the overlap check had not finished when the list was closed (%s); not carried to a later set" % CLOSE
    if w.startswith("table longer"):
        return w.replace("needs a shorter test or two parts", "two parts do not work: the replayer always starts from reset, so the second part cannot start from the state where the first ended; a bit with a deeper player is needed")
    if w.startswith("shared pin"):
        return w + "; not in the verdict"
    return w


lt = "\n".join("| `%s` | %s |" % (j, why(w)) for j, w in left)
mins = max(1, round(win * 73 / 124))
txt = f"""<!-- 남은 펌웨어 3 차를 v4 재생기 비트로 재생하는 보드 시험의 사전 등록: 2 차와 같은 규칙, 명단을 닫은 시각({CLOSE})까지 준비된 행, 빠진 행과 까닭을 보드 실행 전에 고정 (sub2) -->
# PREREG board_rest3: 남은 펌웨어 3 차(본 {len(S)} 행)를 v4 비트로 재생하는 ZCU104 시험

보드 실행 전에 적었습니다. 행 명단은 {CLOSE} 에 닫았습니다(이 시각은 명단을 만든 스크립트가 `date` 로 읽은 값). 이 문서와 `SHA256SUMS_board_rest3.txt` 의 파일은 도장 뒤에 바꾸지 않습니다. 도장과 보드 실행은 지휘가 합니다. 이 폴더는 `J/GATE/v3v4_20261222/board_rest_v4_20261225/board3`, 1 차와 2 차는 `../board1`, `../board2` 입니다(J = `<work>`).

## 1. 비트, 실행기, 규칙

- 비트는 1·2 차와 같습니다: md5 8ead829630165cd6dbc4a3b185615acc(`BIT_MD5`).
- 실행기: `../board2` 의 `run_board_rest2.sh`, `run_replay_rest2_y03.sh` 사본입니다. 다른 점은 폴더, 행 표 이름, 등록 파일 이름, 증거 폴더 이름(`board_rest3_v4_<md5 8>_<시각>`), 그리고 2 차의 진단 단계를 뺀 것뿐입니다. 차이 전부: `runner_diff_board.txt`(21 줄), `runner_diff_replay.txt`(8 줄).
- 판정 규칙은 1·2 차와 같습니다(`tools/judge_board_newfw.py`, 바이트 그대로): 한 실행 PASS 는 055·000 PASS, own 행 모두 BOARD_OWN_JUDGE:PASS(불일치 0, 상태 98 % 이상), 기대값 음성 모두 FAIL, 입력 대조군 모두 CONTROL_OK(예측과 4 clock 안), INVALID 0. 전체 PASS 는 이어진 두 실행 모두 PASS. 첫 실행이 PASS 가 아니면 둘째를 하지 않습니다. 기준은 바꾸지 않았습니다.
- 사전 검사(보드에 닿지 않음)는 이 문서를 쓰기 전에 통과했습니다: {len(R) + 2} 행 ROWS_OK, PRECHECK_PASS.

## 2. 행 `replay/rest3_rows.tsv`

- own {len(S)} 행: 1·2 차에 없고, 명단을 닫을 때까지 파이프라인이 끝나 모의 판정까지 맞았으며(RTL 재생 SAME, 모의 판정 PASS, 기대값 음성 FAIL, 입력 음성 FAIL), 시뮬레이션에서 칩과 시험 쪽이 같은 핀을 동시에 다른 값으로 모는 clock 이 0 인 행입니다(`tools/overlap_check.py`). 재생표, 기대값, 음성은 1 차와 같은 도구와 규칙(`../board1/PREREG_board_rest1.md` 2 절)으로 만들었습니다. `104_sirc_rx` 는 재생표가 재생기 깊이를 넘는 `104_sirc`(송신 시험) 대신 같은 sirc 펌웨어의 수신 시험입니다.
- 입력 대조군 {len(ins)} 개({", ".join("`%s`" % x for x in ins)}): 1 bit 판(프로그램 첫 word 의 맨 위 bit)만 넣었습니다. 1 차에서 여러 word 를 뒤집은 판 둘과 1 bit 판 하나가 보드에서 예측과 어긋났으므로(원인 미확정), 여러 word 판은 쓰지 않습니다. 나머지 행은 입력 대조군 없이 둡니다.
- 한 실행은 행 {len(R) + 2} 개(대조 055, 000 포함), 창 {win} 개입니다.

| 행 | 펌웨어 | clock 수 | 재생표 행 수 | 창 | 입력 대조군의 예측 첫 불일치 clock |
|---|---|---|---|---|---|
{tab}

## 3. 실행과 시간

```
cd J/GATE/v3v4_20261222/board_rest_v4_20261225/board3
PRECHECK_ONLY=1 bash run_board_rest3.sh      # 보드에 닿지 않음
bash run_board_rest3.sh
```

1 차는 창 124 개에 73 분이었으므로, 한 실행은 창 {win} 개로 {mins} 분 안팎, 두 실행 {2 * mins} ~ {2 * mins + 10} 분으로 어림합니다. 시작 조건과 정지 조건은 1·2 차와 같습니다.

## 4. 예측

두 실행 모두 PASS. 입력 대조군의 첫 불일치는 2 절의 값과 4 clock 안. VCCINT 는 앞선 실측 이하.

## 5. 이 시험에 들지 않은 행과 까닭

후보 표(`table_a.tsv`, 이 폴더에 사본)의 행 가운데 1·2 차에도 3 차에도 들지 않은 행입니다. 4 차는 없습니다: 남은 행은 아래 까닭으로 닫습니다.

| 행 | 까닭 |
|---|---|
{lt}

이 밖에 1 차의 `095_sbw`(공유 핀 동시 구동, 칩 전용 출력도 그 구간에서 다름, `../board2/PREREG_board_rest2.md` 0 절)와, 2 차 진단 단계의 가린 판정 네 행은 3 차에 다시 넣지 않습니다.

## 6. 볼 수 없는 것

1·2 차 등록문과 같습니다(FPGA 에뮬레이션, 재생된 입력, 기대값은 RTL 시뮬레이션).
"""
open("PREREG_board_rest3.md", "w").write(txt)
print("PREREG own %d ownin %d windows %d closed %s" % (len(S), len(ins), win, CLOSE))
