<!-- 도장된 CAN v2(PREREG_ps_can_v2.md)의 대조군 C1·C2 만 다시 하는 추가 등록 ADD1: 첫 실행 결과 그대로, C1 이 멈춘 원인(코드 줄), C1 을 프레임 하나와 시간 제한으로 바꾼 새 순서, 보드 쪽 시간 제한, 같은 모양의 시뮬레이션(sub2 12-25) -->
# 추가 등록 ADD1: CAN v2 의 대조군 C1·C2 다시 하기

상태: 최종본입니다(도장 전). 작성 시각 2026-12-25 08:51:34 KST(`date`). 도장 전에는 보드 실행이 없습니다.
약칭: J = `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102`, P = `J/GATE/v3v4_20261222/board_ps_hosts_sub2`, 본 등록 = `P/PREREG_ps_can_v2.md`(도장됨, sha256 395e8b54e7013ac387cde7e3c7a24a1c44ed566f3da0e8fe3954d74d2e50c432, `.ots` 있음). 첫 실행 = `J/40_BOARD_EVIDENCE_20261119/ps_can_v2_20261225_0822/`(아래 F).

**본 측정(125·250 kbit/s 양방향)은 다시 하지 않습니다.** 본 등록의 판정 기준, 비트, 래퍼, 칩 펌웨어, PS 쪽 프로그램(`ps_can_bm`), 안전 조건은 그대로입니다. 이 추가 등록이 바꾸는 것은 대조군 C1 의 순서와 시간 제한, 보드 쪽 시간 제한, C1·C2 뒤의 칩 정지뿐입니다. 도장된 파일은 고치지 않았고 새 이름 사본을 썼습니다.

## 1. 첫 실행 결과 (그대로)

F = `J/40_BOARD_EVIDENCE_20261119/ps_can_v2_20261225_0822/`, 실행기 출력 `P/runs/can_v2_stdout.txt`. 08:22 에 시작해 08:54:59 에 끝났습니다.

- 시작 조건: can0_ref 46,875,000 Hz, CAN0_REF_CTRL 0x01012000 clkact 1, CAN0 리셋 해제 0x00010280 → 0x00010200, 3.3 V 750 mA(F/RESULT_lines.txt 1-5 행).
- **본 측정, 125 kbit/s: 40/40 프레임 맞음, ERROR-ACTIVE, TEC 0 REC 0**(같은 파일 6-7 행; BRP 25, 15 tq, 오차 0, 샘플점 0.733).
- **본 측정, 250 kbit/s: 40/40 프레임 맞음, ERROR-ACTIVE, TEC 0 REC 0**(8-9 행; BRP 11, 17 tq, +0.267 %, 0.765).
- **C1(칩 125, PS 250, 프레임 4 개): 시간 제한.** 보드 쪽 기록 F/03_logs/c1_bm.txt 는 `BM_INIT OK … 250000`, `BM_STATUS sr=0x00000098 estat=active … tec=0 rec=0`, `> recv 500`, `BM_RECV none` 네 줄에서 끝납니다(첫 프레임만). F/03_logs/board_c1.txt 에는 `BS_MMIO_OK` 한 줄뿐이고 c1.txt(CAN_SUMMARY)는 없습니다. PC 쪽 ssh 는 900 s 에 끊겼고(c1_bm.txt 를 가져온 시각 08:39:26), 지휘에 따르면 보드 쪽 python 은 1,800 s 제한(08:54:27)까지 돌았습니다.
- **C2: 실행되지 않음.** 칩 올리기가 보드 잠금을 기다리다 `BS_LOCK_TIMEOUT` 으로 끝났고(F/03_logs/up_c2.txt, 08:49:28), 실행기가 `PS_STOP chip up (C2)` 로 멈췄습니다(RESULT_lines.txt 10 행).
- 정리: 잠금이 풀린 뒤 `PS_CAN_V2_DOWN`(F/03_logs/cleanup.txt 2 행), 리셋 비트 0x00010280 으로 복원하고 다시 읽어 같음(RESULT_lines.txt 11 행), idle 비트(F/03_logs/restore.txt), 핀 관문 GATE_OK(08:54:59, 실행기 출력 끝 줄). 판정기는 돌지 않았습니다(judge.txt 없음).
- 첫 실행의 판정: 본 측정 기준(두 속도 모두 40/40, ERROR-ACTIVE, TEC 0 REC 0)은 충족했고, 대조군 C1·C2 는 결과가 없습니다. 그래서 본 등록의 `CAN_JUDGE` 는 나오지 않았고, 이 추가 등록은 대조군 둘만 채웁니다.

## 2. C1 이 멈춘 원인 (코드 줄로 확인)

C1 의 보드 순서는 본 등록의 `test` 를 프레임 4 개로 부른 것입니다(`P/run_ps_can_v2.sh` 41-42 행). 프레임마다 `c.fifo_write(request)` → `ps_can_bm recv 500` → `c.fifo_read(18, polls=500)` 입니다(`P/board/ps_can_board_v2.py` 71-83 행). F/03_logs/c1_bm.txt 는 첫 프레임의 `> recv 500` / `BM_RECV none` 에서 끝나므로, 멈춘 곳은 첫 프레임의 `fifo_read` 이거나 둘째 프레임의 `fifo_write` 입니다. 코드로 보면 둘째 `fifo_write` 입니다.

- 칩은 ACK 를 받지 못한 자기 프레임을 ACK 될 때까지 다시 보냅니다: "sends an error flag on an error and retransmits until the frame is acknowledged"(`git show d5b7c23a:firmware/can_gen.pe` 12-13 행), "A frame that never gets an ACK is repeated forever; the host stops it with a soft reset"(`git show d5b7c23a:docs/can.md` 138-139 행). 요청 표시 TXREQ 는 상태 0x81(ACK 받음)의 기록에서만 지워집니다(`can_gen.pe` 626-628 행 `cmpi r7, 0x81` … `st r4, TXREQ`).
- 시도마다 기록(오류 또는 중재 패배)이 하나씩 닫히고(`can_gen.pe` 431 행 `eff: call fin`, 623-636 행 `fin`) 호스트로 갑니다: 상태가 1 이 아니면 필터 없이 18 byte 를 보냅니다(`can_gen.pe` 71-72 행 `cmpi r1, 1` / `jnz fsd`, 86-91 행 `txb`). "own frames, lost-arbitration records and error records always reach the host"(`docs/can.md` 175-176 행).
- hart 0 은 TXREQ 가 0 일 때만 호스트 입력을 읽습니다(`can_gen.pe` 93-96 행 `ld r1, TXREQ` / `jnz fwd` / `rxb.nb`). 그래서 첫 프레임이 ACK 를 못 받는 동안 둘째 요청의 byte 는 입력 FIFO(깊이 4, `J/07_WT/v4_pelper_20261222/host/pehost/chip.py` 23 행)에 쌓여 FIFO 가 가득 찹니다.
- `fifo_write` 는 입력 FIFO 에 빈자리가 없고 출력 FIFO 에 byte 가 있으면 그것을 읽어 보관하고 **polls 를 줄이지 않고** 다시 돕니다(`chip.py` 316-325 행; polls 는 출력 FIFO 도 비었을 때만 줄어듦, 326-329 행). 칩이 시도마다 오류 기록을 보내므로 출력 FIFO 는 계속 다시 차고, 입력 FIFO 는 비지 않아 이 고리가 끝나지 않습니다. 첫 프레임의 `fifo_read` 는 18 byte 가 오면 끝나므로(`chip.py` 336-347 행) 오류 기록이 계속 오는 한 멈추지 않습니다.
- 시간: PC 쪽 `zcu_exec.sh` 는 ssh 를 `timeout ${ZE_TIMEOUT:-900}` 으로 끊지만(`J/BOARD_STAGE_PIPELINE/zcu_exec/zcu_exec.sh` 18 행), 보드 쪽 명령은 `timeout ${BS_MMIO_TIMEOUT:-1800}` 아래에서 보드 잠금(fd 9)을 쥔 채 계속 돕니다(`J/BOARD_STAGE_PIPELINE/zcu_exec/board_side.sh` 62 행). 그래서 C2 의 `up` 은 잠금을 600 s 기다리다 `BS_LOCK_TIMEOUT` 으로 끝났습니다(`board_side.sh` 39 행 `flock -w 600`, F/03_logs/up_c2.txt).
- 시뮬레이션(5 절)이 같은 모양에서 0x81 이 아닌 기록이 시도마다 계속 오고 TXREQ 가 남는 것을 보입니다. 모형에서는 기록 상태가 0x86(ACK 오류)이 아니라 0x22(중재에서 진 뒤 이긴 프레임의 stuff 오류)였습니다. 이 기록도 늘 호스트로 가고(`docs/can.md` 175-176 행) 요청은 다시 보내지므로 고리는 같습니다.

## 3. 새 C1 과 C2 (`P/run_ps_can_v2_add1.sh`, 보드 쪽 `P/board/ps_can_board_v2_add1.py`)

- **C1 = 프레임 하나.** 칩을 125 kbit/s 설정으로 올림(본 등록과 같은 `ps_can_board.py up images_i2c_can.json 125`), PS 는 `ps_can_bm` 250 kbit/s. 순서: `fifo_write(request)` **(시간 제한 5 s)** → `recv 500` → `fifo_read(18, polls=500)` **(시간 제한 5 s)** → 칩 DATA_R 18 ~ 23(TXREQ, TEC, REC, STATE, OVR, `can_gen.pe` 36-43 행) → **두 hart 정지(CTRL 0)와 preset 0** → PS 상태(SR, ECR) → `ps_can_bm quit`.
- **판정 규칙:** 시간 제한에 걸리면 "DIFFERS: the chip got no ACK" 로 셉니다. 제한에 걸리지 않으면 PS 가 같은 프레임을 받고 칩 기록이 0x81 이며 비트가 맞을 때만 SAME, 아니면 DIFFERS. C1 통과 = DIFFERS.
- **C2:** 본 등록과 같습니다(칩을 올리되 멈춘 채, PS 가 프레임 하나를 보내고 1 s 뒤 TEC 가 0 보다 큼). 끝나면 preset 0 과 칩 정지를 다시 합니다.
- **C1 뒤와 C2 뒤에 칩 정지:** 스크립트 안의 정리(시간 제한 5 s)에 더해 실행기가 `ps_can_board_v2.py down`(preset 0, 칩 정지)을 따로 부르고 마지막 줄을 RESULT 에 남깁니다.
- **보드 쪽 시간 제한이 PC 쪽보다 짧음:** 보드 명령은 모두 `timeout -k 10 120` 으로 감쌉니다(120 s 에 TERM, 10 s 뒤 KILL). C1·C2 스크립트는 따로 전체 60 s 제한(watchdog thread → 정리 실행)을 둡니다. 실행기는 `ZT=300`(PC 쪽 ZE_TIMEOUT 300 s)으로 둡니다. 그래서 PC 쪽 ssh 가 끊기기 전에 보드 명령이 끝나 잠금이 남지 않습니다. 정리 때의 `down` 도 `timeout -k 10 120` 아래에서 돕니다.
- 판정기: `P/judge_can_v2_add1.py`(자체 시험 `CAN_ADD1_SELFTEST PASS 6`: 정상, 시간 제한 = DIFFERS 는 PASS; SAME, 칩 정지 실패, C2 계수 0, 줄 없음은 FAIL). 마지막 줄 `CAN_ADD1_JUDGE PASS` 가 대조군 판정이고, 본 측정 판정은 첫 실행의 결과(1 절)입니다. FAIL 은 그대로 공개하며 결과를 본 뒤 기준을 바꾸지 않습니다.
- 보드 없이 한 시험: 멈추는 `fifo_write` 를 흉내 낸 가짜 칩과 x86 모형판 `ps_can_bm` 으로 C1 이 5 s 에 "DIFFERS: the chip got no ACK (TIME LIMIT 5 s)" 를 내고 칩 정지와 preset 0 을 부른 뒤 끝났습니다(전체 약 10 s).

## 4. 안전 조건

본 등록과 같습니다(`P/ps_common.sh`: 파일 sha 대조, 소유 표시, 3.3 V 감시, boot_id 감시와 재부팅 때 손대지 않음, 핀 관문 앞뒤, zcu_exec 만, 비트 27f8cb46 loadon, device tree 의 can@ff060000 disabled 확인, CAN0 리셋 bit 7 만 해제·복원, 클럭 쓰기 없음과 clk_summary 앞뒤 대조).

## 5. 같은 모양의 시뮬레이션

`P/sim/test_ps_can_add1.py`, linux-mini 코어 19, 제출 커밋 트리(d5b7c23a, src 8c316b21)의 git archive 와 `tb_ps.v`(preset 9), 로그 `P/sim/run_084851c19_add1.log`.

- 칩: can_gen.pe, 125 kbit/s 설정. PS 쪽: Bosch CAN 2.0 에서 쓴 모형 노드(Xilinx CAN IP 모형 아님), 250 kbit/s 로 받음(SOF 에 hard sync, 비트의 75 % 에서 표본, destuff). stuff 오류에서 자기 비트 시간으로 active error flag(dominant 6 비트)를 보내고 recessive 11 비트 뒤 다시 기다림.
- 호스트: 요청 하나 → 첫 기록을 제한 안에서 기다림 → 2 ms 더 → DATA_R 18 ~ 23 → CTRL 0(두 hart 정지) → 칩 40 비트 동안 버스 관찰.
- 결과(로그 20-23 행: `ADD1 C1 shape` 세 줄과 `passed`): **첫 기록이 요청 300 us 뒤에 옴(시뮬레이션 제한 20,000 us), 상태 0x22**; 그 뒤 2 ms 동안 기록 10 개 더, 상태는 모두 0x22; 모형의 error flag 12 번, 모형이 온전히 읽은 프레임 0. 정지 전 DATA_R: **TXREQ 59(0 아님: 요청이 남아 다시 보냄)**, TEC 0, REC 12, STATE 0, OVR 0. CTRL 0 뒤 칩 TXD 변화 0, 버스 dominant 표본 40 중 0. `TESTS=1 PASS=1`.
- 읽기: 상태 0x22 는 "자기 프레임이 중재에서 졌고, 이긴 프레임에 stuff 오류"입니다(`docs/can.md` 154, 162-166 행). 모형의 error flag(dominant)가 칩이 recessive 를 보낸 비트에 겹쳐 칩은 중재에서 진 것으로 읽고, 요청을 다시 보냅니다(`docs/can.md` 124-126 행 "repeats it after a lost arbitration or any error"). 어느 쪽이든 **칩은 ACK(0x81)를 받지 못하고, 기록이 시도마다 계속 호스트로 오며, TXREQ 가 남아 hart 0 이 다음 요청을 받지 않습니다.** 이것이 2 절의 `fifo_write` 가 끝나지 않는 조건입니다. 실제 PS 컨트롤러의 오류 처리(error flag 시점, 오류 계수)는 이 모형과 다를 수 있어, 보드에서의 기록 상태가 0x22 라고 예측하지는 않습니다.
- **예측(보드 C1):** 첫 `fifo_write` 는 제한 안에 끝나고(TXREQ 가 처음에는 0), `fifo_read` 는 0x81 이 아닌 기록을 제한 안에 받으며, DATA_R 의 TXREQ 는 0 이 아니고, 판정은 DIFFERS 입니다. 칩 정지 뒤에는 기록이 더 오지 않습니다.

## 6. 파일과 해시

```
6878278680456dd60dee6dd8e45531af987731bd5ae91add37f06e02323b521a  run_ps_can_v2_add1.sh
c8c1b9fc2505bb77a0614d7d7d7d137035c4f98cd37aeb0eaf98953f847e55c0  ps_common.sh
413b557569f67aeede06afd0570aab3c97186436ba1ec0044eed09bd53349433  judge_can_v2_add1.py
f5936cb929c4a4414e93faca1364cef0c8d84b9de305e29f6ad4e1b1f35b3868  board/ps_can_board_v2_add1.py
3f2d98c130dcb25a9efb2c67090a49cd77e3cfaea79aecb049130391f73a8d7b  board/ps_can_board_v2.py
bc8c9715441dfb8dd187be942be73bfa7628ab1f04fd6657e3f77ce1026dd375  board/ps_can_board.py
8846e415b3399c3bb0739da7ae69c5562b3a2b7c054be91f83ed04a66af6ec85  board/ps_regs_i2c_can.py
1fffa19d108dd0893e2fc3526dd1fb7310528804d0839e3fc4ed0593a12fc070  board/images_i2c_can.json
213d09d814cfead431865cc7dc24ca1fc43d6ccc9237286ad6eae79487c72a57  bm/build/ps_can_bm
b80ec131142229c8c93a34cf80696258ca2e31511e334023f32376a7b6b4c8d0  bm/ps_can_bm.c
1f109986a8d498d64177342a0393ad51707715e9a3e981e20266d04062555f5e  bm/ps_bm_io.c
8530d4790cb6a5625787d0d7bd263d68b7b338eedfac903db5414a0b5c4c725f  bm/ps_bm_io.h
e7fad285b5bddcfcca1ebe0aeb52ac4d5aae3e39adbbeafcc714faca2de6ea4e  bm/shim/xil_io.h
e26875a089292d34e7fc5a4265e6f800227744e7f120140d34ce4e6b336f8e42  bm/shim/xil_types.h
d4a9c71c2c4b3d5a5d376f5bc8096da93b0da9b6549abba378f677d082cf7238  bm/shim/xil_assert.h
43d50d11bd36ae58e62bc9e56701d9f1f5ae29297a6256d28fd3e35b5b167429  bm/shim/xstatus.h
936ee36ae77131a1ff1bbac9ed9e5a239d0163d6f3fc5bec69dd411a21f6fa99  sim/test_ps_can_add1.py
10bca39ba75d005dbe6a2aa361b410727b5fa463a53ea18333fe89751f6579c7  sim/test_ps_can_gen.py
d3c029cab39e51516eb2c2af836ca61bdb4b25c1ad351bfb6b5ebf65262a1351  sim/run_sim_tip_core.sh
34ec00e46a85da6afbcb4a085caaef86cb73457c016f3116e78af2baf2fa8c04  sim/run_084851c19_add1.log
62d5095421eda0c95ee7fd58cc64727f191869d4bbc23d45a0fcd7f81c31dda3  zcu104_demo_ps/rtl/zcu104_demo_top.v
4660d4716038c8ffc2dd11acc812671f2ac2cfdb64aa44bec0494a3c9bf0688e  zcu104_demo_ps/rtl/ps_emio_glue.v
8c8db62e4b7aa121b497b92955eff66e4d0beca2eb6063e6ad66aed1cba41c17  build/zcu104_demo_strip.bit
a741f031a008e73b8efaa3e04e7c30503bc203e4c84cc3afcd0e1db62f0a927c  build/zcu104_demo.ltx
395e8b54e7013ac387cde7e3c7a24a1c44ed566f3da0e8fe3954d74d2e50c432  PREREG_ps_can_v2.md
```

