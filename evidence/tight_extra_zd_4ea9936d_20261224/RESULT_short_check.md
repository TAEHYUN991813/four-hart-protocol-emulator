# G2 ADD4 자극의 짧은 확인 결과 (등록 뒤에 본 것, sub3 2026-12-23 17:55)
- 등록(ADD4, 17:48:31 도장) 때 SDF 세 corner 확인은 아직 돌고 있었고 결과를 보지 않았습니다. 아래는 그 뒤에 본 결과입니다.
- _tight_v4 만, 4ea9936d, 이 PC, hold_ffs 열두 D 핀의 0/1 변화 수(0 폭 변화는 세지 않음):
  - slow: u_in.on 5, tq0[3] 11, smpr[3] 11, start3[9] 11, u_host.tx_sr[4] 13, 나머지 7 개 0(기존 자극이 움직이는 것), sdf_errors 0, PASS
  - typ: u_in.on 5, tq0[3] 5, smpr[3] 11, start3[9] 11, u_host.tx_sr[4] 11, 나머지 7 개 0, sdf_errors 0, PASS
  - fast: u_in.on 5, tq0[3] 11, smpr[3] 11, start3[9] 11, u_host.tx_sr[4] 13, 나머지 7 개 0, sdf_errors 0, PASS
- 지연 0: u_in.on 0(보정 범위 밖, 등록 2 절의 예측대로), 나머지 셋 11.
- u_dly on_q[4] 가 세 corner 모두에서 움직였으므로 ADD4 의 "멈추고 다시 등록" 조건은 일어나지 않았습니다.
- 기록: GATE/_scratch_sub3_20261223/g2v4_sdf_{slow,typ,fast}/run.log, g2v4_zd/run.log, g2v4_rtl/test/probe_rtl.log
