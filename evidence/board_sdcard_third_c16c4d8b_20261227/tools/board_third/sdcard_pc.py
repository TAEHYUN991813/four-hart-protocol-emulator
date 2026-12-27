# PC 쪽: VCP 로 무수정 Zephyr 호스트의 셸에 명령을 차례로 보내고, 받은 바이트 그대로(.raw)와 줄마다 시각을 붙인 기록(.txt)을 남기는 스크립트 (판정 없음)
"""usage: python3 -B sdcard_pc.py <vcp tty> <output without ending> <step> [<step> ...]
steps:
  reset              runs the command of the environment variable SDCARD_RESET (the reset of the debug probe) with the port open, and waits for
                     the first prompt; the boot banner is in the log
  <shell command>    is sent as it is
  until:<n>:<cmd>    the command again and again until two answers in a row have no line "Bad data CRC", at most n times
  ila:<cmd>          the command, and one second after it was sent a capture of the chip's pins is asked for (ila_series.tcl looks into the
                     folder of the environment variable SDCARD_ILA); without that script the command runs all the same and the log says so
  long:<cmd>         as ila:, but 0.3 s after it was sent ("fs read_test" is over after 1.2 s at the highest clock), and the capture <row>_long waits
                     for a long pause inside a block
A command is over when the prompt stands at the end of the output and nothing has come for 1.5 s: the shell prints its log lines after the
prompt, and the log thread wakes up only 1.0 s after the first message (CONFIG_LOG_PROCESS_THREAD_SLEEP_MS=1000 in the images). Behind devmem,
which writes no log line, 0.3 s are enough.
<output>.raw: all bytes as they came. <output>.txt: "<time> <TAB> <line>" without colours, and lines "# <time> send|end|..." of this program.
Exit code 0: all steps are finished; 3: one was not (nothing more is sent); 4: the reset failed."""
import os
import re
import shlex
import subprocess
import sys
import time

PROMPT = "uart:~$ "
QUIET = 1.5                       # s
ILA = os.environ.get("SDCARD_ILA", "")
LIMIT = float(os.environ.get("SDCARD_LIMIT", "300"))        # s for one command: "fs read" prints about 620,000 characters, 54 s at 115,200
ESC = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


class Log:
    def __init__(self, tty, out):
        import serial
        self.s = serial.Serial(tty, 115200, timeout=0.05, write_timeout=3)
        self.raw, self.txt = open(out + ".raw", "wb"), open(out + ".txt", "w", encoding="utf8")
        self.part, self.last, self.lines = "", time.time(), []

    def note(self, s):
        self.txt.write("# %.3f %s\n" % (time.time(), s))
        self.txt.flush()

    def poll(self):
        """Takes what has come; the lines of the current step are kept in self.lines, the unfinished one in self.part."""
        b = self.s.read(self.s.in_waiting or 1)
        if not b:
            return
        self.last = time.time()
        self.raw.write(b)
        self.part += b.decode("latin-1")
        while "\n" in self.part:
            line, self.part = self.part.split("\n", 1)
            line = ESC.sub("", line).rstrip("\r")
            self.lines.append(line)
            self.txt.write("%.3f\t%s\n" % (self.last, line))

    def flush(self):
        """At the end of a step: the prompt that waits for the next command."""
        self.raw.flush()
        self.txt.flush()

    def wait_prompt(self, need, limit, alive=None, quiet=QUIET):
        """True when `need` finished lines have come, the prompt is the last thing and it has been quiet for `quiet` seconds."""
        end = time.time() + limit
        while time.time() < end:
            self.poll()
            if alive is not None and alive.poll() is None:
                self.last = time.time()                     # the reset command still runs
                continue
            if len(self.lines) >= need and ESC.sub("", self.part).endswith(PROMPT) and time.time() - self.last > quiet:
                return True
        return False


def reset(log):
    cmd = os.environ.get("SDCARD_RESET", "")
    if not cmd:
        log.note("reset NOT POSSIBLE: SDCARD_RESET is empty")
        return False
    log.s.reset_input_buffer()
    log.part, log.lines = "", []
    log.note("reset")
    p = subprocess.Popen(shlex.split(cmd), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    ok = log.wait_prompt(1, 60, p)
    log.note("reset end rc %s, prompt %s" % (p.poll(), "seen" if ok else "NOT SEEN"))
    log.flush()
    return ok and p.poll() == 0


def ask_capture(log, row):
    """Asks for the capture while the command runs; None if nobody is there who makes it."""
    if not os.path.exists(os.path.join(ILA, "ready")):
        log.note("capture NOT POSSIBLE")
        return None
    end = time.time() + (0.3 if row.endswith("_long") else 1)
    while time.time() < end:
        log.poll()
    open(os.path.join(ILA, row + ".req"), "w").close()
    log.note("capture asked for")
    return os.path.join(ILA, row)


def command(log, c, row=None):
    """Number of lines "Bad data CRC" in the answer, or None if the command did not end."""
    log.lines, t0 = [], time.time()
    log.note("send %s" % c)
    log.s.write((c + "\r").encode())
    asked = ask_capture(log, row) if row else None
    ok = log.wait_prompt(1, LIMIT, quiet=0.3 if c.startswith("devmem ") else QUIET)
    n = sum("Bad data CRC" in x for x in log.lines)
    log.note("%s %s (%.1f s, %d lines \"Bad data CRC\")" % ("end" if ok else "NOT FINISHED", c, log.last - t0, n))
    if asked:
        end = time.time() + 15
        while not os.path.exists(asked + ".done") and not os.path.exists(asked + ".failed") and time.time() < end:
            time.sleep(0.1)
        log.note("capture %s" % ("done" if os.path.exists(asked + ".done") else "NOT DONE"))
    log.flush()
    return n if ok else None


def main(tty, out, steps):
    log = Log(tty, out)
    for st in steps:
        if st == "reset":
            if not reset(log):
                return 4
            continue
        m = re.match(r"(ila|long):(.*)", st)
        if m:
            if command(log, m[2], os.path.basename(out) + ("_long" if m[1] == "long" else "")) is None:
                return 3
            continue
        m = re.match(r"until:(\d+):(.*)", st)
        good, todo = 0, int(m.group(1)) if m else 1
        while todo and good < 2:
            n = command(log, m.group(2) if m else st)
            if n is None:
                return 3
            good, todo = good + 1 if n == 0 else 0, todo - 1
    log.note("finished %d steps" % len(steps))
    log.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3:]))
