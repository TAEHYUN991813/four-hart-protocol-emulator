#!/usr/bin/env python3
# r7_full 의 job 표와 자리 일정으로 r5_dispatch.sh 의 배정(긴 것부터, PC 제한, until 자리)을 흉내 내 끝 시각을 어림하는 도구 (estimate_r6_end.py 를 r7 자리로 고침)
"""usage: estimate_r7_end.py [--dir DIR] [--start "2026-12-25 04:00"] [--th 1.3] [--wm 1.9] [--fw-open "2026-12-25 09:00"] [--no-blind]

Jobs: DIR/expected_runs_r5.tsv + DIR/blind_jobs_r5.tsv, seconds from DIR/runtimes.tsv (fpga-work seconds), as the
dispatcher builds q/jobs.tsv (longest first). A seat takes the longest unclaimed job its host may run
(runtimes.tsv hosts column: any, or a list; test_thirdparty is fpga-work only). A linux-mini seat takes only a run
that ends 600 s before --lm-until at factor --lm, as the dispatcher does for until seats.
Seats: window-mini 16-23, taehyun 10, 11, linux-mini 12-23 and fpga-work 0-3, 7-9 from --start; fpga-work 4-6 from --fw-open.
Wall on a seat = est x factor: fpga-work 1.0, taehyun --th, window-mini --wm (hosts.conf 19 = 1.9).
Changes from estimate_r5_end.py: the seats, the hosts column is honoured, --dir.
"""
import argparse, datetime as D, heapq, os
ap = argparse.ArgumentParser()
ap.add_argument("--dir", default=os.path.dirname(os.path.abspath(__file__)))
ap.add_argument("--start", default="2026-12-25 04:00"); ap.add_argument("--th", type=float, default=1.3)
ap.add_argument("--wm", type=float, default=1.9); ap.add_argument("--fw-open", default="2026-12-25 09:00")
ap.add_argument("--lm", type=float, default=5.0); ap.add_argument("--lm-until", default="2026-12-25 14:00")
ap.add_argument("--no-blind", action="store_true")
a = ap.parse_args(); R = a.dir
T = lambda s: D.datetime.strptime(s, "%Y-%m-%d %H:%M").timestamp()
rows = lambda p: [l.rstrip("\n").split("\t") for l in open(p) if l.strip() and not l.startswith("#")] if os.path.exists(p) else []
rt = {r[0]: (int(r[1]), r[2]) for r in rows(R + "/runtimes.tsv")}
jobs = [(rt.get(r[0], (3600, "any"))[0], r[0], rt.get(r[0], (3600, "any"))[1]) for r in rows(R + "/expected_runs_r5.tsv")]
if not a.no_blind:
    jobs += [(int(r[2]), r[0], "any") for r in rows(R + "/blind_jobs_r5.tsv")]
jobs.sort(reverse=True)
t0 = T(a.start)
seats = [("window-mini", c, t0, a.wm) for c in range(16, 24)]
seats += [("taehyun", c, t0, a.th) for c in (10, 11)]
seats += [("fpga-work", c, max(t0, T(a.fw_open)) if c in (4, 5, 6) else t0, 1.0) for c in range(10)]
seats += [("linux-mini", c, t0, a.lm) for c in range(12, 24)]; LMU = T(a.lm_until)
ev = [(s[2], i) for i, s in enumerate(seats)]; heapq.heapify(ev)
left = list(jobs); end = t0; busy = {}; last = None
while ev and left:
    t, i = heapq.heappop(ev); h, c, _, f = seats[i]
    pick = next((j for j in left if (j[2] == "any" or h in j[2].split(",")) and (h != "linux-mini" or t + j[0] * f + 600 < LMU)), None)
    if pick is None:
        continue
    left.remove(pick); w = pick[0] * f; busy[h] = busy.get(h, 0) + w
    if t + w > end: end, last = t + w, (pick[1], h, c, D.datetime.fromtimestamp(t).strftime("%m-%d %H:%M"))
    heapq.heappush(ev, (t + w, i))
fmt = lambda x: D.datetime.fromtimestamp(x).strftime("%m-%d %H:%M")
print(f"jobs {len(jobs)}, work {sum(j[0] for j in jobs) / 3600:.1f} h (fpga-work seconds); start {a.start}: window-mini 16-23 x{a.wm}, taehyun 10,11 x{a.th}, linux-mini 12-23 x{a.lm} until {a.lm_until}; fpga-work 0-3, 7-9 x1.0, 4-6 from {a.fw_open}")
print("seat hours used (wall): " + ", ".join(f"{h} {v / 3600:.1f} h" for h, v in busy.items()))
print(f"end {fmt(end)}; last to end: {last[0]} on {last[1]} cpu {last[2]} started {last[3]}" + (f"; NOT PLACED {len(left)}" if left else ""))
