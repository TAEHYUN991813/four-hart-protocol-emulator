<!-- PREREG_k3b_v2_sub2.md 의 추가 등록 1: G474 백업 명령이 CubeProgrammer 2.23 의 한도에 걸려 멈춘 첫 실행과 고친 실행기 run_k3b_v2_r1.sh (sub2, 2026-12-23, 다시 실행하기 전) -->
# PREREG k3b_v2 ADD1

## 멈춘 이유
- 첫 실행(40_BOARD_EVIDENCE_20261119/k3b_v2_504654b1_20261223_0703)은 4.2 절의 G474 백업에서 멈췄습니다. 03_logs/g474_backup.log 의 원문은 "Error: Read 8-bit max size is 32Kbytes." 입니다. `-r8 0x08000000 0x80000` 은 화면에 8-bit 값을 읽어 보이는 명령이고, STM32CubeProgrammer 2.23.0 에서는 32 KB 를 넘게 읽을 수 없습니다.
- 비트 적재와 G474 쓰기 전에 멈췄으므로 칩의 결과는 없습니다. 판정에 쓰지 않습니다.

## 바뀐 줄 (run_k3b_v2.sh -> run_k3b_v2_r1.sh, 원본은 고치지 않음)
1. 4.2 백업: `-r8 0x08000000 0x80000 <file>` 을 `-u 0x08000000 0x80000 <file>` 로 바꿨습니다(도움말: `-u, --upload <address> <size> <file_path>`, 장치 메모리를 .bin 파일로 올림). 바로 다음 줄에서 백업 파일이 524,288 byte 가 아니면 멈춥니다. 같은 G474 의 2026-11-23 실행(k3b_pel_auto2_20261123/logs/flash_backup.log)은 "UPLOADING ... Size : 524288 Bytes ... Data read successfully" 였고, 그 백업 파일도 524,288 byte 입니다.
2. 4.4 레지스터 읽기: `-r32 <주소> 1` 세 개의 크기를 4 로 바꿨습니다. 도움말의 `-r32 <address> <size>` 에서 size 는 byte 수이고, 위키(concepts/stlink-swd-access-mcu-reset.md)에 적힌, 이 PC 에서 쓴 형식은 `-r32 <주소> 4` 입니다. 판정 코드가 읽는 출력 줄(`0x4xxxxxxx : 값`)과 판정식은 그대로입니다.
3. 해시 검사: 실행기가 자기 자신과 입력 파일의 SHA-256 을 PREREG 와 이 ADD1 에서 찾습니다(원본은 PREREG 만 봄). 검사 대상 실행기 이름은 run_k3b_v2_r1.sh 이고, 이 ADD1 의 OTS 도장이 없으면 본 실행을 하지 않습니다.
- 4.3 쓰기 `-w <host.bin> 0x08000000 -v -rst` 는 그대로입니다. 2026-11-23 실행의 flash_k3b.log 가 같은 형식으로 "File download complete ... Download verified successfully" 였습니다.
- 이 고침은 G474 에 접속하지 않고 도움말과 과거 로그만으로 대조했습니다.

## 해시
- `GATE/v2_20261220/k3b_v2/run_k3b_v2_r1.sh` e554428d68df88a9f0b4bc57f11a36c9c6e3ae49624d8c6188aabe2a0c6de290

## 그대로인 것
- 비트(504654b1), 판정기, 예측, 판정 기준, 순서(4.2 ~ 4.8), 시작 조건(K3B_GO 와 allow 목록)은 본 등록 그대로입니다.
