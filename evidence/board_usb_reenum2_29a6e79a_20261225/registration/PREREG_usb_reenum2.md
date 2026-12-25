<!-- USB 재열거 보드 시험의 두 번째 등록: 첫 시험(18:59, NOT_PASS)의 원인으로 본 D- 배선을 고친 비트로, D- 를 먼저 확인한 뒤 같은 기준으로 한 번 더 봄 (지휘, 2026-12-25 19:29:24, 실행 전) -->
# PREREG usb_reenum2 (보드)

작성: 2026-12-25 19:29:24 KST. 도장을 찍은 뒤에는 이 문서와 8 절의 파일을 고치지 않습니다.
**실행 조건: 사용자가 "한 번 더" 를 허락한 뒤에만 한 번 실행합니다. 허락의 시각과 말은 실행 폴더의 기록에 적습니다. 이 문서를 쓰는 지금은 허락이 없습니다.**

약자: J = 대회 작업 폴더, W = 이 문서의 폴더, A = 첫 시험의 폴더(../board_usb_reenum_20261225).

## 1. 첫 시험의 결과 (A/RESULT_usb_reenum.md)

- NOT_PASS. PC 는 칩을 새 장치로 다시 보았으나 칩이 첫 요청에 답하지 않아, 등록한 조건대로 멈췄습니다. 이 결과는 그대로 남기고 저장소에도 적습니다.
- 원인으로 본 것: 비트 c16c4d8b 에서 USB D-(J55-6)의 입력과 출력 배선이 12-22 에 손상된 FPGA 행(INT Y288, Y286)을 지납니다. 보드에서 직접 확인한 것은 아닙니다. 이 시험의 M 항목이 그 확인입니다.

## 2. 바꾼 것

| 무엇 | 첫 시험 | 이번 |
|---|---|---|
| 비트 | c16c4d8b | 29a6e79a: 같은 배치, J55-6 의 배선 둘만 손상 행 밖으로 옮김(구성 프레임 51,906 개 중 47 개가 다름, 모두 열 190 ~ 215) |
| D- 확인(M) | 없음 | 맨 앞에 더함. USB 펌웨어를 올리기 전에 칩이 D- 만 0.34 us 동안 1 로 구동하고 그 핀이 1 로 읽히는지 봄. D+ 는 건드리지 않으므로 PC 에는 끊김이 보이지 않음. 통과하지 못하면 USB 펌웨어를 시작하지 않고 끝냄 |
| 칩 상태 기록 | 바뀔 때만 | 처음 5 초는 0.5 초마다 더 적음(판정에 쓰지 않음) |

칩 RTL(8c316b21), 두 USB 펌웨어의 이미지, 방법의 나머지, 판정 기준은 첫 시험과 같습니다. 첫 시험의 기준을 하나도 늦추지 않았고 M 을 더했습니다.

## 3. 방법 (`run_usbre2.sh`)

첫 등록(A/PREREG_usb_reenum.md) 3 절의 1, 2 다음에 M, 그다음 3 부터 6 까지입니다. 래퍼의 떼기는 시험 동안 쓰지 않고, sudo 로 포트를 다시 여는 일도 하지 않습니다.

## 4. 예측

- M: 칩이 D- 를 1 로 구동한 17 표본(340 ns, 시뮬레이션으로 잰 값) 가운데 넷째부터 끝까지 D- 가 1 로 읽히고, D+ 는 계속 1, PC 의 커널에 이 포트의 줄 0.
- 나머지는 첫 등록 4 절의 표와 같습니다: 대조군에서는 PC 가 보지 않음, 실행마다 한 번에 인식(12 Mb/s, usbhid), 16 초에 보고 약 2,000 개와 순번 건너뜀 0, 첫 응답 4.24 ~ 6.12 bit time, 다른 USB 장치 그대로.

## 5. 멈추는 조건

첫 등록 5 절과 같습니다. 더한 것: M 이 통과하지 못하면 거기서 끝냅니다. 이때 PC 는 아무것도 보지 못합니다.

## 6. 판정 (`judge_usbre2.py`)

첫 등록 6 절의 아홉 항목(C, R1 ~ R3, W, S, E, D, P)과 M. 열 항목이 모두 ok 이면 `USB_REENUM_JUDGE PASS`, 하나라도 아니면 `NOT_PASS` 입니다. 저장소에는 첫 시험의 NOT_PASS 와 이번 결과를 함께 적습니다.
- **M**: `dm_ila.py` 가 OK 이고 그동안 커널에 이 포트의 줄 0.

## 7. 보이는 것과 보이지 않는 것

첫 등록 7 절과 같습니다. M 은 FPGA 핀의 되읽기이고 USB 단자의 전압을 잰 것이 아닙니다.

## 8. 파일의 sha256

| 파일 | sha256 |
|---|---|
| `W/run_usbre2.sh` | `471869d2917d07bd6553950007056435fae014480c144826b8dec231bac4506d` |
| `W/usbre_board.py` | `0b2161e285baac68b6d0aedd85b825af2705286afa1836602236e190e6b4ad51` |
| `W/hid_seq.py` | `4df09afbfe5723155d425e37e9e435655e4e2916badedfb529ff15b960c2661b` |
| `W/se0_ila.py` | `ac65ca6947bd1a4a085ba5f6a38fc1fd9c8e89cde631e3c9fa88c87e4d5b0749` |
| `W/dm_ila.py` | `788cd86d8f7cfdc7c5da749aad8bac08aa05adae275d5628ad697b4455857b1d` |
| `W/judge_usbre2.py` | `d6b7d9e2ca06ce844edc5af94c1fddfb32ba33ee342b4ab07e971b11660aceeb` |
| `W/dm_loop.pe` | `41aee4a2e94fe866dbfb777ef741d4131ae2ec6b284f3e4193f8323f085ff732` |
| `W/make_images.py` | `e82e4219bf7bc16e11d986d663c4cc41addd0a19c6e66971a53638ee2db7320a` |
| `W/images_usbre.json` | `6a0460f8802083d8f916ee23df2e80ae66ec613f4f9bb2fe1acb901ef42f8a96` |
| `J/BOARD_STAGE_b8d62230/b4e/ila_usbfs.py` | `e0c96df479921249cee3d0c5da76ce1cd9b8091dcdc6847ba977285b47da6d46` |
| `J/MORNING_RETEST_20261126/ila_cap3.tcl` | `35584cbc3310ed2d0e541f3e13f83042e0457b0241da92056a2bc601fa58cfa1` |
| `J/MORNING_RETEST_20261126/ila_csv.py` | `12701ffb2a9bde39eb7d4a4e9be789db2489ca767972d5001323216cb601dac2` |
| `J/BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset/pe_demo.py` | `0f16590ad40bc2bdd51c8f9696d89e78059fb3145dfddb1f89014a94bc3bd0d0` |
| `J/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03_dm/zcu104_demo_dm_strip.bit` | `1ae77bf2935bec630f3cb519a52fec9fd4a991ee25f3568a2e6e89e844e32aea` |
| `J/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03_dm/zcu104_demo_dm.ltx` | `fe8a7f750d5adcd0cdb3445a27ab459b5a17962c9bc35700a2939d95348d8ce3` |
| `W/selftest/stubs.sh` | `4a88afa08593e4f7c70bb802ef6e8b8f89dd944a905033a7404e38bbc1fc7f71` |
| `J/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03_dm/port_rows_dm.txt` | `8de611c6fef6c15c8cf468434fc5cef4187798da2af70bf92695feacc332dc4f` |
| `J/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03_dm/oe_check_dm.txt` | `5c1341599a0e515290a1cfd7cd7a680af4dc181446a74be484e75985331608ce` |
| `J/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03_dm/strip_dm.out` | `21caee94cb20fe3859a6198b0c4c81cabf155548af399cd4b0d395c46a4ff754` |
| `J/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03_dm/frame_diff.txt` | `1e7f33e3423d30c69bc41027c785e626801e52ed9a429f8152a88f4a63bd06f6` |
| `J/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03_dm/eco_dm.tcl` | `8ea633f28ee1671d2842ace665cc753606696b605bc31f74bc577d1f5dc01176` |
| `J/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03_dm/eco_dm3.tcl` | `6c8fdb5c364e205475d0a69373ae4710b7e4445a23922fdabe4d2d45843ba99f` |
| `A/RESULT_usb_reenum.md` | `b588c114815a2acc4890431e65bff558a4b097cc85f3a2105dc8ab44d715ba7f` |
