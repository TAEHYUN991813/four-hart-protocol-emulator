#!/usr/bin/env python3
# 마른 시험용 STM32 프로그래머 대역: 플래시 읽기, 쓰기, 레지스터 읽기 명령을 알아듣고, 쓴 프로그램을 시뮬레이터의 G474 에서 시작시키며 진짜 도구와 같은 줄을 적음
"""env DRY_SOCKET: the socket of um_dry; DRY_ORIG: the original image; DRY_FLASH: a file that gets one line for each write"""
import hashlib
import os
import shutil
import socket
import sys


def sim(line):
    s = socket.socket(socket.AF_UNIX)
    s.connect(os.environ["DRY_SOCKET"])
    f = s.makefile("rw")
    f.write(line + "\n")
    f.flush()
    return f.readline().strip()


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


a = sys.argv[1:]
if "-u" in a:
    shutil.copy(os.environ["DRY_ORIG"], a[a.index("-u") + 3])
elif "-w" in a:
    f = a[a.index("-w") + 1]
    name = "orig" if sha(f) == sha(os.environ["DRY_ORIG"]) else "uart_echo" if "uart_echo" in f else "uart_scope3"
    open(os.environ["DRY_FLASH"], "a").write("%s %s\n" % (name, sha(f)))
    if sim("F " + name) != "0":
        sys.exit("the simulator did not take the program")
    print("Download verified successfully")
else:
    for i, x in enumerate(a):
        if x == "-r32":
            print("0x%08X : %s" % (int(a[i + 1], 16), sim("M %x" % int(a[i + 1], 16))))
