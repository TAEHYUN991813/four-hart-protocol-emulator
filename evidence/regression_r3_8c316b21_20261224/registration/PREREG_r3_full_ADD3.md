<!-- r3_full 등록의 덧붙임 ADD3: 판정 2' 를 지휘의 결정대로 엄격하게 (sub2, 2026-12-23 21:29:37 KST) -->
# ADD3: 판정 2 와 2'

지휘의 결정(21:3x)입니다.
- 등록한 판정 2 는 완화하지 않고 그 기준대로 채점합니다. 결과의 첫머리에 "registered 2: NOT MET, the expected column (fwload) was wrong" 과 걸린 run 의 목록을 그대로 둡니다.
- 판정 2' (ADD2 의 것을 바꿈): (a) 모든 run 의 모든 FWLOAD 줄에서, name 이 트리의 펌웨어 파일이면 sha256 앞 16 자가 그 파일 글의 sha256 과 같고, 아니면 name 이 "test text" 나 "<파일>+test text" 입니다. (b) FWLOAD 가 0 인 run 마다 프로그램이 칩에 어떻게 들어가는지를 소스로 확인해 한 낱말로 적습니다(none = 펌웨어를 싣지 않음, words = 시험이 만든 word 를 직접 씀, prebuilt = 미리 조립한 파일을 읽음, 그 밖은 그대로 적음). 펌웨어를 peasm.assemble 로 조립해 싣는데 FWLOAD 가 없는 run 이 하나라도 있으면 2' 는 FAIL 입니다.
- 종합 판정은 1, 2', 3, 4 로 합니다. 모두 맞으면 결과 문구는 "PASS under 1, 2', 3, 4; registered 2 not met" 입니다.
