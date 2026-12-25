<!-- ZCU104 PS 하드 CAN0(xilinx_can, SocketCAN)를 v4 칩의 상대로 써서 can_gen.pe 를 바꾸지 않고 양방향 프레임을 주고받는 보드 시험의 사전 등록(sub2 12-25) -->
# 사전 등록: PS CAN0 + xilinx_can 과 칩 can_gen.pe 의 두 노드 버스 (v4, src 8c316b21)

상태: 지휘 검토를 거친 최종본입니다(도장 전). 도장 전에는 보드 실행이 없습니다. 작성 2026-12-25 07:0x KST, 보드 실행 전입니다.
약칭: J = `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102`, P = 이 폴더(`J/GATE/v3v4_20261222/board_ps_hosts_sub2`), 비트·래퍼·등가 검사·안전 조건은 SPI 등록 `P/PREREG_ps_spi.md` 3, 4, 6, 6a 절과 같습니다(같은 비트 27f8cb46).

## 1. 무엇을 보이는가

제출 RTL(v4, src 8c316b21)의 ZCU104 FPGA 에뮬레이션이 바꾸지 않은 `firmware/can_gen.pe` 로, **같은 장치 안의 PS 하드 CAN 컨트롤러(CAN0)와 표준 리눅스 드라이버(xilinx_can, SocketCAN)** 와 250·500 kbit/s 에서 표준·확장 ID 프레임을 양방향으로 주고받고 오류 계수가 0 으로 남는지 봅니다. 버스는 PL 안의 두 노드 wired AND(칩 TXD 와 PS phy_tx)이고 트랜시버도 전파 지연도 없습니다. 외부 장치, 배선, 트랜시버는 시험되지 않습니다.

## 2. 칩 펌웨어와 이미지

- 펌웨어: 01_DESIGN_REPO `d5b7c23a`(src tree 8c316b21)의 `firmware/can_gen.pe`(sha256 앞 16 자 69646096aa6438d9, 520 word). W 의 판(93c42fe9)이 아닙니다.
- 비트 타이밍: 같은 트리 `test/test_can_gen.py` 의 `settings(bit, sp, sjw)`(sp = 0.75, SJW 표)로 125·250·500 kbit/s 의 데이터 메모리 설정을 만들어 이미지에 넣었습니다(`P/board/images_i2c_can.json`, `P/board/make_images_i2c_can.py`).
- 보드에는 cansend/candump 가 없으므로(지휘 확인) python3 의 AF_CAN raw socket 으로 보내고 받습니다(`P/board/ps_can_board.py`, 내려받기 없음). 링크 설정은 `ip link set can0 type can bitrate <r> sample-point 0.75 restart-ms 100`.

## 3. 순서 (`P/run_ps_can.sh`, 쓰기만 함, 실행 안 함)

1. SPI 실행기와 같은 안전 조건(파일 sha 대조, 소유 표시, 3.3 V 감시, boot_id 감시와 재부팅 시 손대지 않음, 핀 관문 앞뒤, zcu_exec 만; `P/ps_common.sh`).
2. 비트 `loadon`, 칩 가드. RST_LPD_IOU2 의 CAN0 비트(bit 7, 0x80)가 1 이면 `ps_regs_i2c_can.py release-can0`(SPI 의 `ps_regs.py` 를 바꾸지 않은 새 이름 사본), 정리 때 `restore V0`.
3. 칩 can_gen(250 설정) → preset 9 → overlay `ps_can0`(앞뒤 clk_summary, can0 밖의 클럭이 바뀌면 멈춤).
4. 250 kbit/s, 500 kbit/s 각각: 칩을 그 속도 설정으로 다시 올림 → can0 링크를 그 속도로 down/up 하고 **CAN 상태가 ERROR-ACTIVE 이고 드라이버가 정한 bitrate 가 요청 값의 ± 0.5 % 안**인지 확인(아니면 멈춤; 첫 줄의 인터페이스 `state UP` 이 아니라 `can state` 를 읽음, 실제 출력 견본으로 자체 시험: `ps_can_board.py selftest`) → 20 프레임씩 양방향(짝수 번째 표준 ID, 홀수 번째 확장 ID, 0 ~ 8 byte 무작위 데이터, seed 고정): 칩 → PS 는 호스트 FIFO 요청, socket 이 받은 ID·데이터와 칩 기록(상태 0x81, 비트열) 대조; PS → 칩 은 socket 송신, 칩 기록(상태 0x01, 비트열) 대조. 끝에 `ip -details -statistics link show can0` 의 상태와 berr-counter.
5. 대조군 C1: 칩 125 kbit/s 설정, PS 250 kbit/s, 4 프레임.
6. 대조군 C2: 칩을 올리되 hart 를 멈춘 채(ACK 할 노드 없음) 링크를 새로 올리고 PS 가 한 프레임, 1 s 뒤 계수.
7. 정리: `ip link set can0 down`, preset 0, 칩 정지, overlay 제거, 리셋 비트 복원, idle 비트, 소유 표시 제거, 핀 관문.

## 4. 예측 (연결 시뮬레이션에서 나온 것만)

- 연결 시뮬레이션: `P/sim/test_ps_can_gen.py`, tb_ps(preset 9 의 두 노드 버스), can_gen.pe(d5b7c23a). PS 쪽은 `test/test_can_gen.py` 의 규격 모형 노드를 EMIO 핀에 붙인 것이고 Xilinx CAN IP 의 모형이 아닙니다. 시험마다 Bench.start() 는 한 번입니다(클럭 생성기 하나).
  - 250 kbit/s: 칩 → PS 표준 0x0F0, 확장 0x1ABCDEF5(8 byte) 모두 모형이 CRC 맞게 받고 ACK, 칩 기록 0x81. PS → 칩 같은 두 프레임 모두 칩이 ACK, 기록 0x01(`P/sim/run_071825.log` 79-83 행).
  - 500 kbit/s: 같음(같은 로그 85-89 행).
- **예측:** 보드에서도 두 속도 모두 40 프레임이 맞고(칩 → PS 상태 0x81, PS → 칩 상태 0x01) 오류 계수 0, ERROR-ACTIVE 입니다. 시뮬레이션의 PS 쪽은 규격 모형이므로, Xilinx CAN IP 고유의 동작(예: KD240 에서 본 overload flag, passive 에서 멈추는 REC; `~/llm-wiki/wiki/concepts/kd240-ps-can-reference-receiver-behaviour.md`)은 이 예측에 들어 있지 않습니다. 대조군 C1·C2 는 시뮬레이션하지 않았고 5 절의 판정 문장만 있습니다.

## 5. 판정 (`P/judge_can.py`, 자체 시험 `CAN_SELFTEST PASS 5`)

- 250, 500 각각: 40 프레임(20 + 20) 모두 맞음(ID, IDE, 데이터, 칩 기록 상태와 비트열), 상태 ERROR-ACTIVE, berr-counter tx 0 rx 0.
- C1: 맞은 프레임이 전부가 아니거나 오류 계수가 0 이 아님(속도가 다르면 갈려야 함).
- C2: tx 오류 계수가 0 보다 큼(ACK 오류).
- 마지막 줄 `CAN_JUDGE PASS` 가 본 판정입니다. 리눅스의 상태 문자열은 인터럽트 순간의 값이라 계수보다 늦을 수 있어(`~/llm-wiki/wiki/concepts/kd240-ps-can-reference-receiver-behaviour.md` 25-29 행) 판정은 같은 줄의 berr-counter 로도 봅니다. FAIL 은 그대로 공개하고, 결과를 본 뒤 기준을 바꾸지 않습니다.

## 6. 말할 수 있는 것과 없는 것

- 말할 수 있음: "같은 장치 안의 PS 하드 CAN 컨트롤러와 표준 리눅스 드라이버(xilinx_can)가, 바꾸지 않은 can_gen.pe 와 250·500 kbit/s 에서 표준·확장 프레임을 양방향으로 주고받았고 오류 계수는 0 이었다(두 노드, PL 안 버스)."
- 말할 수 없음: 트랜시버, 버스 배선, 전파 지연·동기화 여유가 있는 실제 버스, 외부 장치, 실리콘.

## 7. 파일과 해시

(07:4x 계산)

```
b097dbc9a3c7c81825bb5e7986343d45a0815d263e479fbed92bf1396f2ca53f  run_ps_can.sh
c8c1b9fc2505bb77a0614d7d7d7d137035c4f98cd37aeb0eaf98953f847e55c0  ps_common.sh
77c5114c485ec839764f56041997be8242cccf2d884e14d36ac6654a8a696262  judge_can.py
bc8c9715441dfb8dd187be942be73bfa7628ab1f04fd6657e3f77ce1026dd375  board/ps_can_board.py
8846e415b3399c3bb0739da7ae69c5562b3a2b7c054be91f83ed04a66af6ec85  board/ps_regs_i2c_can.py
61c5aa8ac2380990b0599a38d0ad17b1f4b2ba16dd06fae3ad6a993cb14242dd  board/ps_overlay_i2c_can.sh
1fffa19d108dd0893e2fc3526dd1fb7310528804d0839e3fc4ed0593a12fc070  board/images_i2c_can.json
804f4ad199a8474fc6f4f3186849a30df1821dc36ed0cb78a533da254d22218c  board/make_images_i2c_can.py
d9a9a2f98b55526d445bf6192de8e8d0a7a9f1af1171a28f487119ecec9b7485  overlay/ps_can0.dts
e5ee6244449193272842c8ef72e74a20dccd3d2d0fcbe146276bbd74508de4fa  overlay/ps_can0.dtbo
0251483b2db32b4949e5896c758a4b305208264f5c1d4ec35f23efe77888742a  sim/test_ps_can_gen.py
62d5095421eda0c95ee7fd58cc64727f191869d4bbc23d45a0fcd7f81c31dda3  zcu104_demo_ps/rtl/zcu104_demo_top.v
4660d4716038c8ffc2dd11acc812671f2ac2cfdb64aa44bec0494a3c9bf0688e  zcu104_demo_ps/rtl/ps_emio_glue.v
8c8db62e4b7aa121b497b92955eff66e4d0beca2eb6063e6ad66aed1cba41c17  build/zcu104_demo_strip.bit
a741f031a008e73b8efaa3e04e7c30503bc203e4c84cc3afcd0e1db62f0a927c  build/zcu104_demo.ltx
```
