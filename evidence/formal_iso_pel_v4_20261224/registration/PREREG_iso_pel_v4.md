<!-- hart 격리(pe_core)와 발사기(pe_pel)의 증명을 v4 RTL 에서 다시 돌리는 실행의 사전 등록 (지휘, 2026-12-24 03:01:37 KST, 실행 전) -->
# 등록: v4 RTL 의 hart 격리 증명과 발사기 증명

- 까닭: 저장소의 근거(formal/logs/iso_20261120_044547, pel_*)는 옛 src 의 것입니다. 그 뒤 pe_core.v 에 발사기가 hart 의 출력 허가 비트를 쓰는 경로(pel_fire_oe, 984~987 행)가 더해졌습니다.
- 대상: 커밋 88ddbe43 의 src(트리 8c316b21ae05f4262fd10074bb8f46d7e16cbb9e), formal, macro 를 git archive 로 푼 사본 tree/. 스크립트와 속성 파일은 고치지 않습니다.
- 명령: formal/run_formal_pel.sh 24 900, 이어서 formal/run_formal_iso.sh 12 7200. 도구는 YoWASP Yosys 0.55(04_LOCAL_FLOW/venv), Z3 5.3.3(06_SKEW_WORK/fvenv), /usr/bin/yosys-abc. fpga-work 1 코어, nice 10.
- 판정: 스크립트마다 종료 0 이고 출력에 FAIL, SURVIVED, NOT_APPLIED, SED_ERROR, YOSYS_ERR, ERROR 가 없으면 PASS. 심은 버그는 격리 13, 발사기 8 이 모두 caught 여야 합니다. 하나라도 어기면 그대로 FAIL 로 적고, 다시 돌려 덮지 않습니다.
- 더하는 대조 C1(스크립트 밖): tree_c1/ 의 pe_core.v 두 줄에서, 발사가 쓰는 허가 비트에 다른 hart 의 허가 비트 0 번을 XOR 합니다. 같은 속성과 같은 k-induction(깊이 4)이 FAIL 이어야 합니다. PASS 가 나오면 새 경로는 이 증명이 보지 않는 것이므로, 격리 PASS 를 새 경로까지의 근거로 쓰지 않습니다.
- 범위의 한계(실행 전에 적음): 발사기, 기준 핀(pelsel 의 핀, 극성, oe), 지연 레지스터는 hart 들이 함께 쓰는 자원입니다(docs/architecture.md:285, 335). 속성은 두 사본의 발사기 입력을 같게 두므로, hart 1 이 공유 발사기를 통해 hart 0 에 주는 영향은 이 증명의 밖입니다. pel_ref_oe 는 pel_ref_pin, pel_ref_pol 과 같이 비교하지 않습니다.
- 예측: 둘 다 PASS, C1 은 FAIL(잡힘). 격리 30~60 분, 발사기 2 분 안.
