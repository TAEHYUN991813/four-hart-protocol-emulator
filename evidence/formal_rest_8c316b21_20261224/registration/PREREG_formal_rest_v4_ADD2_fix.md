<!-- ADD2 의 "판정" 항목을 거두는 정정 (지휘, 2026-12-24 06:16:44 KST, 재실행 전) -->
# ADD2 정정

- ADD2 의 "judge.py 는 capture 의 끝 표지를 잘못 찾는다" 는 틀린 말이라 거둠. 스크립트의 103 행이 CAPTURE_ALL PASS 를 찍고(101 행의 CAPTURE_MUTANTS PASS 다음), judge.py 가 처음부터 맞음. 스크립트를 101 행까지만 읽고 쓴 잘못임.
- 판정: 첫 결과와 재실행 모두 judge.py 를 고치지 않고 그대로 씀(capture 는 CAPTURE_ALL PASS).
- ADD2 의 나머지는 그대로임.
