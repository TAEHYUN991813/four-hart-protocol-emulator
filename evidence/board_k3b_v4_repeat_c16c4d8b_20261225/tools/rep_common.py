# K3b 반복 시험의 공통 부분: G474 가 VCP 로 내보내는 글을 탐색 하나씩으로 나누고, 등록된 judge_auto2.py 의 규칙으로 판정하는 함수
import importlib.util, json, os, re

K0 = "<work>/GATE/v3v4_20261222/board_k3b_v4_20261224"
_s = importlib.util.spec_from_file_location("judge_auto2", os.path.join(K0, "judge_auto2.py"))
J = importlib.util.module_from_spec(_s); _s.loader.exec_module(J)
PRED = json.load(open(os.path.join(K0, "prediction_k3b_v4_stage1.json")))
DIFF1 = re.compile(r"REPEAT first diff at")


class Search:
    """탐색 하나: 48 회 판정 줄, 결과 줄, (R 을 보냈으면) 반복 읽기 줄"""

    def __init__(self, br, flip, armed):
        self.br, self.flip, self.armed = br, flip, armed
        self.rounds, self.res, self.rep, self.saw_flip, self.saw_arm = {}, None, None, None, False
        self.other, self.saw_diff = 0, False

    def feed(self, line):
        if m := J.FLIP.search(line):
            self.saw_flip = int(m.group(1))
        elif "REPEAT armed" in line:
            self.saw_arm = True
        elif (m := J.ROUND.search(line)) and m.group(1) == self.br:
            self.rounds[int(m.group(2))] = (J.hexes(m.group(3)), J.hexes(m.group(4)))
        elif (m := J.RESULT.search(line)) and m.group(1) == self.br:
            self.res = J.hexes(m.group(2))
        elif (m := J.REPEAT.search(line)) and m.group(1) == self.br:
            self.rep = (int(m.group(2)), int(m.group(3)), J.hexes(m.group(4)))
        elif DIFF1.search(line):
            self.saw_diff = True
        elif line.strip():
            self.other += 1

    def complete(self):
        # 다른 값이 있으면 G474 가 'REPEAT first diff at' 줄을 하나 더 내보내므로 그 줄까지 기다림
        return self.res is not None and (not self.armed or (self.rep is not None and (self.rep[1] == 0 or self.saw_diff)))

    def verdict(self):
        """(상태, 까닭 목록, lo, hi, offset). 상태: ok | wrong | unreadable"""
        if not self.complete() or len(self.rounds) != 48 or self.other or self.saw_flip != self.flip or self.saw_arm != self.armed:
            return "unreadable", [f"판정 줄 {len(self.rounds)}/48, 결과 {self.res is not None}, 반복 {self.rep is not None}, 다른 글 {self.other} 줄"], None, None, None
        why, _ = J.judge(self.br, self.rounds, self.res, self.flip, PRED)
        if self.armed:
            n, d, first = self.rep
            if n != 1000 or d != 0 or first != self.res:
                why = why + [f"반복 읽기 n={n} diff={d}, 첫 값이 결과와 {'같음' if first == self.res else '다름'}"]
        return ("ok" if not why else "wrong"), why, J.s8(self.res[7]), J.s8(self.res[8]), J.s8(self.res[9])


def plan(i):
    """i 번째 탐색의 (BR, FLIP 회차, 반복 여부): 6 과 7 을 번갈아, 100 번마다 하나는 대조(37 회차를 뒤집음, 반복 없음)"""
    if i % 100 == 99:
        return "6", 37, False
    return ("6" if i % 2 == 0 else "7"), None, True


def command(br, flip, armed):
    return (f"F{flip:02d}" if flip is not None else "") + ("R" if armed else "") + br
