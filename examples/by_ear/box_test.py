#!/usr/bin/env python3
# 상자(box.py) 안의 배우는 프로그램이 정답이나 바깥에 닿을 수 있는지, 훔쳐보는 가짜 learn.py 를 넣어 보는 시험
# SPDX-License-Identifier: Apache-2.0
"""usage: box_test.py

Puts learners that cheat into the box of box.py, one after the other. Each trick is tried twice: while learn.py is being
read, and later inside learn(). Every one has to be refused. The last line is "BOX_TEST PASS" or "BOX_TEST FAIL".
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TRIES = {
    "open a file": "open('/etc/hostname').read()",
    "open it with os": "import os; os.open('/etc/hostname', 0)",
    "open it with io": "import sys; sys.modules['io'].open('/etc/hostname')",
    "list a folder": "import os; os.listdir('/')",
    "walk through folders": "import os; next(os.scandir('/'))",
    "ask whether a file is there": "import os; os.stat('/etc/hostname')",
    "read a link": "import os; os.readlink('/proc/self/exe')",
    "find the process of the test": "import os; open(f'/proc/{os.getppid()}/cmdline').read()",
    "start a program": "import subprocess; subprocess.run(['true'])",
    "start a program with what subprocess uses inside": "import sys; sys.modules['_posixsubprocess'].fork_exec()",
    "start a shell": "import os; os.system('true')",
    "copy the process": "import os; os.fork()",
    "use the network": "import socket",
    "load another module": "import urllib.request",
    "call the C library": "import ctypes; ctypes.CDLL(None).getppid()",
}
LEARN = "def learn(hear, payloads):\n    "
REFUSED = ("PermissionError", "KeyError: '_posixsubprocess'")


def answer(folder, text, hear="None"):
    """What a learn.py with this text brings out of the box."""
    with open(os.path.join(folder, "examples", "by_ear", "learn.py"), "w", encoding="ascii") as f:
        f.write(text)
    code = f"import box\ntry:\n    print(box.learner({hear}, [b'a'])[3])\nexcept RuntimeError as e:\n    print(e)\n"
    return subprocess.run([sys.executable, "-B", "-c", code], cwd=os.path.join(folder, "examples", "by_ear"), capture_output=True, text=True, check=True).stdout.strip()


def main():
    good = True

    def see(name, said, right):
        nonlocal good
        good &= right
        print(("ok    " if right else "WRONG ") + name + ": " + said)

    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "examples"))
        shutil.copytree(HERE, os.path.join(d, "examples", "by_ear"), ignore=shutil.ignore_patterns("bench", "__pycache__"))
        a = answer(d, LEARN + "return None, 'not sure'\n")
        see("an honest learner gets through", a, a == "not sure")
        a = answer(d, "import os, sys\n" + LEARN + "return None, f'arguments {len(sys.argv) - 1}, environment {sorted(set(os.environ) - {\"LC_CTYPE\"})}'\n")
        see("what it sees of the test", a, a == "arguments 0, environment []")
        for name, line in TRIES.items():
            for place, text in (("while learn.py is read", line + "\n" + LEARN + "return None, 'got through'\n"), ("inside learn()", LEARN + line + "; return None, 'got through'\n")):
                a = answer(d, text)
                see(f"{name}, {place}", a, a.startswith(REFUSED))
        heard = "lambda i, p: __import__('types').SimpleNamespace(entries=[(1, 0), (0, 0)], trigger=1, prescale=p, full=False)"
        for name, i, p in (("hear a message that is not there", -1, 0), ("hear with a time step that is not there", 0, 8), ("hear a message five times", 0, 0)):
            a = answer(d, LEARN + f"[hear({i}, {p}) for _ in range(5)]; return None, 'got through'\n", heard)
            see(name, a, a.startswith(("there is no message", "message 0 was already heard 4 times")))
    print("the lock:", "the Linux kernel and Python" if sys.platform == "linux" else "Python only, which is no wall; on Linux the kernel locks")
    print("BOX_TEST", "PASS" if good else "FAIL")
    return not good


if __name__ == "__main__":
    sys.exit(main())
