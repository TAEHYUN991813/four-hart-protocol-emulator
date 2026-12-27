#!/usr/bin/env python3
# PC 쪽: ST-LINK 가상 직렬 포트로 되보내기 프로그램(uart_echo_moment)에 명령 한 줄을 보내고 답 한 줄을 적는 스크립트
"""usage: um_g474.py <serial port> <command ...>        prints "G474 <answer>"; exit 0 if the answer begins with ok
"hello" is asked three times, because a stray character after a reset can spoil the first line. Every other command is sent once."""
import sys
import time

import serial


def ask(s, line, limit):
    s.write((line + "\n").encode())
    end, buf = time.time() + limit, b""
    while time.time() < end and b"\n" not in buf:
        buf += s.read(s.in_waiting or 1)
    return buf.split(b"\n")[0].decode("ascii", "replace").strip()


def main(argv):
    line = " ".join(argv[2:])
    s = serial.Serial(argv[1], 115200, timeout=0.1, write_timeout=5)
    try:
        time.sleep(0.1)
        s.reset_input_buffer()
        a = ""
        for _ in range(3 if line == "hello" else 1):
            a = ask(s, line, 2.0)
            if line != "hello" or a.startswith("P uart_echo ready"):
                break
    finally:
        s.close()
    print("G474 " + (a or "no answer"))
    return 0 if a.startswith("P uart_echo ready" if line == "hello" else "ok " + line.split()[0]) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
