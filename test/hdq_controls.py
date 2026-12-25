#!/usr/bin/env python3
# 심은 버그 대조: 펌웨어 사본의 한 곳을 바꾸고 미리 정한 동결 시험이 실패하는지 확인하는 스크립트
# SPDX-License-Identifier: Apache-2.0
"""Planted-bug controls of the HDQ firmware (names and tests fixed in notes/prereg_r4_hdq.md).

  python3 extra/hdq_controls.py [name ...]      from the work folder, one simulation at a time

Each entry replaces one text that occurs exactly once in the firmware, writes the copy to
out/ctl_<name>.pe and runs the named test of the frozen test_hdq.py on it through HDQ_HOST_FW or
HDQ_DEVICE_FW. In a checkout the same is
`HDQ_HOST_FW=<copy> make -B NODUMP=1 COCOTB_TEST_MODULES=test_hdq COCOTB_TESTCASE=<test>`.
"""
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "..")
HOST, DEVICE = "hdq_host.pe", "hdq_device.pe"

CONTROLS = {
    "H1": (HOST, ".equ T_SMP, 406 ", ".equ T_SMP, 531 ", "test_hdq_host_read_corners",
           "data bit sampled at 85 us"),
    "H2": (HOST, ".equ T_RSPS, 1363 ", ".equ T_RSPS, 1113 ", "test_hdq_host_read_corners",
           "gives up 300 us after the R/W fall"),
    "H3": (HOST, ".equ T_BR, 375 ", ".equ T_BR, 188 ", "test_hdq_host_write", "t(BR) 30 us"),
    "H4": (HOST, "tout:   ldi r7, 1", "tout:   ldi r7, 0", "test_hdq_host_no_response",
           "a timeout reported as data"),
    "D1": (DEVICE, ".equ T_SMP, 469 ", ".equ T_SMP, 656 ", "test_hdq_device_host_corners",
           "host bit sampled at 105 us"),
    "D2": (DEVICE, "jz brk                  ; the host holds the line: a break", "jz own",
           "test_hdq_device_break", "a line still low after an own low does not end the response"),
    "D3": (DEVICE, "jz brk\n        djnz r4, bit\n",
           "jz keep\n        djnz r4, bit\n        ret\nkeep:   waitp HDQ, 1\n        jmp bit\n", "test_hdq_device_break",
           "a break inside a command does not clear the bits received"),
    "D4": (DEVICE, ".equ T_NEXT, 331 ", ".equ T_NEXT, 550 ", "test_hdq_device_read", "t(CYCD) and t(RSPS) 255 us"),
}


def run(name):
    fw, old, new, test, what = CONTROLS[name]
    with open(os.path.join(WORK, "firmware", fw), encoding="utf8") as f:
        text = f.read()
    assert text.count(old) == 1, f"{name}: {text.count(old)} places"
    copy = os.path.abspath(os.path.join(WORK, "out", f"ctl_{name}.pe"))
    with open(copy, "w", encoding="utf8") as f:
        f.write(text.replace(old, new))
    env = dict(os.environ, **{"HDQ_HOST_FW" if fw == HOST else "HDQ_DEVICE_FW": copy})
    out = subprocess.run(["./run", "sim", "test_hdq", test], cwd=WORK, env=env, capture_output=True, text=True).stdout
    with open(os.path.join(WORK, re.search(r"log (\S+)", out).group(1)), encoding="utf8") as f:
        log = f.read()
    failed = re.search(rf"{test} failed", log) is not None
    reason = re.search(r"AssertionError: (.*)", log)
    print(f"{name} | {what} | {test} | {'CAUGHT' if failed else 'MISSED'} | "
          f"{reason.group(1)[:170] if reason else '-'}", flush=True)


for n in sys.argv[1:] or CONTROLS:
    run(n)
