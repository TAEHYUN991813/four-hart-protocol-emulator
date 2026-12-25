<!-- v4 레이아웃의 max fanout 1 건(클럭 잎 버퍼)을 하드닝 수정 없이 공개하고 진행하기로 한 결정과 근거 (Jane 지휘, 2026-12-23) -->
# 결정: v4 의 max fanout 1 건은 고치지 않고 그대로 공개합니다

- 사실: clkbuf_leaf_525_clk_regs/X(sg13cmos5l_buf_8)가 9 개를 구동합니다. 한도는 8 입니다. 세 corner 모두 같은 한 건입니다. v2 는 0 건이었습니다.
- 등록된 관문 G4 의 기준은 hard_gate PASS 입니다. 이 도구의 4 번 항목은 클럭 잎 버퍼(clkbuf_leaf_*)를 표에 적고 그 밖의 fanout 만 불통과로 셉니다. 이 규칙은 11-14 의 커밋 9fb3b36b 부터 있었고 v4 때문에 만든 것이 아닙니다. v4 는 12-23 04:03 에 HARD_GATE PASS 입니다.
- 한도 8 은 셀 라이브러리의 default_max_fanout 입니다. 셀마다 잰 전기적 한계는 max_capacitance 와 max_transition 이고, 두 가지는 세 corner 모두 위반 0 입니다. 이 선의 배선 용량은 SPEF 로 0.115 pF 이고 buf_8 의 한도는 slow 에서 2.4 pF 입니다(핀 용량 9 개는 더하지 않은 값). 다만 잎 클럭 선 637 개 가운데 둘째로 큽니다.
- setup, hold, recovery, removal 은 이 버퍼의 실제 부하를 넣어 계산한 값이고 위반이 0 입니다.
- 다시 하드닝하면 넷리스트가 바뀌어 게이트 시뮬레이션, 지연 시뮬레이션, 등가 증명을 모두 처음부터 해야 합니다. 얻는 것은 위 숫자 하나입니다.

문서의 규칙
1. v2 의 문장 "no setup, hold, slew, capacitance or fanout violation" 을 v4 에 쓰지 않습니다. v4 는 "setup, hold, slew, capacitance 위반 0, fanout 은 클럭 잎 버퍼 하나가 라이브러리 기본 한도 8 을 1 넘음" 으로 적습니다.
2. RESULT_physical_v4.md 의 FAIL 표시는 v2 문장을 문턱으로 쓴 결과이므로 지우지 않습니다. 옆에 이 결정을 적습니다.
3. v2 보다 줄어든 여유(setup slow 1.813 -> 1.674 ns, removal fast 0.276 -> 0.118 ns)와 늘어난 전력(26.9 -> 27.6 mW)도 같은 표에 둡니다.
4. 사용자가 제출판을 고를 때 볼 v2 와 v4 비교표에 이 항목을 넣습니다.
