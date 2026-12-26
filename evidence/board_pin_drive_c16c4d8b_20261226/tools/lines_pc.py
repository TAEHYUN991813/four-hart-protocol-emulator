#!/usr/bin/env python3
# PC 쪽 진단: G474 의 줄 표본 프로그램(g474_lines_unit)에 edge 세기와 ADC 표본을 시키고 답 줄을 파일에 적는 스크립트
"""usage: python3 -B lines_pc.py <vcp tty> <out file>"""
import sys, time
import serial
s = serial.Serial(sys.argv[1], 115200, timeout=0.3); time.sleep(0.2)
f = open(sys.argv[2], "a")
for cmd, last in [("nstat", "N_STAT"), ("edges 2 100", "N_EDGES"), ("edges 3 100", "N_EDGES")] + [("adc %d 1024" % k, "N_RAW s%d 448" % k) for k in (0, 1, 2, 3)] + [("noff", "N_OFF")]:
    s.reset_input_buffer(); s.write((cmd + "\n").encode()); f.write("CMD %.3f %s\n" % (time.time(), cmd))
    t = time.time()
    while time.time() - t < 5:
        r = s.readline().decode(errors="replace").strip()
        if r:
            f.write("ANS %.3f %s\n" % (time.time(), r))
        if r.startswith(last) or r.startswith("N_ERR"):
            break
f.write("DONE lines_pc\n"); f.close()
