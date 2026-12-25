<!-- claims A ADD5(042dc351, 네 줄)의 결과 (sub2, 2026-12-24 10:27:54 KST) -->
# claims A ADD5 on 042dc351: PASS

- 등록: PREREG_claims_A_v4_ADD5.md(08:42:09), .ots 08:42:11.05 확인, linux-mini 합 10(08:42:20) 확인 뒤 시작. 실행 08:43:05 ~ 10:27:20, linux-mini 네 줄(run_claims_A_v4_4l.sh), 코어 8-23, nice 10.
- 여덟 행 모두 rc 0, 끝 줄이 wall_s 를 빼고 ADD3(93de874c)·첫째(40a4adc3)·둘째(bb439ea9)와 같음(runs_A.tsv). equiv_gl PASS 6,251.5 s, fw_controls 3 of 3, test_py 19/19, shard 다섯 ok.
- 판정 줄의 AIG md5(ADD5 가 정한 대로): 이 실행 miter.aig b7f7435d1fd186f2fe961ac1ccb95d21, lemma.aig 7556b3d7aedaa763e65ee29e35190c14; ADD3 실행도 같은 값. write_aiger 에 -map 이 더해져도 증명에 들어가는 AIG 는 바뀌지 않음(예측대로).
- ADD4(5da4cfa1) 실행은 지휘 결정으로 멈췄고 끝난 행이 없었음(outA_5da4cfa1_stopped/).
