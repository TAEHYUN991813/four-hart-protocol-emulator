# 시연 비트에서 pe_demo.py bringup 과 mbist 를 정해진 시간 동안 반복하고 회차별 PASS/FAIL 과 합계를 남기는 장시간 실행기
"""Run on the ZCU104 (PYNQ, Python 3.6) as root, next to pe_demo.py and a copy of host/pehost.

    sudo python3 soak_demo.py HOURS LOG        e.g. sudo python3 soak_demo.py 8 soak.log

Each round runs `pe_demo.py bringup` and then `pe_demo.py mbist` as separate processes (the
chip state is set up again by each command) and records, per round, the UTC time, the two
results and the counts of PASS, FAIL and SKIP lines. A round passes when both commands print
`RESULT ... PASS`. The log gets one line per round and a summary every 10 rounds and at the
end; the last line is `SOAK PASS` or `SOAK FAIL` with the totals. The run stops after HOURS
of wall time (the round in progress is finished). Exit 0 only for SOAK PASS.
"""
import datetime
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def run(cmd):
    t0 = time.time()
    p = subprocess.run([sys.executable, os.path.join(HERE, "pe_demo.py"), cmd],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    out = p.stdout
    name = {"bringup": "bring-up"}.get(cmd, cmd)   # pe_demo.py prints "RESULT bring-up PASS"
    ok = p.returncode == 0 and re.search(r"^RESULT %s PASS$" % name, out, re.M) is not None
    n = {k: len(re.findall(r"^\[%s\]" % k, out, re.M)) for k in ("PASS", "FAIL", "SKIP")}
    n["MBIST_PASS"] = len(re.findall(r"^MBIST .* PASS:", out, re.M))
    return ok, n, out, time.time() - t0


def main():
    hours, path = float(sys.argv[1]), sys.argv[2]
    end = time.time() + hours * 3600
    rounds = good = 0
    first_fail = None
    with open(path, "a") as log:
        def w(s):
            log.write(s + "\n")
            log.flush()
            print(s, flush=True)
        w("start %s UTC, %.2f h, bit as loaded (record its MD5 beside this log)" % (
            datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), hours))
        while time.time() < end:
            rounds += 1
            b_ok, b, b_out, b_s = run("bringup")
            m_ok, m, m_out, m_s = run("mbist")
            ok = b_ok and m_ok
            good += ok
            w("%d %s bringup %s (%d PASS %d FAIL %d SKIP, %.0f s) mbist %s (%d of 10 PASS, %.0f s)" % (
                rounds, datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
                "PASS" if b_ok else "FAIL", b["PASS"], b["FAIL"], b["SKIP"], b_s,
                "PASS" if m_ok else "FAIL", m["MBIST_PASS"], m_s))
            if not ok and first_fail is None:
                first_fail = rounds
                w("first failing round %d, output follows" % rounds)
                for line in (b_out + m_out).splitlines():
                    w("  | " + line)
            if rounds % 10 == 0:
                w("summary %d rounds, %d pass, %d fail" % (rounds, good, rounds - good))
        verdict = "PASS" if rounds and good == rounds else "FAIL"
        w("SOAK %s: %d rounds, %d pass, %d fail%s, end %s UTC" % (
            verdict, rounds, good, rounds - good,
            "" if first_fail is None else ", first fail round %d" % first_fail,
            datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")))
    sys.exit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main()
