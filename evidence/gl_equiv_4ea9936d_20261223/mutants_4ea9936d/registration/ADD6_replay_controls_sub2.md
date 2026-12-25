<!-- v4 netlist 변이 등록의 덧붙임 ADD6: 재생의 대조를 더함 (sub2, 2026-12-24 00:04:25 KST; swap_gpo 대조와 identity 대조의 결과를 본 뒤, 더한 두 대조와 세 변이의 재생 결과는 없을 때) -->
# ADD6: 재생 대조 둘을 더함

- 본 결과(ADD5 의 입력 열, 300,000 step): identity miter 는 bad 와 cons 가 끝까지 0(대조 1 통과). swap_gpo miter(1b3cd345, netlist 356d4bd8 = 처음 실행과 같음)도 bad 가 끝까지 0 입니다.
- 첫 시도의 무효: swap_gpo 와 swap_shmaddr0 의 첫 재생은 0 step 이었습니다(입력 수가 identity 와 달라 줄을 모두 건너뜀, NOTE_attempt1_sub2.txt). 실행기를 고친 사본 replay_all2_sub2.sh 로 다시 돌린 결과가 위의 것입니다.
- swap_gpo 가 0 인 이유로 보는 것: 바꾼 셀은 코어의 gpo[0] 다음 값을 만듭니다. test_shm_dummy_read_no_steal 의 펌웨어는 gpo 를 쓰지 않는 것으로 보입니다(확인은 아래 대조로 대신함). 그래서 swap_gpo 로는 이 재생기가 다름을 볼 수 있는지 판단되지 않습니다. 결정 문서의 대조 2 는 "충족 못함" 으로 그대로 적습니다.
- 더하는 대조(둘 다 스크립트에서 KILLED-CEX, 이 입력 열이 반드시 지나는 경로): swap_txsr0(호스트 MISO 시프트 u_host.tx_sr[0] 의 D, 시험이 1,000 번 읽음), swap_p1addr0(코어 1 u_prog1.u_sram 주소 비트 0, hart 2·3 이 늘 읽음). 같은 방법(formal_replay 사본, deep_bmc/build_replay_ctl_sub2.sh)으로 miter 를 만들고 같은 입력 열(그 miter 의 번호표로 다시 만듦)로 재생합니다.
- 판단: 더한 두 대조 가운데 하나라도 bad 가 1 이 되고(그 step 까지 cons 0), identity 가 0 이면 재생기가 다름을 볼 수 있다고 봅니다. 둘 다 0 이면 재생 방법은 이 입력 열에서 쓸 수 없다고 적고, 세 변이의 재생 결과를 검출로도 비검출로도 세지 않습니다.
