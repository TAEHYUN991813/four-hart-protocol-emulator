<!-- r3_full 등록의 덧붙임 ADD1: 시작을 앞당김, 자리, window-mini 범위 (sub2, 2026-12-23 21:21:58 KST 에 씀, 결과 전) -->
# ADD1: 지금 시작합니다

- 지휘의 지시로 12-24 저녁이 아니라 12-23 밤에 시작합니다. 대상, 기대값, 판정, 예측은 PREREG_r3_full.md 그대로입니다.
- 사본: 세 PC 모두 git archive 1eecfff2(evidence, gds 제외). src 8c316b21, test 07e5b930, firmware 50226472, tools 567e526f, spec 5848722f, macro 76c290df 가 커밋과 같음을 시작 전에 확인했습니다.
- 분배: r3_dispatch.sh(이 폴더)가 jobs.tsv(208 run, v4 회귀의 시간이 긴 차례)를 claim 폴더(q/claim)로 나눕니다. fpga-work 와 taehyun 은 긴 쪽부터, linux-mini 는 짧은 쪽부터 가져갑니다. 한 바퀴(30 s)에 PC 마다 한 run 씩 시작합니다.
- 처음 자리: fpga-work 6 줄(코어 0-9, nice 19, 그 PC 의 vvp 9 미만, 부하 평균 40 미만일 때만 시작), taehyun 3 줄(nice 19, Jane 의 vvp·증명 프로세스 합 8 미만), linux-mini 3 줄(코어 8-23, nice 19, 합 16 미만). SDF, newfw, claims A 가 끝나면 slots.conf 를 같은 상한까지 늘리고 바꾼 시각을 q/dispatch.log 와 이 폴더의 slots_changes.txt 에 적습니다. taehyun 은 ISPD 의 요청이 오면 PAUSE_taehyun 파일로 새 run 을 멈춥니다.
- 등록문의 "window-mini 는 쓰지 않습니다" 를 "12-24 09:00 전까지만, 블라인드 73 에만" 으로 바꿉니다. 블라인드는 지금의 blind4_on_v4 가 끝난 뒤, 코어 16-23, nice 19, 합 8 이하, 메모리 8 GB 아래에서 돌리고, 08:30 까지 끝나지 않을 시험은 시작하지 않습니다. 블라인드의 트리는 1eecfff2 의 자식 커밋(48 파일만 더함, blob 그대로, 새 브랜치)의 archive 이고, 그 커밋은 블라인드를 시작할 때 덧붙임으로 적습니다.
- 사망 처리: 프로세스도 끝 표지도 없는 run 은 세 바퀴 뒤 다시 줄에 넣고 q/died.txt 에 적습니다(등록문의 "결과 없이 끊긴 run 은 다시 돌림"). FAIL 은 다시 돌려 덮지 않습니다.
- 실행 폴더와 로그: fpga-work 는 이 폴더(/mnt/ext), 원격은 ~/jane_sim/runs/r3_sub2.
