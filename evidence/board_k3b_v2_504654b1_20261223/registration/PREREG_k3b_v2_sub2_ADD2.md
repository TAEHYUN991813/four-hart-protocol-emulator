<!-- PREREG_k3b_v2_sub2.md 의 추가 등록 2: r1 이 PA6 조건에서 멈춘 원인, 고친 조건과 근거, 모든 종료 경로의 G474 복원, 뒤 단계를 실제 장치 기준으로 다시 본 결과 (sub2, 2026-12-23, r2 실행 전) -->
# PREREG k3b_v2 ADD2

## r1 에서 멈춘 이유
- r1(40_BOARD_EVIDENCE_20261119/k3b_v2_504654b1_20261223_0739)은 4.4 절에서 "G474 PA6 is not the SPI1 MISO input" 으로 멈췄습니다. 백업(-u, 524,288 byte, sha256 f9c168c2), 쓰기, 검증은 성공했습니다. g474_regs.log: MODER ABFFA9AF(PA6 = AF), AFRL 5550CC00(PA6 = AF5), SPI1_CR1 00000000.
- 조건 "SPI1_CR1 MSTR = 1" 은 대기 중에는 참이 될 수 없었습니다. g474_spi_autooff2.bin 의 원본 main_autooff2.c 는 spi_master_init(111 행)에서 GPIO 만 설정하고, CR1 의 MSTR 와 SPE 는 명령을 받은 뒤 spi_on(123 행)에서 씁니다. 그래서 대기 중 CR1 은 0 이고 SPE 도 0 입니다(지휘가 40 초 뒤 다시 읽은 값도 00000000).
- 비트 적재 전에 멈췄으므로 칩의 결과는 없습니다. r1 은 G474 를 K3b 펌웨어로 둔 채 끝났고, 지휘가 07:47 에 f9c168c2 로 복원하고 HOLD 응답과 핀 관문 통과를 확인했습니다.

## 바뀐 줄 (run_k3b_v2_r1.sh -> run_k3b_v2_r2.sh, r1 은 고치지 않음)
1. 4.4 조건: PA6 이 AF5 이고 (SPE = 0 또는 MSTR = 1) 이면 통과입니다. 목적은 "G474 가 PA6(MISO)을 구동하지 않음" 입니다.
   - 근거(RM0440, 05_REFERENCE/datasheets_20261216/RM0440/rm0440.pdf, 그 텍스트 rm0440.txt 124885~124892 행, SPI 의 "Communication flow" 그림 618 의 설명): "The slave starts to control MISO line as NSS is active and SPI is enabled, and is disconnected from the line when one of them is released." 그리고 "If SPI is disabled the SPI peripheral is disconnected from GPIO logic, so the levels at these lines depends on GPIO setting exclusively." MSTR = 1 이면 MISO 는 master 의 입력입니다.
   - 11-23 증거: 같은 펌웨어의 원본 주석(main_autooff2.c 119~121 행): "SCK is driven (idle low) only while SPE is set; with SPE off the pin floats and the FPGA pad's pull-up takes it high (G6 run of 2026-11-23)". 이것은 같은 포트의 AF5 핀(PA5, SCK)에서 SPE = 0 일 때 구동되지 않음을 보드에서 본 기록입니다. PA6 에서 직접 잰 기록은 없습니다.
   - 남는 불확실성: RM0440 의 문장은 "GPIO setting" 에 따른다고만 하고, AF 모드에서 주변장치가 끊긴 출력 버퍼의 상태를 따로 적지 않습니다. 그래서 위 두 근거로 판단하고, 최악의 경우를 함께 적습니다: G474 가 3.3 V 로, FPGA 가 0 V 로(또는 반대로) 부딪쳐도 R33 220 Ω 이 전류를 3.3 / 220 = 15 mA 이하로 제한합니다(양쪽 출력 저항은 빼고 계산한 상한).
   - 핀 관문의 pu/pd 읽기는 이 보드에서 pd 도 High 로 읽혀 근거로 쓰지 않았습니다.
2. G474 복원: 보드 단계에 들어간 뒤의 모든 종료 경로(정상 종료, stop, 신호)에서 restore() 가 g474_restore 를 부릅니다. 원본은 이 실행의 백업이 sha256 f9c168c2 와 같으면 그것을, 아니면 k3b_v2_504654b1_20261223_0739/03_logs/g474_flash_before.bin(f9c168c2, 524,288 byte)을 씁니다. -w <원본> 0x08000000 -v -rst 의 "Download verified successfully" 와 REGRESS_b1pb_20261126/g474_state.sh hold(HOLD 와 PB5 z 응답)를 확인하고, RESULT_lines.txt 에 G474_RESTORE OK 또는 FAIL 을 한 줄 남깁니다.
3. 이 실행의 백업이 f9c168c2 와 다르면 G474 에 아무것도 쓰지 않고 멈춥니다(복원도 하지 않음: 알 수 없는 상태를 덮지 않음).
4. 해시 검사는 PREREG, ADD1, ADD2 를 함께 보고, 세 도장이 모두 있어야 본 실행을 합니다. 검사 대상 실행기는 run_k3b_v2_r2.sh 입니다.

## 뒤 단계를 실제 장치 기준으로 다시 본 결과 (11-23 증거와 줄마다 대조)
- 4.5 비트 적재: zcu_exec_y03.sh loadon 은 보드 쪽 md5 를 allow_md5.txt 와 대조합니다. 504654b1 은 allow_md5.txt 7 행에 있습니다. 적재 경로는 다른 y03 실행과 같습니다.
- **4.5 J87-8 idle 검사(실제 장치에서만 드러날 수 있음, 고치지 않음):** 비트의 xdc 42 행이 `set_property PULLTYPE NONE [get_ports j87_8]` 이고, G474 펌웨어는 PA6 에 pull 을 두지 않습니다(PUPDR 을 쓰지 않음). 대기 중(SPE = 0)이고 PADS bit 18 이 꺼져 있으면 J87-8 은 아무도 구동하지 않는 떠 있는 선입니다. 검사는 1000 표본 넘게 변화가 0 이어야 통과하므로, 떠 있는 선이 잡음으로 바뀌면 "J87-8 changes with PADS bit 18 off" 로 멈출 수 있습니다. 이 검사의 뜻을 바꾸는 일이라 이 ADD2 에서는 고치지 않았고, 지휘의 결정을 받습니다. 멈추면 판정은 칩 결과가 아닌 배선 기록입니다.
- 4.6 배선, 4.7 본 측정의 칩 쪽: k3b_board.py 가 쓰는 pe_demo.py(host_preset)의 route_can, usb_detach, spi_out, spi_slave(PADS_SPIS 만 바꿈), load, stop 이 모두 정의되어 있습니다. images_pel_sweep.json 의 pel_sweep_g474, images_pel_auto2.json 의 pel_auto2 키가 있습니다. 칩 쪽과의 동기화는 11-23 의 stdin 신호 대신 K3B_READY/K3B_END 파일이고, 이 방식은 실제 보드에서 아직 돌지 않았습니다(실패하면 "board not ready" 로 멈춤).
- 4.6, 4.7 의 VCP: 115200 raw 는 11-23 과 같습니다. 11-23 은 명령 6, 7 뒤 2 초 조용하면 넘어갔고 결과는 SEND 뒤 2.3 초 안에 왔습니다(run1/drive.log). r2 는 3 초(F, R 은 2 초)를 기다리므로 더 깁니다. 명령 순서 "6 7 F37 6 R 6 R 7" 은 11-23 run1 과 같습니다.
- 4.4 의 -r32 크기 4 는 r1 에서 실제로 세 값(ABFFA9AF, 5550CC00, 00000000)을 읽어 판정식이 읽었습니다.

## 해시
- `GATE/v2_20261220/k3b_v2/run_k3b_v2_r2.sh` 1296d2bd1ed8d98f15bb9e26747bdd3b7d33f00c594c6f16a122ccff1c544d55

## 그대로인 것
- 비트(504654b1), 판정기, 예측, 판정 기준, 순서(4.2 ~ 4.8), K3B 시작 조건은 본 등록과 ADD1 그대로입니다.
