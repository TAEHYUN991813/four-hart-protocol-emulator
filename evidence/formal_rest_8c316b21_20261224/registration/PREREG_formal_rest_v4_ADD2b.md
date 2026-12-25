<!-- ADD2 의 capture 재실행을 Yosys 0.55 로 바꾸는 덧붙임 (지휘, 2026-12-24 06:17:58 KST, 재실행 전) -->
# ADD2b

- ADD2 의 capture 재실행은 06:16:59 에 rc 2 로 끝남. "CAPTURE yosys ERROR". 증명은 시작되지 않음. 출력은 add2/out/capture.yosys09_rc2.out 에 남김.
- 원인: 스크립트가 쓰는 dffunmap 이 /usr/bin/yosys 0.9 에 없음(help dffunmap 으로 확인). formal/README 의 "system Yosys 0.9 is enough" 는 지금 스크립트에는 맞지 않음.
- 재실행: Yosys 0.55(첫 결과를 낸 linux-mini 와 같은 판), 나머지는 ADD2 의 capture 와 같음(/usr/bin/yosys-abc, 심은 결함의 dprove 제한 7200 7000).
- 판정은 ADD2 정정과 같음(judge.py 그대로).
