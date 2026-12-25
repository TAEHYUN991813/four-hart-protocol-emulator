<!-- newfw_v4 등록의 덧붙임 ADD1: 자리 재배치만 (sub2, 2026-12-23 20:2x, 결과 전) -->
# ADD1: 자리 재배치

- 바꾼 것: 어느 PC 에서 도는지만. 대상 25 모듈, 커밋 40a4adc3, 판정, 예측은 PREREG_newfw_v4.md 그대로입니다.
- linux-mini 의 첫 실행기(xargs, 세 줄)는 아직 시작하지 않은 모듈이 남은 채로 멈춥니다(PID 로 xargs 만). 이미 돌던 셋(test_seatalk1_rx, test_rcmm, test_pocsag_rx)은 끝까지 돕니다.
- 남은 14 모듈: fpga-work 네 줄(jobs_pc.tsv: can_gen, can_fc, pocsag_bound, inject_can, can_dist, sbw, dmx512, tcp_echo_judgecap; 코어 0-9, nice 19, 부하 평균 40 이상이면 새 모듈을 시작하지 않음), linux-mini 새 두 줄(jobs_linuxmini2.tsv: modbus256, hx711_bound, tcp_echo_bounds, psx_pad, spi_master_mcs, tm1638_bound; 코어 8-23, nice 19). taehyun 의 두 줄은 그대로입니다.
- 한 모듈이 두 곳에서 돌게 되면(예: 멈추기 전에 xargs 가 새 모듈을 시작한 경우) 두 결과를 모두 판정에 셉니다. 하나라도 FAIL 이거나 수가 다르면 그 모듈은 FAIL 입니다.
- fpga-work 의 사본은 GATE/v3v4_20261222/newfw_v4/tree (40a4adc3, 같은 방법), 실행기는 regress_v4/run_mod.sh.
