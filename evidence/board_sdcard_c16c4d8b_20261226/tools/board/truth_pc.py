# PC 쪽: truth 줄에서 VCP 로 G474 프로그램(main_truth.c)에 명령을 차례로 보내고 답을 받은 그대로 적는 스크립트 (tune_pc.py 의 사본, 판정 없음)
"""usage: python3 -B truth_pc.py <vcp tty> <out> <command> [<command> ...]        a command is one argument, e.g. "speed 5" "search" "pairs 2000 7"
The file gets "# <time> send <command>" and then every line of the answer. A command is finished by its line "TUNE OK <command>".
Exit code 0: all commands were finished; 3: one was not (the last line says which), and nothing more is sent."""
import sys
import time

LIMIT = 900.0      # seconds without a finished answer; one of the long runs takes up to 30 s


def main(tty, out, cmds):
    import serial
    s = serial.Serial(tty, 115200, timeout=0.2, write_timeout=3)
    time.sleep(0.2)
    s.reset_input_buffer()
    f = open(out, "a")
    for c in cmds:
        f.write("# %.3f send %s\n" % (time.time(), c))
        f.flush()                                          # so that a command without an answer is in the file
        s.write((c + "\n").encode())
        end, buf, done = time.time() + LIMIT, b"", False
        while not done and time.time() < end:
            buf += s.read(s.in_waiting or 1)
            while b"\n" in buf and not done:
                line, buf = buf.split(b"\n", 1)
                line = line.decode(errors="replace").strip()
                if line:
                    f.write(line + "\n")
                if line.startswith("TUNE ERR"):
                    end = 0
                done = line == "TUNE OK " + c
        f.flush()
        if not done:
            f.write("# %.3f NOT FINISHED %s\n" % (time.time(), c))
            return 3
    f.write("# %.3f finished %d commands\n" % (time.time(), len(cmds)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], sys.argv[3:]))
