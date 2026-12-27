# RULES.md 덧붙임 3: 대조군 둘을 뺌, 셋째 PC, 칩 전체 등가 검사 도구, 그림자에서 버린 경우의 처리

글을 마친 시각(date 출력): 2026-12-27 05:46:36

1. **"같다"고 표시된 대조군 가운데 둘을 뺐습니다: 298 pe_progmem_001, 294 pe_dly_000.** 도장이 찍힌 ctl.ids 와 all.ids 는 그대로 두고, 실행기가 읽는 경우 목록(run/cases2.json, cases_wm.json, cases_lm.json, cases_rare.json)의 equal_controls 를 293, 295, 296, 297, 299, 300, 301, 302 여덟으로 바꿨습니다.
   - 298: 04:05:09 에 새 시험 test_open_host.test_waiting_injection_is_dropped 의 그림자에서 핀이 달랐습니다. 3절의 규칙대로 실행기가 새 경우를 띄우지 않고 04:06:40 에 멈췄습니다(그때까지 닫힌 것 35개, 모두 시험이 잡음). 원인은 방법이 아니라 표지였습니다. 캠페인의 등가 도구가 SRAM 매크로의 상수로 묶인 핀을 견주지 않았고, 칩의 자가 시험(test_mbist_chip.test_all_macros_pass)이 Icarus 에서 이 변이를 잡습니다. 빼고 04:11:29 에 이어서 돌렸습니다.
   - 294: 298 뒤에 "같다"고 표시된 19개를 모두 다시 검사하다가 찾았습니다(지연선의 탭을 전선으로 본 까닭). 그림자에서 경보가 난 적은 없습니다. window-mini 는 04:43:33, linux-mini 는 04:45:43 에 이것을 뺀 목록으로 다시 시작했고, 그때까지의 결과는 그대로 둡니다(다른 변이의 판정에 쓰이지 않는 사본입니다).
   - 19개를 다시 본 결과는 16개 같음, 3개 다름(셋째는 대조군에 없던 pe_dly_003)입니다. 표와 도구와 기록은 equiv_fix/ 에 있습니다. 남은 여덟 대조군은 모두 새 검사에서도 같습니다.
   - 잡힌 대조군(253 ~ 292)과 90 % 문턱(39개 가운데 36개)은 바꾸지 않았습니다.
2. **셋째 PC.** 결과의 표에서 PC 는 A(이 규칙을 쓴 PC), B(linux-mini), C(window-mini)로 적습니다. C 는 04:13:14 부터 씁니다(코어 16 ~ 23, 17:00 까지 새 경우, 18:00 에 끝).
   - 같은 소스에서 그 PC 가 스스로 빌드했고, 도구의 판은 같습니다(Verilator 5.053 devel, Icarus 11.0, Yosys 0.69+156, cocotb 2.0.1).
   - run/samecase.py 로 같은 경우(그림자 셋, 변이를 켠 실제 실행, Icarus 실행)를 세 PC 에서 돌려 시간만 뺀 결과 줄을 견주었습니다. B 와 C 는 줄이 모두 같았습니다. A 는 실제 실행과 Icarus 의 줄이 같고, 그림자에서는 달라진 사본의 목록이 같지만 옛 은행(bank2)이라 원본끼리의 첫 차이(ref [0, bf223a])가 남았으며 ethpb 벤치는 돌리지 않았습니다. A 에서는 그림자를 더 돌리지 않습니다. 이 확인은 04:55:56 에 끝났습니다. C 의 Icarus 판정은 그 전부터 닫힌 목록에 올라 다른 PC 가 같은 변이를 건너뛰게 했지만, 결과로 세는 것은 이 확인이 통과했기 때문입니다.
   - 경우 1,316개를 나눈 방법: 시간 순으로 늘어놓고 셋째마다 하나씩 B 에(439개, cases_lm.json), 나머지를 C 에(877개, cases_wm.json) 주었습니다. B 가 맡은 것 말고도 B 에서 먼저 돌릴 목록으로, 영향을 주는 경우가 130개 이하인 변이가 든 248개(cases_rare.json)를 따로 만들었습니다. 다음 경우를 고르는 순서는 도장이 찍힌 run_sim.py 의 규칙 그대로입니다.
3. **도구 셋을 더했습니다.**
   - tools/sec3.py: sec2.py 와 같고, 어느 모듈의 변이든 칩 전체 두 벌로 견줍니다. 모듈만 보면 다른데 칩 안에서는 그 입력이 오지 않는 변이를 위한 것입니다. EQUAL 만 셉니다. DIFFER 는 아무도 읽지 않는 때의 SRAM 주소 핀일 수 있으므로 "다르다"로 세지 않습니다.
   - equiv_fix/seq_equiv.py: sec2.py 와 sec3.py 를 하나로 합쳐 공개용으로 정리한 판입니다. 판정은 같습니다(19개를 두 번 돌림, 05:18:43 과 05:36:20 에 끝남).
   - run/mk_new_cases2.py: 새 시험의 시간 한도를 원본에서 잰 시간의 다섯 배(적어도 15초)로 하고, 설명에 "(only: 모듈)"이 있는 아주 긴 시험은 그 모듈의 변이만 돌립니다. 시간 초과를 잡힌 것으로 세지 않는 규칙은 그대로입니다.
4. **그림자에서 버린 경우.** 원본의 사본이 원본과 달라 버린 경우가 05:45 까지 C 에서 19개입니다(기록에 ref 가 있는 줄). 까닭은 시험의 내용을 보고 짐작한 것이며 하나씩 확인하지는 않았습니다. ㉮ 지연선이 켜진 시험 12개(test_dly 다섯, test_su_chip_fine_edges, test_usb_pb_fw 여섯): 사본은 핀이 바뀌는 때에만 계산되어 clock 사이의 지연된 edge 를 제때 내지 못하는 것으로 봅니다. ㉯ test_capture_deep 넷: 한 번도 쓰지 않은 SRAM 의 처음 값이 사본마다 다른 것으로 봅니다. ㉰ 나머지 셋(test_host_partial.test_control_partial_wired_faults, test_reset_release.test_staggered_release, test_host_bringup.test_control_firmware_faults)은 까닭을 모릅니다.
   이런 경우는 결과로 세지 않습니다. ㉮ 는 열린 변이 가운데 그 시험이 겨누는 모듈의 것만 변이를 켠 실제 실행이나 Icarus 로 직접 돌리고, ㉯ 와 ㉰ 는 처음 값을 0 으로 둔 실행(도장이 찍힌 run_sim.py 에 있는 --seed 0)으로 한 번 더 돌립니다. 판정은 늘 Icarus 입니다.
5. **Icarus 의 X.** Icarus 에서는 한 번도 쓰지 않은 SRAM 이 X 라서, 자가 시험(MBIST)의 핀을 바꾼 변이가 Verilator 에서는 실패하고 Icarus 에서는 통과한 일이 있었습니다(project_014, 045, 050, 089, 092, 095). 이런 것은 "잡힘"으로 세지 않았습니다. 새 자가 시험은 메모리에 아는 값을 먼저 쓴 뒤에 돌립니다.
6. **메모리 모델에 고장을 넣는 시험**은 Verilator 의 그림자로 돌릴 수 없어 tests_icarus/ 에 따로 두고 Icarus 로만 돌립니다(원본 통과, 변이 실패).
7. **덧붙임을 쓰기 전에 이미 본 것.** 05:44:06 까지 252개 가운데 109개가 닫혔습니다(대조군 20개는 따로). 새 시험이 원본에서 실패한 일이 이 글까지 몇 번 더 있었고, 모두 문서의 줄에 견주어 시험의 잘못이었습니다. 마지막 예: 보내는 중인 프레임에 하트가 쓴 값이 나가리라고 본 시험은 docs/architecture.md:269("A `st` here is dropped while ... feeds a frame")와 어긋나 지웠습니다.

새 파일의 sha256:
  7e0f544a060cef494613b898f81517b2f3bf2711ef22e42e3a56e38d9661c39f  tools/sec3.py
  20708fa7db7f3544642a1f03e85b684e34388cb832dda986acad08f96f249bee  equiv_fix/seq_equiv.py
  2048c6fbb91d34f819b4a142ef8e8a32f07cf948b96b922d4fee73ac6f4fbf66  run/mk_new_cases2.py
  c4d5e4c1a8b3a11143bdcfa86c3f57368c046f890a1a1f78df0541e6dd61e2be  run/samecase.py
  304a477d86fca3cb29c10dda58be893320361640ea957f67a76f83be7904d242  run/ic_one.py
  9cde76a3bdf516a58b7fa8faba8760cc62c8c69c0a8b296c023a723a61846194  run/cases2.json
  c20155d0c3568b63aab783b112ba2ec50ccf4a6ac541a626bb32d3464efb0cb1  run/cases_wm.json
  2bfd321ff57c95b387149c33e37848ad8337c12ffd0f621df9a35bb8990c5920  run/cases_lm.json
  e6547dbbcea2864a730225d3928afc622087efde287c4b634d0c347e608740a2  run/cases_rare.json
