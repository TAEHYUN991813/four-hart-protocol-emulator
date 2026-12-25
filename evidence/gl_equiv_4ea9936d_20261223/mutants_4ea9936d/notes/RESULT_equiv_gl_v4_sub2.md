<!-- v4 netlist(4ea9936d) 변이 15 개의 결과와 G5 판정 (sub2, 2026-12-24). 등록 PREREG_gl_mutants_4ea9936d_sub2.md, 덧붙임 ADD1~ADD6, 지휘의 결정 DECISION_undecided_director.md 와 그 ADD1 -->
# RESULT: v4 netlist 변이 (등가 검사의 대조)

(가) 12-23 21:49 에 정한 조건(swap_shmwe 를 뺀 14 개를 등록한 스크립트가 모두 KILLED-CEX 로 냄)은 12/14 로 충족하지 못했습니다.
(나) 결론이 나지 않은 셋을 본 뒤, 12-23 23:28:32 의 지휘 결정(DECISION_undecided_director.md, 도장 23:28:34)으로 규칙을 바꿨습니다. 찾은 방법과 관계없이, 리셋부터 입력 제약을 지키며 같은 miter 의 출력을 1 로 만드는 구체적인 입력 열을 검출로 셉니다.
(다) 그 규칙으로 14/14(스크립트 12, 재생 2)이고, swap_shmwe 는 이 수에 넣지 않습니다.
사실로는 15 개 모두 리셋부터의 반례가 있습니다(스크립트 12, 재생 3). 판정의 분모는 바꾸지 않습니다.

## 스크립트의 판정 (등록 그대로, 바꾸지 않음)

MUT_TIMEOUT 14,400 s, BMC 900 s. linux-mini 와 window-mini 의 요약을 count_mutants_sub2.sh 로 새로 받아 셈(이름 15 개가 한 번씩).

```
tie_uo2              KILLED-CEX         linux-mini 2026-12-23 22:06:18
tie_pinoe0_d         KILLED-CEX         linux-mini 2026-12-23 20:13:01
nand_nor_st4         KILLED-CEX         linux-mini 2026-12-23 22:07:38
swap_st4             KILLED-CEX         linux-mini 2026-12-23 20:04:05
xor_xnor_capaddr0    KILLED-CEX         linux-mini 2026-12-23 20:12:18
swap_capwe           KILLED-CEX         linux-mini 2026-12-23 20:37:36
swap_shmaddr0        KILLED-UNDECIDED   linux-mini 2026-12-23 23:25:46
nor_nand_uo6         KILLED-CEX         window-mini 2026-12-23 19:29:07
swap_txsr0           KILLED-CEX         window-mini 2026-12-23 18:58:21
swap_gpo             KILLED-CEX         window-mini 2026-12-23 18:58:50
swap_paddr0          KILLED-CEX         window-mini 2026-12-23 18:47:31
swap_p1addr0         KILLED-CEX         window-mini 2026-12-23 18:24:00
swap_shmwe           KILLED-UNDECIDED   window-mini 2026-12-23 21:48:05
and_or_shm1we        KILLED-UNDECIDED   window-mini 2026-12-23 22:39:15
tie_rsts_d           KILLED-CEX         window-mini 2026-12-23 18:24:49
COUNT KILLED-CEX 12, KILLED-UNDECIDED 3; total 15 of 15
```

## 칸별 결과

| 변이 | 스크립트 | 재실행 | 더 깊은 BMC (bmc3 -F 300 -T 10800, 같은 reduced miter) | 재생 (리셋부터) |
|---|---|---|---|---|
| swap_shmaddr0 | KILLED-UNDECIDED (linux-mini, 14,400 s, BMC 65 frames 까지 반례 없음) | 하지 않음(지휘 결정) | 지휘의 결정으로 12-24 01:20:16 에 frame 74 에서 멈춤, frame 0~73 에서 반례 없음 | 검출: bad 첫 1 은 step 124,871, cons 0 |
| and_or_shm1we | KILLED-UNDECIDED (window-mini, 14,593 s, BMC 71 frames 까지 반례 없음) | KILLED-UNDECIDED (fpga-work, 12-23 22:53:00 ~ 12-24 03:08:04, netlist ef3ed318, lemma proved, main undecided 14,400 s, BMC 65 frames 까지 반례 없음) | 지휘의 결정으로 12-24 01:20:16 에 frame 74 에서 멈춤, frame 0~73 에서 반례 없음 | 검출: bad 첫 1 은 step 267, cons 0 |
| swap_shmwe | KILLED-UNDECIDED (window-mini, 13,458 s, BMC 반례 없음) | KILLED-UNDECIDED (linux-mini, 12-23 21:50:33 ~ 12-24 02:05:36, lemma proved, main undecided 14,400 s, BMC 65 frames 까지 반례 없음) | 지휘의 결정으로 12-24 01:20:16 에 frame 74 에서 멈춤, frame 0~73 에서 반례 없음 | 재생으로 검출, 결정에 따라 14 에 넣지 않음: bad 첫 1 은 step 267, cons 0 |

## 재생 (ADD5, ADD6)

- 입력: v4 1eecfff2 의 RTL 로 test_shm_dummy_read_no_steal 을 돌리고 dump 를 miter 입력(clk, rst_n, ena, ui_in, uio_in, SRAM 다섯의 A_DOUT)으로 좁혔습니다. 네 hart 가 u_shm 과 u_shm1 을 씁니다(1.225 ms 부터). 앞 300,000 step(3 ms)을 각 miter 의 입력 번호표로 바꿨습니다(vcd2stim.py, 한 step = clock edge 하나).
- miter: formal_replay 사본(write_aiger 에 -map 을 더하고 증명 없이 끝냄)으로 다시 만들었습니다. netlist md5 는 처음 실행과 같습니다(swap_shmaddr0 67b37b70, and_or_shm1we ef3ed318, swap_shmwe d4c7dab6).
- 결과(300,000 step, aigrun2):

| miter | md5 | bad 첫 1 | bad 1 인 step 수 | cons 첫 1 |
|---|---|---|---|---|
| identity | b7f7435d | 없음 | 0 | 없음 |
| swap_gpo (대조) | 1b3cd345 | 없음 | 0 | 없음 |
| swap_shmaddr0 | 8dfd2082 | 124,871 | 18,652 | 없음 |
| and_or_shm1we | 01fb326e | 267 | 104,658 | 없음 |
| swap_shmwe | 699baec4 | 267 | 284,815 | 없음 |

- 세 반례는 aigsim(OSS CAD Suite)으로도 같은 step 입니다(swap_shmaddr0 는 126,000 step, and_or_shm1we 와 swap_shmwe 는 400 step). 지휘가 따로 aigsim 으로 같은 값을 얻었습니다(swap_shmaddr0 와 and_or_shm1we 는 dump 에서 다시 만든 입력, and_or_shm1we 와 swap_shmwe 는 cex_sub2 의 파일). identity 는 같은 길이에서 0 입니다.
- swap_gpo 대조가 0 인 까닭: 바뀐 셀은 코어의 gpo[0] 다음 값입니다. 같은 시험을 gpo 까지 dump 해 다시 돌려 세니, 칩 gpo, u_core.gpo, u_core1.gpo 모두 bit 0 이 0 번 바뀌었습니다(replay_stim/gpo_count.txt). 이 입력은 그 셀을 지나지 않으므로 결정 문서의 대조 2 는 충족하지 못했고, ADD6 에서 이 입력이 반드시 지나는 KILLED-CEX 변이 둘(swap_txsr0, swap_p1addr0)을 대조로 더했습니다.
- 첫 재생의 잘못: swap_gpo 와 swap_shmaddr0 의 첫 재생은 0 step 이었습니다. miter 마다 입력 수가 다른데(2,183, 2,210, 2,271) 실행기가 이름 있는 입력 줄만 비교해 identity 의 2,183 자 줄을 넣었고, 시뮬레이터가 짧은 줄을 모두 건너뛰었습니다. 결과가 아니며(replay_stim/NOTE_attempt1_sub2.txt), 고친 실행기 replay_all2_sub2.sh 의 결과가 위 표입니다.
- 반례 입력 열과 miter: cex_sub2/(README.md 에 다시 보는 명령).

## 대조 (ADD6)

ADD6(도장 2026-12-24 00:04:41) 이 "더한 두 대조 가운데 하나라도 bad 가 1(그 step 까지 cons 0)" 을 재생 방법을 쓰는 조건으로 정했습니다. 같은 입력 열(각 miter 의 번호표로 다시 만듦, 300,000 step)의 결과:

| 대조 | miter md5 | netlist md5 (처음 실행과 같음) | bad 첫 1 | bad 1 인 step 수 | cons 첫 1 |
|---|---|---|---|---|---|
| identity | b7f7435d | 4ea9936d | 없음 | 0 | 없음 |
| swap_gpo (결정 문서의 대조, 이 입력이 지나지 않음) | 1b3cd345 | 356d4bd8 | 없음 | 0 | 없음 |
| swap_txsr0 (ADD6) | c056fa76 | 39ec2293 | 117,573 | 2,892 | 없음 |
| swap_p1addr0 (ADD6) | 49ec2898 | 1f3898f6 | 0 | 211,232 | 없음 |

더한 대조 둘 모두 bad 가 1 이 되고 cons 는 끝까지 0 이므로, 이 입력 열에서 재생기는 다름을 봅니다. 따라서 재생의 반례 둘(swap_shmaddr0, and_or_shm1we)을 결정 문서의 규칙대로 셉니다.

## 판정

- 스크립트 12(KILLED-CEX) + 재생 2(swap_shmaddr0, and_or_shm1we) = swap_shmwe 를 뺀 14/14 검출. swap_shmwe 는 재생으로 검출했지만 결정에 따라 이 수에 넣지 않습니다.
- 더 깊은 BMC 셋(window-mini, 12-23 23:32 시작)은 지휘의 결정으로 12-24 01:20:16 에 멈췄습니다. 셋 모두 frame 74 를 풀던 중이었고 frame 0~73 에서 반례는 없었습니다. 이유: 한 frame 에 수백 초가 걸려 남은 시간 안에 300 frames 에 닿지 못하고, 세 변이의 반례는 재생으로 이미 있으며, BMC 는 등가를 증명하지 못하므로 이 판정을 뒤집을 수 없습니다. 그 자리는 블라인드 73 에 씁니다.
- 재실행 둘(and_or_shm1we 는 fpga-work, swap_shmwe 는 linux-mini)은 등가를 증명하면 이 판정을 거둘 근거가 되므로 끝까지 돌렸습니다. 둘 다 KILLED-UNDECIDED 로 끝나(swap_shmwe 12-24 02:05:36, and_or_shm1we 03:08:04) 등가 증명은 없었고, 이 판정은 그대로입니다.

## 보충: swap_shmwe 의 지연 없는 게이트 시뮬레이션 (등록된 판정 아님)

test_shm 여섯을 바꾸지 않은 netlist(4ea9936d)와 swap_shmwe 사본(d4c7dab6)에서 돌렸습니다. 원본 6/6 통과, 사본 1/6 통과 5 실패입니다(shmwe_gl_v4/RESULT_shmwe_gl_v4_sub2.md). 재생의 반례와 같은 쪽을 가리킵니다.

G5_VERDICT: PASS
