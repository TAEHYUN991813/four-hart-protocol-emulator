# RULES.md 덧붙임 6: 대조군 하나가 EQUAL 로 나온 까닭, 대조군을 다시 채운 규칙, assertion 이 아니었던 실패 여덟

글을 마친 시각(date 출력): 2026-12-27 08:42:32

1. **일어난 일.** 08:22:43 에 대조군 project_000 이 step_equiv.py 에서 EQUAL 로 나왔습니다. RULES_ADD4.md 4절의 규칙대로 **35개의 첫 결과를 세지 않습니다.** 증명 실행은 08:23:37 에 멈췄습니다. 그때까지의 결과는 specs/first_run.tsv 에 그대로 두고 "세지 않음"이라고 적었습니다: 35개는 모두 EQUAL 로 끝나 있었고, 대조군 56개 가운데 47개가 끝나 NOT PROVED 42, ERROR 4, EQUAL 1 이었습니다.
2. **까닭.** 증명 도구가 아니라 대조군을 고른 규칙이 틀렸습니다. "시험이 잡았다"를 "핀에서 다르다"로 읽었습니다.
   - project_000 은 코어 1 의 입력 peer_oe 를 바꿉니다. 이 입력은 코어 1 의 패드 레지스터로만 가고, 그 출력은 project.v:1320 의 `_unused` 말고는 아무 데도 이어지지 않습니다.
   - 확인은 step_equiv.py 가 아닌 방법으로 했습니다(08:24). 쓰이지 않는 것을 지운 칩의 넷리스트가 원본과 글자까지 같습니다(proofs/chip_netlist.sh). 함께 돌린 대조 pe_sym_002 는 다릅니다.
   - 캠페인에서 이것을 잡은 시험(test_reset_release.test_first_clock_exposure)은 칩 안의 레지스터를 이름으로 읽어 문서의 목록과 견줍니다. 다시 돌려 보니 목록에 더 나온 이름은 u_core1.u_pad.pin_oe 하나입니다. **project_000 은 시험은 잡았지만 핀에서는 차이가 없는 변이의 예입니다.**
3. **대조군의 새 조건.** 셋을 모두 지키는 변이만 대조군으로 씁니다(run/pin_diff.py, specs/pick_controls3.py).
   - ㉮ 잡은 시험이 칩 전체의 벤치에서 돌고, 칩 안의 이름을 하나도 쓰지 않습니다. cocotb 가 만드는 신호 객체를 모두 적어서 봅니다(run/inner_log.py).
   - ㉯ 그 시험이 원본에서 통과하고 변이에서 실패합니다.
   - ㉰ 그 두 실행에서, 리셋이 걸린 채 첫 오름 edge 를 받은 뒤 어느 출력 핀이 한쪽은 0, 다른 쪽은 1 이 되는 때가 있고, 그때까지 시험이 준 입력이 모두 같습니다.
4. **채우는 차례.** 처음 56개 가운데 조건에 맞는 것은 그대로 남깁니다. 빠진 자리는 캠페인 전에 등록된 변이 목록(evidence/mutation_v4_042dc351_20261227/data/mutants.json, 씨앗 7 로 뽑은 차례)을 앞에서부터 훑어, 조건에 맞고 아직 쓰지 않은 첫 변이로 채웁니다. 첫 묶음(35개)의 마스크는 모듈 안의 이름을 쓰므로 같은 파일의 같은 모듈에서 찾고, 그 모듈에 하나도 없으면(pe_mbist_col 의 둘) 목록 전체에서 찾습니다. 둘째 묶음은 목록 전체에서 찾습니다. step_equiv.py 의 결과는 고르는 데 쓰지 않았습니다.
   - 결과: 26자리가 남고 26자리가 바뀌었습니다. 빠진 것마다 잡은 시험과 까닭을 specs/dropped.tsv 에 한 줄씩 적었습니다: 시험이 칩 안의 이름을 씀 15, 모듈만 떼어 낸 시험이 잡음 8, 핀의 차이가 0 대 1 이 아니라 x 뿐임 3.
   - 둘째 묶음의 넷(35개 가운데 넷에서 필요한 마스크를 뺀 것)은 잡힌 변이가 아니라 이 조건과 관계가 없어 그대로 둡니다.
   - 새 목록: specs/controls3.json(35개), specs/controls4.json(21개), 핀이 처음 달라지는 때는 specs/controls34.tsv. project_075 와 project_076 은 전처럼 두 묶음에 다 있어 서로 다른 변이는 54개입니다.
   - 이미 본 것: 남은 26자리 가운데 23자리는 첫 실행에서 끝나 있었고 NOT PROVED 21, ERROR 2 였습니다. 새로 들어온 26개는 pe_frule_001 하나만 도장 전의 시험 실행에서 NOT PROVED 를 보았고, 나머지는 돌려 본 적이 없습니다.
5. **다시 돌리는 것과 멈춤.** 도장 뒤에 35개와 새 대조군 56개를 빈 폴더에서 처음부터 다시 돌립니다. 도구(tools/step_equiv.py)와 마스크(specs/spec.json)는 도장이 찍힌 그대로입니다. 두 회로를 다른 풀이로 다시 푸는 run/again.sh 도 새 파일로 다시 합니다.
   - **새 대조군이 하나라도 EQUAL 이면 다시 멈추고, 35개를 "아직 모름"으로 냅니다. 대조군을 세 번째로 고르지 않습니다.**
   - open_values.py 의 증명(RULES_ADD5.md)은 자기 대조군 셋이 기대대로 나왔고 이 잘못과 관계가 없어, 결과를 두고 이어서 돌립니다.
6. **assertion 이 아니었던 실패 여덟.** 마지막 Icarus 실행(306개, 08:27:19 에 끝남)에서 원본은 110개 모두 통과했습니다. 변이 196개는 모두 실패했으나, 여덟은 시험 자신의 assertion 이 아니었습니다. 일곱(pe_hostif_071, pe_hostif_115, pe_pblock_111, pe_pblock_584, pe_shm_077, project_035, project_049)은 핀에 x 가 나와 ValueError, 하나(pe_pblock_591)는 시험의 시간 제한입니다. **RULES_ADD5.md 5절대로 이 여덟을 잡힌 것으로 세지 않습니다.**
   - 대신 시험 여섯을 새 파일 셋에 썼습니다. 처음 값이 없는 레지스터와 메모리를 먼저 아는 값으로 채우거나, 프레임 수를 셉니다. 있던 시험 파일은 고치지 않았습니다.
   - 도장 전에 linux-mini 에서 본 것: 여섯 모두 원본에서 통과하고, 여덟 변이는 모두 assertion 으로 실패합니다. 도장 뒤에 window-mini 에서 원본과 변이를 다시 돌린 것을 기록으로 씁니다. 하나라도 어긋나면 그 변이는 "아직 모름"입니다.
   - pe_pblock_591 을 있던 시험이 아니라 새 시험이 잡게 되어, 있던 시험 26, 새 시험 170 이 됩니다.
7. **"잡았다"의 뜻.** 시험 하나가 실패했다는 뜻입니다. 캠페인의 1,363개는 처음 잡은 시험의 이름으로 나누면 모듈만 떼어 낸 시험 841, 핀만 보는 칩 시험 359, 칩 안의 이름도 읽는 칩 시험 163(그 가운데 64는 레지스터만 견주는 test_first_clock_exposure)입니다. 마지막 묶음의 변이가 핀에서도 보이는지는 보지 않았습니다. 252개에서 시험이 잡은 196개는 모두 3절의 핀 견줌을 돌려(08:41 에 시작) 개수를 적습니다. 핀에서 0 대 1 로 갈리지 않는 것이 있으면 그렇게 적습니다.

새 파일의 sha256:
  912a6b84b6d117c689c82d6d4d8e19bd33b0cad3dc02a6ecad388b8e9c8f44b9  run/pin_diff.py
  ab5aa52b4d8c6cf64b820419b83d71a0856d5150eb31bd04919a9a051375f5a4  run/inner_log.py
  490f7e27681d7bbf1577f8142fa82645f2c69f38146916302f10ac77c744e909  specs/pick_controls3.py
  50fcb6a271983e7da0283b370400cd7c410db06c774f2fa4f5a1c7e6eb460086  specs/killers.tsv
  56c90bddd1cc3bf364f59ed6d9a05babe85b7cd8a0d8bd66062d3eb913f0f5fa  specs/controls3.json
  2d8efa3423a67310ebfe55978ed1bb4eef661807cbf49d9e59e3db3c5f9acbe7  specs/controls3.ids
  a844f97752cb5c324a683920648bc4b10b4b434eac4a56088f09100ada9601ee  specs/controls4.json
  19d4a9b2defbe24b3a5afe3a1cb39918e8ccc60abc4a6b48c8f4b098498d5056  specs/controls4.ids
  7183ae71c16ea26b56622036ff71082ff0b9f248a724787f8d41967acb4b0b92  specs/controls34.tsv
  47908329f7b8af242cc7260b9b1f10a835de3bcd59008d743763dfc127e1fff7  specs/dropped.tsv
  92832d4653509a845f7d9124276b2f6dfc738b2d5a786edfbec3cea7dccfd52a  specs/first_run.tsv
  d41411690421a1ad2ddc92c70646efb6a1e4e6c14f0a7d478da7c922892d7d36  tests/test_open_second_reset.py
  a558e9253425b8c270840c84e3e7c1eb26b7f94fcf06c3fd94789cfd1fce6f85  tests/test_open_tail.py
  0bd872f5932474a8388fe307673ac356e2546d80a3d57f0d50a683a08bed2382  tests/test_open_known_state.py
