#!/usr/bin/env python3
# 배우는 프로그램을 따로 떼어 낸 프로세스에 가두는 상자: 들어가는 것은 알려 준 바이트와 칩의 기록뿐, 파일과 네트워크는 운영체제가 막음
# SPDX-License-Identifier: Apache-2.0
"""The learner works in a locked process of its own, and this file is the only door.

The test knows the drawn sheet, so the learner must not run beside it. learner() starts this file as a second
process with no arguments and an empty environment. What goes in: the payloads of the lesson, and the record of each
message that the learner asks for. What comes out: the sheet, the programs for core 0 and core 1, and notes for the reader.

The lock is closed before the first line of learn.py and program.py runs, and it stays closed until the process ends:
  1. On Linux the kernel refuses every system call that is not in CALLS (seccomp). The process can read its input, write its
     answer and use memory. It cannot open a file, reach another process, start one, or use the network.
  2. Python refuses the same things (sys.addaudithook), with clearer messages. On other systems this is all there is: it stops
     mistakes, not a learner that means to cheat, and box_test.py fails there.
box_test.py puts learners into the box that try to get around this. A learner that computes for ten minutes is ended.

The door also takes out of a record what is not the signal: how long the wires rested before the first change, and how long
the test went on recording after the last one. Every record shows its silence to the end of the memory (docs/capture.md).
"""
import itertools  # noqa: F401  the modules that learn.py and program.py use have to be there before the lock closes
import json
import math  # noqa: F401
import os
import random  # noqa: F401
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
AFTER = 448     # entries that the capture keeps from the first change on
TIMES = 4       # how often one message can be heard
# read write close fstat lseek mmap mprotect munmap brk rt_sigaction rt_sigprocmask rt_sigreturn mremap madvise
# sigaltstack futex clock_gettime restart_syscall getrandom exit exit_group
CALLS = {"x86_64": (0xC000003E, (0, 1, 3, 5, 8, 9, 10, 11, 12, 13, 14, 15, 25, 28, 131, 202, 228, 219, 318, 60, 231)),
         "aarch64": (0xC00000B7, (63, 64, 57, 80, 62, 222, 226, 215, 214, 134, 135, 139, 216, 233, 132, 98, 113, 128, 278, 93, 94))}


def signal(record):
    """[entries, trigger, prescale, full]: the record from the last entry before the first change, silent to the end of the memory."""
    e, k = record.entries, record.trigger
    if k is None:
        return "", None, record.prescale, False
    first = e[k - 1][0] if k else e[-1][0]                   # the levels at rest
    e = [(first, 0), (e[k][0], 0), *e[k + 1:]]
    if not record.full:                                      # the test stopped the capture in the silence: let it run on
        e += [(e[-1][0], 255)] * (1 + AFTER - len(e))
    return "".join("%02x%02x" % tuple(x) for x in e[:1 + AFTER]), 1, record.prescale, True


def learner(hear, payloads):
    """hear(i, prescale) lets the device say message i and returns the Record of the chip.
    Returns (sheet, core0, core1, notes); sheet and programs are None if the learner is not sure."""
    import subprocess
    p = subprocess.Popen([sys.executable, "-I", "-B", os.path.join(HERE, "box.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         text=True, cwd="/", env={})
    asked = [0] * len(payloads)
    try:
        say = {"payloads": [x.hex() for x in payloads]}
        while True:
            p.stdin.write(json.dumps(say) + "\n")
            p.stdin.flush()
            line = p.stdout.readline()
            if not line:
                raise RuntimeError("the learner ended without an answer")
            a = json.loads(line)
            if "error" in a:
                raise RuntimeError(a["error"])
            if "hear" not in a:
                return a["sheet"], a["core0"], a["core1"], a["notes"]
            i, prescale = a["hear"]
            if type(i) is not int or type(prescale) is not int or not 0 <= i < len(payloads) or not 0 <= prescale <= 7:
                raise RuntimeError(f"there is no message {i!r} at time step {prescale!r}")
            asked[i] += 1
            if asked[i] > TIMES:
                raise RuntimeError(f"message {i} was already heard {TIMES} times")
            say = dict(zip(("entries", "trigger", "prescale", "full"), signal(hear(i, prescale))))
    finally:
        p.stdin.close()
        p.stdout.close()
        p.wait()


def lock():
    """Closes the lock for the rest of the life of this process."""
    if sys.platform == "linux":
        import ctypes
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (600, 600))
        arch, calls = CALLS[os.uname().machine]
        # a classic BPF program over struct seccomp_data: [architecture right? else no][number in the list? then yes][no]
        step = lambda code, yes, no, k: code.to_bytes(2, sys.byteorder) + bytes([yes, no]) + k.to_bytes(4, sys.byteorder)
        code = [step(0x20, 0, 0, 4), step(0x15, 1, 0, arch), step(0x06, 0, 0, 0x00050001), step(0x20, 0, 0, 0)]
        code += [x for n in calls for x in (step(0x15, 0, 1, n), step(0x06, 0, 0, 0x7FFF0000))] + [step(0x06, 0, 0, 0x00050001)]
        text = ctypes.create_string_buffer(b"".join(code))

        class Program(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ushort), ("code", ctypes.c_void_p)]

        c = ctypes.CDLL(None, use_errno=True)
        last = ctypes.c_ulong(0)
        if c.prctl(38, ctypes.c_ulong(1), last, last, last) or c.prctl(22, ctypes.c_ulong(2), ctypes.byref(Program(len(code), ctypes.addressof(text)))):
            raise OSError(ctypes.get_errno(), "the kernel did not take the lock")

    def close(event, _):
        if event.startswith(("open", "import", "os.", "socket.", "subprocess.", "ctypes.", "shutil.", "glob.", "pathlib.", "mmap.", "pty.", "sqlite3.", "urllib.")):
            raise PermissionError(f"the learner may not use {event}")

    sys.addaudithook(close)


def inside():
    into, out = sys.stdin, sys.stdout
    code = {}
    for name in ("learn", "program"):
        with open(os.path.join(HERE, name + ".py"), encoding="utf-8") as f:
            code[name] = f.read()

    class Record:
        """chip.Record as the learner sees it."""
        def __init__(self, entries, trigger, prescale, full):
            b = bytes.fromhex(entries)
            self.entries, self.trigger, self.prescale, self.full = list(zip(b[::2], b[1::2])), trigger, prescale, full

    def tell(x):
        out.write(json.dumps(x) + "\n")
        out.flush()

    def hear(i, prescale):
        tell({"hear": [i, prescale]})
        return Record(**json.loads(into.readline()))

    lock()
    try:
        learn, program = types.ModuleType("learn"), types.ModuleType("program")
        for m in (learn, program):
            exec(compile(code[m.__name__], m.__name__ + ".py", "exec"), m.__dict__)
        sheet, notes = learn.learn(hear, [bytes.fromhex(x) for x in json.loads(into.readline())["payloads"]])
        core0, core1 = (None, None) if sheet is None else (program.speak(sheet), program.understand(sheet))
        tell({"sheet": sheet, "core0": core0, "core1": core1, "notes": notes})
    except Exception as e:  # noqa: BLE001  the test counts it as wrong
        tell({"error": f"{type(e).__name__}: {e}"})


if __name__ == "__main__":
    inside()
