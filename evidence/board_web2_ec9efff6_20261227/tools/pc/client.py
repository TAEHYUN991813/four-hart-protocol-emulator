#!/usr/bin/env python3
# 이름 공간 안에서 한 행의 손님 노릇: 손대지 않은 ping, curl, 크롬을 부르고 그 출력을 그대로 파일로 남기는 스크립트
"""usage (inside pc/ns.sh): client.py <folder> <seed, hex> <kind> <arguments>
  ping <times> <first size> <last size> <step>   for every size: ping -A -c <times> -s <size> -p <16 random bytes>       ping.txt
                                                 then curl asks a port where nobody listens                              closed.txt
  pages <clients> <pages each> <mix>             so many curl at the same time, each asks for one page after the other.  pages_<c>.bin: what
                                                 came, header and page; curl_<c>.txt: status, local port, bytes, seconds, exit code of every
                                                 page. mix 0: only "/". mix 1: "/", "/1", "/0" and "/x", drawn by the seed
  chrome                                         pc/chrome.sh: a window of Chrome, a click on the link, the text of the page
  refuse <pages>                                 for the controls: three pings, then curl with 3 seconds for every page"""
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CHIP = "<private address>"
WRITE = "%{stderr}%{http_code} %{local_port} %{size_download} %{time_total} %{exitcode}\\n"


def ping(out, r, times, first, last, step):
    with open(out + "/ping.txt", "wb") as f:
        for size in range(first, last + 1, step):
            pattern = bytes(r.choice([r.randrange(256), r.randrange(256), r.randrange(256), 0xC0, 0xDB]) for _ in range(16)).hex()
            f.write(b"== size %d pattern %s\n" % (size, pattern.encode()))
            f.flush()
            subprocess.call(["ping", "-n", "-A", "-c", str(times), "-W", os.environ.get("PING_WAIT", "2"), "-s", str(size), "-p", pattern, CHIP], stdout=f, stderr=f)


def curl(out, name, paths, limit):
    with open("%s/urls_%s.txt" % (out, name), "w") as f:
        f.write("".join('url = "http://%s%s"\n' % (CHIP, p) for p in paths))
    with open("%s/pages_%s.bin" % (out, name), "wb") as o, open("%s/curl_%s.txt" % (out, name), "wb") as e:
        return subprocess.Popen(["curl", "-s", "-i", "--max-time", str(limit), "-w", WRITE, "-K", "%s/urls_%s.txt" % (out, name)], stdout=o, stderr=e)


def main(argv):
    os.environ["LC_ALL"] = "C"                                    # the judge reads the words of ping and curl
    out, r, kind, a = argv[1], random.Random(int(argv[2], 16)), argv[3], argv[4:]
    if kind == "ping":
        ping(out, r, *map(int, a))
        with open(out + "/closed.txt", "wb") as f:
            subprocess.call(["curl", "-sS", "--max-time", "60", "http://%s:81/" % CHIP], stdout=f, stderr=f)
    elif kind == "pages":
        clients, pages, mix = map(int, a)
        run = [curl(out, str(c), [r.choice(["/", "/1", "/0", "/x"]) if mix else "/" for _ in range(pages)], os.environ.get("PAGE_LIMIT", "60")) for c in range(clients)]
        for p in run:
            p.wait()
    elif kind == "chrome":
        return subprocess.call(["bash", HERE + "/chrome.sh", out])
    elif kind == "refuse":
        ping(out, r, 3, 56, 56, 1)
        curl(out, "0", ["/"] * int(a[0]), os.environ.get("REFUSE_LIMIT", "3")).wait()
    else:
        raise SystemExit("CLIENT_FAIL unknown kind " + kind)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
