<!-- r3_full 등록의 덧붙임 ADD8: 블라인드 73 의 남은 시험을 세 PC 로 나눔 (sub2, 2026-12-24 01:23:10 KST, 결과 전) -->
# ADD8: 블라인드 73 을 linux-mini 와 taehyun 에도

- 지휘의 결정(12-24 01:20): r3_full 의 끝을 정하는 것은 블라인드 73 입니다(window-mini 가 blind4_on_v4 보다 1.67 배 느림). 바꾸는 것은 실행 장소뿐이고, 트리(eb4ff994, 세 PC 의 사본 파일 해시 17b19a38 이 같음), 명령(COCOTB_TEST_MODULES=test_<과제> COCOTB_TESTCASE=<시험> COCOTB_RANDOM_SEED=<공식 씨앗>), 판정은 그대로입니다.
- 01:20:16 에 깊은 BMC 셋을 멈춰 window-mini 에 자리 셋이 났고, run_blind3.sh 가 그 자리에 긴 시험부터 넣었습니다(amiga_kbd 실시간 둘, mbus_addresses).
- 전환(switch_to_blind4.sh): r3_full 의 215 개가 모두 claim 되면 run_blind3.sh 와 그 xargs 를 멈춥니다(도는 시험은 그대로). 이미 START 한 시험은 claim4/ 에 먼저 잡고, run_blind4.sh 가 남은 시험을 window-mini, linux-mini, taehyun 의 일꾼(8, 6, 4)으로 나눕니다. 한 시험은 claim4/<시험> 의 mkdir 하나로만 가져가므로 두 곳에서 돌지 않습니다.
- 자리: PC 마다 잠금 안에서 합을 읽고 시작하고, vvp 가 하나 늘어난 것을 본 뒤 잠금을 풉니다. 한도는 window-mini 8(vvp + 깊은 BMC 표지), linux-mini 16(vvp + 증명), taehyun 8(vvp)이고, PAUSE_<PC> 가 있으면 새 시험을 시작하지 않습니다(ISPD).
- 08:30 규칙: window-mini v4 실행 시간 e 에 배율(window-mini 1.3, taehyun 1.3, linux-mini 2.2)을 곱해 08:30 까지 남은 시간보다 크면 그 PC 에서는 시작하지 않습니다.
