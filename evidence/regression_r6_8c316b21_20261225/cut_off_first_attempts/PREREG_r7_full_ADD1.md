# r7_full 덧붙임 1: PC 가 꺼져 끊긴 여덟 run 을 처음부터 다시 돌림

- 쓴 시각: 2026-12-25 12:22:29. 이 글의 도장을 찍은 뒤에 여덟 run 을 다시 넣습니다.
- 근거 규칙: PREREG_r6_full_copy.md 59 행. "분배기 밖에서 온 TERM 으로 죽어 `failed` 줄이 남은 run 은 FAIL 로 두고 다시 넣지 않습니다(추정으로 지우지 않음). 그런 일이 생기면 원인을 적고 덧붙임으로 다룹니다."

## 일어난 일

- 2026-12-25 12:17:10 에 window-mini 의 Linux(WSL)가 스스로 꺼졌습니다(wsl_journal.txt). WSL 은 열려 있는 세션이 하나도 없으면 Linux 를 끕니다. 마지막 세션을 가지고 있던 다른 대회의 작업이 12:16:39 에 끝났습니다. 이 회귀의 run 은 세션에서 떨어져 나가 돌므로 Linux 를 켜 두지 못합니다.
- 켜 두는 세션을 따로 열어 두어야 했는데, 이 회귀를 시작할 때 지휘가 그 일을 빠뜨렸습니다.
- 그때 window-mini 에서 돌던 여덟 run 이 끊겼습니다: blind.test_mbus_300, test_amiga_kbd_edge, test_can_b500, test_ds1302_edge.rest, test_hdq_ext, test_mbus.rest, test_modbus_master, test_wiegand.
- 꺼질 때 받은 종료 신호 때문에 cocotb 가 돌던 시험과 아직 시작하지 않은 시험을 모두 failed 로 적었습니다. 분배기는 등록된 대로 여덟 run 을 FAIL 로 적었습니다(FAIL_first.txt, first_rows_summary.tsv).

## 끊긴 것뿐이라는 확인 (check_cutoff.py, check_cutoff.out)

여덟 로그가 모두 다음 조건을 지킵니다.
1. 마지막 기록이 "System is powering down"(12:17:10.043) 뒤 5 초 안입니다(실제 0.27 ~ 0.29 초).
2. 마지막 줄이 `make: *** […: sim] Terminated` 이고, 결과 파일과 끝 표지가 없습니다.
3. failed 줄이 모두 같은 시뮬레이션 시각에 있고, 그 뒤에 통과한 시험이 없습니다. 돌던 시험은 하나이고 나머지는 시작하지 않았습니다(돈 시간 0).
4. AssertionError, Traceback, ERROR 줄이 없습니다.

## 하는 일

- 여덟 run 을 처음부터 한 번 더 돌립니다. 커밋, 트리, 명령, seed, 도구, 시간 제한, 분배기는 그대로입니다. 분배기의 표식(q/claim/<run>)만 add1_cutoff/claims_first/ 로 옮겨 다시 대기열에 들어가게 합니다. 다른 PC 에서 돌 수 있습니다.
- 첫 시도의 기록(q/FAIL.txt, q/summary_all.tsv 와 q/finished.tsv 의 줄, 로그)은 지우거나 고치지 않습니다. 로그의 사본은 first_attempts/ 에 있습니다.
- 다시 돌린 run 이 실패하면 그 run 은 FAIL 이고 다시 돌리지 않습니다. 결과 없이 끝나면 원래 규칙(한 번만 다시)을 따릅니다.
- 이 덧붙임은 이 여덟 run 에만 적용합니다. 다시 끊기는 일이 생기면 새 덧붙임을 씁니다.

## 판정 (judge_add1.sh)

- (a) 등록된 판정 도구를 그대로 돌립니다. 첫 시도 여덟 줄이 남아 있으므로 판정 1 과 3 은 NOT_PASS 로 나와야 합니다.
- (b) q/summary_all.tsv 에서 첫 시도 여덟 줄만 뺀 사본에서 같은 도구를 돌립니다. 이 결과로 정합니다.
- 두 출력을 모두 증거에 넣습니다. 통과하면 "PC 가 꺼져 끊긴 여덟 run 을 다시 돌린 뒤 통과" 라고 적습니다. 첫 시도를 적지 않고 "모두 통과" 라고 쓰지 않습니다.

## 이 글을 쓸 때 본 것

- 끝난 run 27 개는 모두 통과했습니다. 여덟 run 의 첫 로그를 읽었습니다. 다시 돌린 결과는 아직 없습니다.

## 다시 생기지 않게 한 일

- 12:18:34 부터 window-mini 에 세션 하나를 432,000 초 동안 열어 두었습니다. 그 뒤 Linux 가 다시 켜진 흔적이 없습니다(pid 1 의 시작 12:18:01).
