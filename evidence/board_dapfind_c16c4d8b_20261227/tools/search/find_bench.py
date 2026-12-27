# 보드 쪽 스크립트에 파일로 부탁을 전하는 통로(Board): pc/dap_run.py 의 것을 그대로 옮긴 모듈
import shlex
import subprocess
import time

LOOP = ("cd %s && while read -r n c; do echo \"$n $c\" > DAP_CMD.new && mv -f DAP_CMD.new DAP_CMD; i=0; "
        "while ! grep -q \"^$n \" DAP_ACK 2>/dev/null; do sleep 0.02; i=$((i+1)); [ $i -lt 250 ] || break; done; "
        "grep \"^$n \" DAP_ACK 2>/dev/null || echo \"$n none\"; done")


class Board:
    """Requests to board/dap_board.py through files in its folder, over one shell that stays open."""

    def __init__(self, folder, shell, log):
        self.p = subprocess.Popen(shell + [LOOP % shlex.quote(folder)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, universal_newlines=True, bufsize=1)
        self.n, self.log = 0, log

    def ask(self, text):
        self.n += 1
        self.p.stdin.write("%d %s\n" % (self.n, text))
        a = self.p.stdout.readline().strip()
        self.log.write("%.3f %s -> %s\n" % (time.time(), text, a))
        self.log.flush()
        return a.partition(" ")[2]

    def close(self):
        self.p.stdin.close()
        self.p.wait(10)
