<!-- v2 uio_out 비트 9 행 재생의 sigrok 행을 ADD9l 선 레벨 규칙으로 다시 판정하는 등록 (지휘, 2026-12-22 21시대, 첫 판정 SHORT 4 건을 본 뒤, 재판정 실행 전) -->
# UIO_REJUDGE9L
- 원인: run_replay_v2_y03_uio.sh 에 r10 의 ADD9l 단계(line_level.py)가 없습니다. v1 의 PASS(replay_010e5ee1_20261217_2302)는 이 단계를 거친 판정이고, 단계가 있음을 norm.txt 의 LINE9L 줄로 확인했습니다.
- 규칙은 12-17 에 등록한 PREREG_ALLPROTO_ADD9l.md 그대로입니다(line_level.py sha256 906fcf7f…, 무변경). 바꾼 것은 norm13.py 대신 norm13_nopad.py(pad_in 열이 없는 캡처)뿐입니다.
- 대상 캡처: replay_80935b99_20261222_2105. 보드 재실행은 하지 않습니다.
- 행과 모드: line = 093_rffe_s1, 093_rffe_s2, 095_sbw, 086_psi5_s1(판정), 055_jtag_idcode, 000_abz(대조, PASS 여야 함). crop = 네 행(지금의 SHORT 가 재현되어야 함). invout(칩 출력 반전) = 네 행, otherexp(055 의 기대값) = 네 행 -> 하나라도 PASS 이면 그 행의 판정은 무효입니다.
- 결과를 인용할 때 첫 판정 SHORT, 원인(단계 누락), 오프라인 재판정임을 함께 적습니다.
