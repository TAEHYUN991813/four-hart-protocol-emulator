<!-- r3_full 등록의 덧붙임 ADD2: 판정 2 의 기대(fwload 열)가 틀린 것을 결과 4 개를 본 뒤 적음 (sub2, 2026-12-23 21:24:44 KST) -->
# ADD2: 판정 2 의 fwload 열

- 본 결과: linux-mini 에서 끝난 test_rmii, test_su_tbl_rxw, test_reset_x, test_su_flush 넷(모두 기대한 시험 수, FAIL 0). 넷 모두 로그에 FWLOAD 줄이 0 개입니다. 그 가운데 셋(rmii, reset_x, su_flush)은 expected_runs.tsv 의 fwload 가 1 입니다.
- 원인: fwload 열은 tools/sim_gap_check.py 의 read_files 로 만들었습니다. 이 함수는 낡은 실행을 넉넉히 찾으려고 import 를 따라가며, 문자열 상수(docstring 포함)에 적힌 .pe 이름을 모두 셉니다. 그래서 "run 이 펌웨어를 조립한다" 의 기대로는 맞지 않습니다. test_rmii 는 docstring 에 firmware/rmii_pb.pe 를 적었고 PHY 모델만 시험합니다. test_reset_x 는 펌웨어를 싣지 않는 리셋 시험으로, test_su_chip 을 import 하는 바람에 1 이 되었습니다.
- 등록문의 판정 2 는 그대로 두고(위 셋은 그 기준으로는 FAIL), 함께 다음 판정 2' 를 적습니다. 2': 모든 run 에서 FWLOAD 줄의 name 이 트리의 펌웨어 파일이면 sha256 앞 16 자가 그 파일 글의 sha256 과 같고, 아니면 "test text" 나 "<파일>+test text" 입니다. FWLOAD 가 0 인 run 은 목록으로 적고 판정에 넣지 않습니다. 어느 쪽을 쓸지는 지휘가 정합니다.
- 이 덧붙임은 결과 네 개를 본 뒤에 썼습니다. 다른 판정(1, 3, 4)과 예측은 바꾸지 않습니다.
