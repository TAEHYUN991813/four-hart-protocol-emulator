<!-- sigrok 목록의 새 행을 만드는 하위 에이전트가 따를 규칙과 파일 꼴(sub3, 2026-12-26) -->
# 새 행을 만드는 규칙

계획(`PLAN_sigrok_list.md`, 도장 00:16:34)의 3 절 조건과 5 절의 행을 따릅니다. 행 이름 = sigrok 디코더 이름.

## 지킬 것
- 작업 트리 `07_WT/sigrok_list_sub3_20261226` 의 `src/`, `test/`, `firmware/`, `tools/` 는 읽기만 합니다. 새 파일은 모두 `heldout/sigrok_list/` 안에: 펌웨어 `fw/<row>.pe`(+ 심은 오류 `fw/<row>_bug*.pe` 하나 이상), 시험 `test/test_<row>.py`, 메모 `notes/<row>.md`.
- 모든 명령은 `taskset -c 4,8 nice -n 19` 로. 시뮬레이션은 run_row.sh 가 코어 5, 6 에 묶어 돌립니다(12-26 00:4x 부터). 큰 임시 파일은 /dev/shm. git commit, push 는 하지 않습니다. 보드·JTAG·G474 는 건드리지 않습니다.
- 새 소스 파일 첫 줄은 한국어 역할 주석. 줄 끝 주석 뒤에 코드가 오지 않게.
- 바깥 판정기는 sigrok 하나뿐입니다. 시험은 sigrok 에 기대지 않고 규격(또는 데이터시트)으로 쓴 모델로 판정합니다. 디코더 소스만 보고 만들었다면 notes 에 그렇게 적습니다.

## 시험(test_<row>.py)이 할 일
- 펌웨어 경로는 `os.environ["ROW_FW"]`. `from test import Bench`, `from fw_host import ...`(test/test_morse.py 를 본보기로).
- 칩이 선로에서 장치나 호스트 역할을 하게 하고, 모델로 기대값을 판정하고, 끝에 late flag 0 을 확인(`@no_late_at_end` 또는 `bench.no_late`).
- `os.environ["ROW_OUT"]/expect.json` 을 씁니다: `{"pd": "<sigrok -P 스택, 채널은 p0..p7>", "ann": "<sigrok -A 꼴>", "expect": [<디코더가 내야 할 주석 글자들, 차례대로>], "flip": {"ch": "p<n>", "t_ns": <뒤집을 시작>, "dur_ns": <길이>}, "t_from_ns": <선택>, "t_to_ns": <선택>, "speed": "규격 | 느리게 | 시간축을 줄여(samplerate 를 몇 배로)", "samplerate_scale": <시간축을 줄인 경우만>}`. flip 은 expect 안의 비트 하나가 놓인 자리(그 비트 한 칸)입니다.
- 핀 기록은 run_row.sh 가 `EDGE_LOG` 로 남기고, VCD 는 `tools/sigrok_judge.py` 의 `vcd_from_edges` 로 만듭니다(20 ns = 1 클록).

## 행이 끝났다고 할 조건(스스로 확인하고 notes 에 적음)
1. `bash heldout/sigrok_list/run_row.sh <row>` 가 PASS.
2. `python3 heldout/sigrok_list/judge_row.py <row>` 가 `ROW_JUDGE <row> AGREES`(디코더가 expect 를 그대로 냄, 뒤집은 기록은 다름).
3. `FW=<row>_bug.pe bash heldout/sigrok_list/run_row.sh <row>` 가 FAIL(심은 오류가 잡힘).
4. notes/<row>.md: 출처(데이터시트·규격·문서 번호, 아니면 "디코더 소스만"), 디코더가 보지 않는 것(시간 여유, 오류 처리 한마디), 단어 수(peasm), 속도, 처음 실패와 까닭, 안 되면 그 까닭.
마지막 판정은 sub3 이 깨끗한 checkout 에서 judge_all.py 로 다시 돌린 결과입니다.
