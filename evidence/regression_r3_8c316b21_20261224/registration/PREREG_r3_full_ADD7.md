<!-- r3_full 등록의 덧붙임 ADD7: 블라인드 실행기의 합 초과와 고친 실행기 (sub2, 2026-12-23 23:48:35 KST) -->
# ADD7: 블라인드 73 실행기의 잘못과 교체

- 무엇이 잘못됐나: run_blind2.sh 의 관문은 window-mini 의 합(vvp + 깊은 BMC 표지)을 읽는 것과 시험을 시작하는 것 사이에 잠금이 없었습니다. blind4_on_v4 가 끝난 23:38:14 직후, 여섯 줄이 23:38:15 에 같은 "합 6" 을 읽고 모두 시작해 합이 12 가 되었습니다(지휘가 23:38:27 에 셈: vvp 9 + 깊은 BMC 준비 3).
- 조치(지휘 지시): 23:39:00 에 run_blind2.sh 와 그 xargs 를 멈췄고, 23:39:30 에 막 시작한 여섯 가운데 넷(test_mbus_repeat_after_time_limit, test_amiga_kbd_computer_real_timeout, test_amiga_kbd_keyboard_real_timeout, test_mbus_faults)을 window-mini 에서 PID 로 멈췄습니다. 시작한 지 약 75 초였고 결과는 없습니다. 이 넷은 FAIL 이 아니라 결과 없이 끊긴 것이며, 처음부터 한 번 다시 돌립니다. 그 부분 로그는 blind/interrupted/ 로 옮겨 판정에 넣지 않습니다. test_mbus_300 과 test_x10_realtime_rx 는 그대로 돕니다. 멈춘 뒤의 합은 8 입니다(23:39:33: vvp 5 + 깊은 BMC 3).
- 새 실행기 run_blind3.sh(run_blind2.sh 의 사본을 고침): flock 잠금 안에서 합을 읽고, 시험을 시작하고, window-mini 의 vvp 가 하나 늘어난 것을 본 뒤(최대 180 s) 잠금을 풉니다. 띄운 시험은 잠금 fd 를 닫습니다. 합에는 누가 띄웠든 window-mini 의 모든 vvp(sub3 의 실행 포함)와 깊은 BMC 표지가 들어갑니다. 08:30 규칙은 잠금 안에서 다시 봅니다. 대상은 jobs3.tsv(73 에서 도는 둘을 뺀 71, 멈춘 넷 포함)입니다.
- 대조(23:40~23:47, blind/ctl_lock/): 가짜 시험 여섯(window-mini 에 vvp 라는 이름의 sleep 150 s)을 한꺼번에 넣고 한도를 그때 합 + 2(=10)로 두었습니다. 시작은 잠금 아래서 하나씩 일어났고, 5~10 초 간격으로 센 합의 최댓값은 9 로 한도를 넘지 않았습니다. 가짜 시험 둘이 같은 파일을 덮어쓰려다 하나가 실패해, 가짜 둘이 동시에 도는 경우는 대조에서 보지 못했습니다.
