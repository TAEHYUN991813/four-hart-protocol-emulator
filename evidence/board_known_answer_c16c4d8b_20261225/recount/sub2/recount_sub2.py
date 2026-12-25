# PREREG_known_answer 2~4절과 6절만 보고 vcp.txt.gz 원문에서 숨긴 시험을 다시 세는 독립 재집계기
"""Independent recount of the known-answer board test.

Written from PREREG_known_answer.md sections 2-4 and 6 and the raw line format only.
The director's tools (judge_ka.py, recount.py, ka_common.py) were not read.

Usage: recount_sub2.py <vcp.txt.gz> [--dev]
"""
import gzip
import hashlib
import math
import statistics
import sys
from collections import defaultdict

RHO = 50.0 / 144.0          # clock per tick (2.3)
TICK_NS = 1e9 / 144e6       # 6.944 ns (2.1)
LIMIT = 2.5                 # clock (3, 4.5)


def s8(b):
    return b - 256 if b >= 128 else b


def in_range(T, S):
    """2.1: T 128..256, S max(48,T-170)..min(T-16,185), minus T/2-4 .. T/2+10 (inclusive).

    The inclusive reading with real-valued T/2 is the only one of the tried variants
    that reproduces the registered count 12,489 (see count_settings())."""
    if not (128 <= T <= 256):
        return False
    if not (max(48, T - 170) <= S <= min(T - 16, 185)):
        return False
    if T / 2 - 4 <= S <= T / 2 + 10:
        return False
    return True


def count_settings():
    return sum(1 for T in range(128, 257) for S in range(48, 186) if in_range(T, S))


def parse_chip(hexs):
    b = bytes.fromhex(hexs)
    # 10 bytes: [0] ?, [1:7] 48-round table, [7] lo (int8), [8] hi (int8), [9] ?
    # layout inferred from data (registration names only "lo, hi, 48 round table")
    return dict(table=b[1:7].hex(), lo=s8(b[7]), hi=s8(b[8]), b0=b[0], b9=s8(b[9]))


def ols_slope(xs, ys):
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return sxy / sxx


def parse(path):
    ev = []      # (lineno, kind, payload)
    with gzip.open(path, 'rt') as f:
        for n, line in enumerate(f, 1):
            w = line.split()
            if not w:
                continue
            if w[0] == '#':
                if len(w) >= 4 and w[2] == 'send':
                    ev.append((n, 'send', w[3]))
                elif len(w) >= 4 and w[2] == 'PC':
                    if w[3] == 'CONST':
                        ev.append((n, 'CONST', (float(w[5]), float(w[7]))))
                    elif w[3] == 'GUESS':
                        ev.append((n, 'GUESS', (int(w[4]), float(w[6]), float(w[8]))))
                    else:
                        ev.append((n, 'PC', ' '.join(w[3:])))
                continue
            if w[0] != 'KA':
                ev.append((n, 'OTHER', line.strip()))
                continue
            if w[1] == 'ID':
                d = dict(zip(w[2::2], w[3::2]))
                ev.append((n, 'ID', d))
            elif w[1] == 'SPEED':
                ev.append((n, 'SPEED', int(w[2])))
            elif w[1] == 'EDGE':
                ev.append((n, 'EDGE', line.strip()))
            else:
                i = int(w[1])
                k = w[2]
                if k == 'SET':
                    ev.append((n, 'SET', (i, int(w[3]), int(w[4]))))
                elif k == 'CHIP':
                    ev.append((n, 'CHIP', (i, w[3], w[5], int(w[7]))))
                elif k == 'SEAL':
                    ev.append((n, 'SEAL', (i, w[3])))
                elif k == 'ENV':
                    ev.append((n, 'ENV', (i, w[3], int(w[5]), int(w[6]))))
                else:
                    ev.append((n, 'OTHER', line.strip()))
    return ev


def main():
    path = sys.argv[1]
    dev = '--dev' in sys.argv
    ev = parse(path)
    out = []
    P = out.append

    ids = [p for _, k, p in ev if k == 'ID']
    speeds = [p for _, k, p in ev if k == 'SPEED']
    consts = [(n, p) for n, k, p in ev if k == 'CONST']
    others = [p for _, k, p in ev if k == 'OTHER']
    P(f'ID lines={len(ids)} {ids} SPEED changes={len(speeds)} OTHER lines={len(others)}')
    P(f'registered setting count check: {count_settings()} (registration says 12,489)')

    # trials by index, keeping line numbers for ordering
    tr = defaultdict(dict)
    speed_now = int(ids[0].get('SCKSPEED', -1)) if ids else -1
    first_seal_line = None
    for n, k, p in ev:
        if k == 'SPEED':
            speed_now = p
        elif k == 'SET':
            tr[p[0]].update(kind='open', T=p[1], S=p[2], set_line=n, speed=speed_now)
        elif k == 'CHIP':
            c = parse_chip(p[1])
            c.update(host=p[2], err=p[3], chip_line=n)
            tr[p[0]].update(c)
        elif k == 'SEAL':
            tr[p[0]].update(kind='hidden', seal=p[1], seal_line=n)
            first_seal_line = first_seal_line or n
        elif k == 'GUESS':
            tr[p[0]].update(gT=p[1], gS=p[2], guess_line=n)
        elif k == 'ENV':
            tr[p[0]].update(env=p[1], uT=p[2], uS=p[3], env_line=n)

    opens = [t for i, t in sorted(tr.items()) if t.get('kind') == 'open']
    hidden = [(i, t) for i, t in sorted(tr.items()) if t.get('kind') == 'hidden']
    first64 = opens[:64]
    P(f'open trials={len(opens)} hidden trials={len(hidden)}')

    # 2.3 / 4.3 constants from the 64 open settings
    o_err = sum(1 for t in first64 if t.get('err') != 0 or 'lo' not in t)
    o_tab = sum(1 for t in first64 if t.get('table') != t.get('host'))
    clo_raw = statistics.fmean(t['lo'] - RHO * (t['S'] - t['T']) for t in first64)
    chi_raw = statistics.fmean(t['hi'] - RHO * t['S'] for t in first64)
    Tset = sorted({t['T'] for t in first64})
    o_rng = sum(1 for t in first64 if not in_range(t['T'], t['S']))
    rec = consts[0][1] if consts else None
    P(f'open64: T values={Tset} ({len(Tset)}), per-T counts={sorted(set(sum(1 for t in first64 if t["T"]==T) for T in Tset))}, '
      f'out-of-2.1-range={o_rng}, ERR!=0={o_err}, table mismatch={o_tab}')
    P(f'constants recomputed c_lo={clo_raw:.4f} c_hi={chi_raw:.4f} -> {round(clo_raw,2):.2f} {round(chi_raw,2):.2f}; '
      f'recorded={rec}; match={rec is not None and abs(round(clo_raw,2)-rec[0])<1e-9 and abs(round(chi_raw,2)-rec[1])<1e-9}; '
      f'CONST line {consts[0][0] if consts else None} before first SEAL line {first_seal_line}: '
      f'{bool(consts) and (first_seal_line is None or consts[0][0] < first_seal_line)}')
    c_lo, c_hi = rec if rec else (round(clo_raw, 2), round(chi_raw, 2))

    if dev:
        dev_report(opens, first64, c_lo, c_hi, P)
        print('\n'.join(out))
        return

    # 4: hidden trials
    n_sent_H = sum(1 for _, k, p in ev if k == 'send' and p == 'H')
    complete, unread = [], []
    bad_order, bad_seal, bad_table, bad_guess, out_rng_used, out_rng_env = [], [], [], [], [], []
    for i, t in hidden:
        need = ('seal_line', 'chip_line', 'guess_line', 'env_line')
        if not all(k in t for k in need) or t.get('err') != 0:
            unread.append(i)
            continue
        complete.append((i, t))
        if not (t['seal_line'] < t['chip_line'] < t['guess_line'] < t['env_line']):
            bad_order.append(i)
        env = bytes.fromhex(t['env'])
        if len(env) != 16 or hashlib.sha256(env).hexdigest() != t['seal'].lower():
            bad_seal.append(i)
        t['eT'] = int.from_bytes(env[12:14], 'big')
        t['eS'] = int.from_bytes(env[14:16], 'big')
        if t['table'] != t['host']:
            bad_table.append(i)
        gS = (t['hi'] - c_hi) / RHO
        gT = gS - (t['lo'] - c_lo) / RHO
        if abs(round(gS, 1) - t['gS']) > 0.051 or abs(round(gT, 1) - t['gT']) > 0.051:
            bad_guess.append(i)
        if not in_range(t['uT'], t['uS']):
            out_rng_used.append(i)
        if not in_range(t['eT'], t['eS']):
            out_rng_env.append(i)

    trues = [(i, t) for i, t in complete if (t['eT'], t['eS']) == (t['uT'], t['uS'])]
    fakes = [(i, t) for i, t in complete if (t['eT'], t['eS']) != (t['uT'], t['uS'])]

    def resid(t, T, S):
        return t['lo'] - (RHO * (S - T) + c_lo), t['hi'] - (RHO * S + c_hi)

    ok_true, miss_true, det_fake, undet_fake = [], [], [], []
    for i, t in trues:
        dl, dh = resid(t, t['eT'], t['eS'])
        t['dl'], t['dh'] = dl, dh
        (ok_true if abs(dl) <= LIMIT and abs(dh) <= LIMIT else miss_true).append(i)
    fake_dS, fake_dT, fake_minres = [], [], []
    for i, t in fakes:
        dl, dh = resid(t, t['eT'], t['eS'])
        fake_minres.append(max(abs(dl), abs(dh)))
        fake_dS.append(abs(t['eS'] - t['uS']))
        fake_dT.append(abs(t['eT'] - t['uT']))
        (undet_fake if abs(dl) <= LIMIT and abs(dh) <= LIMIT else det_fake).append(i)

    # boundary sensitivity: any true residual exactly at 2.5?
    at_edge = sum(1 for _, t in trues if abs(abs(t['dl']) - LIMIT) < 1e-9 or abs(abs(t['dh']) - LIMIT) < 1e-9)

    # 6: read-instant error  S_est = (hi - c_hi)/RHO  (tick) -> ns
    def s_err_ns(t, S):
        return ((t['hi'] - c_hi) / RHO - S) * TICK_NS
    e_true = [s_err_ns(t, t['eS']) for _, t in trues]
    e_all_used = [s_err_ns(t, t['uS']) for _, t in complete]
    e_true_exact = [((t['hi'] - chi_raw) / RHO - t['eS']) * TICK_NS for _, t in trues]

    # 4.7 slopes, normalised by RHO (1 = one-to-one)
    def slopes(rows, key):
        Ts = [t[key + 'T'] for _, t in rows]
        Ss = [t[key + 'S'] for _, t in rows]
        sh = ols_slope([RHO * s for s in Ss], [t['hi'] for _, t in rows])
        sl = ols_slope([RHO * (s - T) for s, T in zip(Ss, Ts)], [t['lo'] for _, t in rows])
        return sh, sl
    sh_u, sl_u = slopes(complete, 'u')
    sh_t, sl_t = slopes(trues, 'e')
    sh_e, sl_e = slopes(complete, 'e')

    dls = [t['dl'] for _, t in trues]
    dhs = [t['dh'] for _, t in trues]
    distinct = len({(t['uT'], t['uS']) for _, t in complete})
    distinct_env = len({(t['eT'], t['eS']) for _, t in complete})
    unread_frac = len(unread) / max(1, len(hidden))

    P(f'hidden: sent H={n_sent_H} SEAL={len(hidden)} complete={len(complete)} unread={len(unread)} ({unread_frac*100:.3f} %)')
    P(f'4.4 checks: seal mismatch={len(bad_seal)} order bad={len(bad_order)} table mismatch={len(bad_table)} '
      f'guess mismatch={len(bad_guess)} USED out of 2.1 range={len(out_rng_used)} ENV out of range={len(out_rng_env)}')
    P(f'true envelopes={len(trues)} fakes={len(fakes)} (1/16 of complete = {len(complete)/16:.0f})')
    P(f'fake separation: |dS| min={min(fake_dS) if fake_dS else None} max={max(fake_dS) if fake_dS else None}; '
      f'fakes with T changed={sum(1 for d in fake_dT if d)}; smallest max-end residual of a fake={min(fake_minres) if fake_minres else None:.2f} clock')
    P(f'4.5: true within 2.5 = {len(ok_true)}/{len(trues)} (misses {miss_true[:20]}); '
      f'fakes detected = {len(det_fake)}/{len(fakes)} (undetected {undet_fake[:20]}); residual exactly at 2.5: {at_edge}')
    P(f'true residuals: |dlo| max={max(map(abs,dls)):.3f} |dhi| max={max(map(abs,dhs)):.3f} '
      f'mean dlo={statistics.fmean(dls):+.3f} mean dhi={statistics.fmean(dhs):+.3f} sd dlo={statistics.pstdev(dls):.3f} sd dhi={statistics.pstdev(dhs):.3f} clock; '
      f'>1.5: lo {sum(abs(x)>1.5 for x in dls)} hi {sum(abs(x)>1.5 for x in dhs)}; >2.0: lo {sum(abs(x)>2 for x in dls)} hi {sum(abs(x)>2 for x in dhs)}')
    P(f'6 read-instant error (true envelopes, recorded c_hi): mean|e|={statistics.fmean(map(abs,e_true)):.2f} ns '
      f'max|e|={max(map(abs,e_true)):.2f} ns, signed mean={statistics.fmean(e_true):+.2f} ns, signed min={min(e_true):+.2f} max={max(e_true):+.2f}, rms={math.sqrt(statistics.fmean(e*e for e in e_true)):.2f}')
    P(f'   variants: all complete vs USED S mean|e|={statistics.fmean(map(abs,e_all_used)):.2f} max|e|={max(map(abs,e_all_used)):.2f}; '
      f'true with unrounded c_hi mean|e|={statistics.fmean(map(abs,e_true_exact)):.2f} max|e|={max(map(abs,e_true_exact)):.2f}')
    P(f'4.7 slopes (hi vs S, lo vs S-T; /RHO): USED all complete {sh_u:.5f} {sl_u:.5f}; ENV true only {sh_t:.5f} {sl_t:.5f}; '
      f'ENV all complete (fakes included) {sh_e:.5f} {sl_e:.5f}')
    P(f'distinct settings used={distinct}, distinct envelope settings={distinct_env}')
    P(f'chip byte0 values={sorted({t["b0"] for _, t in complete})}')

    c1 = len(complete) >= 5000 and len(fakes) >= 156
    c2 = bool(ids) and ids[0].get('CLK') == 'HSE24' and ids[0].get('SCKSPEED') == '3' and not speeds and len(ids) == 1
    c3 = (o_err == 0 and o_tab == 0 and rec is not None and abs(round(clo_raw, 2) - rec[0]) < 1e-9
          and abs(round(chi_raw, 2) - rec[1]) < 1e-9 and consts[0][0] < first_seal_line)
    c4 = not (bad_seal or bad_order or bad_table or bad_guess or out_rng_used)
    c5 = not miss_true and not undet_fake
    c6 = unread_frac <= 0.001
    c7 = abs(sh_u - 1) <= 0.01 and abs(sl_u - 1) <= 0.01
    P(f'criteria 1..7 = {c1} {c2} {c3*1==1} {c4} {c5} {c6} {c7}  (3: open-list identity vs registered list NOT checked, list not in the text)')
    verdict = 'AGREES' if all([c1, c2, c3, c4, c5, c6, c7]) else ('TOO_FEW' if not c1 and all([c2, c3, c4, c5, c6, c7]) else 'DIFFERS')
    print('\n'.join(out))
    print(f'SUMMARY recount_sub2 {verdict}: true {len(ok_true)}/{len(trues)}, fakes detected {len(det_fake)}/{len(fakes)}, '
          f'complete {len(complete)}/{len(hidden)}, seal_bad {len(bad_seal)}, read-instant |err| mean {statistics.fmean(map(abs,e_true)):.1f} ns '
          f'max {max(map(abs,e_true)):.1f} ns, slopes hi {sh_u:.5f} lo {sl_u:.5f}, const {c_lo} {c_hi}')


def dev_report(opens, first64, c_lo, c_hi, P):
    rest = opens[64:]
    P(f'dev: all open trials={len(opens)}, after first 64={len(rest)}')
    tab_bad = sum(1 for t in opens if t.get('table') != t.get('host'))
    errs = sum(1 for t in opens if t.get('err') != 0)
    P(f'dev: table mismatch={tab_bad}/{len(opens)} ERR!=0={errs}')
    by_speed = defaultdict(list)
    for t in opens:
        t['dl'] = t['lo'] - (RHO * (t['S'] - t['T']) + c_lo)
        t['dh'] = t['hi'] - (RHO * t['S'] + c_hi)
        t['zone'] = not in_range(t['T'], t['S'])
        t['rel'] = t['S'] - t['T'] / 2
        by_speed[t['speed']].append(t)
    for label, rows in (('all', opens), ('after64', rest)):
        if not rows:
            continue
        dls = [t['dl'] for t in rows]
        dhs = [t['dh'] for t in rows]
        m = [max(abs(t['dl']), abs(t['dh'])) for t in rows]
        inz = [t for t in rows if t['zone']]
        outz = [t for t in rows if not t['zone']]
        sh = ols_slope([RHO * t['S'] for t in rows], [t['hi'] for t in rows])
        sl = ols_slope([RHO * (t['S'] - t['T']) for t in rows], [t['lo'] for t in rows])
        P(f'dev[{label}] n={len(rows)} max|dlo|={max(map(abs,dls)):.2f} max|dhi|={max(map(abs,dhs)):.2f} '
          f'within1.5={sum(x<=1.5 for x in m)} >1.5={sum(x>1.5 for x in m)} >2.0={sum(x>2 for x in m)} >2.5={sum(x>2.5 for x in m)}; '
          f'slopes hi {sh:.5f} lo {sl:.5f}; sd dlo {statistics.pstdev(dls):.3f} dhi {statistics.pstdev(dhs):.3f} both {statistics.pstdev(dls+dhs):.3f}')
        P(f'   in 2.1 excluded zone/out-of-range n={len(inz)}, of them >1.5={sum(max(abs(t["dl"]),abs(t["dh"]))>1.5 for t in inz)}; '
          f'outside zone n={len(outz)} >1.5={sum(max(abs(t["dl"]),abs(t["dh"]))>1.5 for t in outz)}')
        big = sorted(rows, key=lambda t: -max(abs(t['dl']), abs(t['dh'])))[:6]
        P('   largest: ' + ', '.join(f"T{t['T']} S{t['S']} rel{t['rel']:+.1f} dlo{t['dl']:+.2f} dhi{t['dh']:+.2f}" for t in big))
        over = [t for t in rows if max(abs(t['dl']), abs(t['dh'])) > 1.5]
        if over:
            P(f'   >1.5 set: only-hi={sum(abs(t["dl"])<=1.5 for t in over)}, rel range {min(t["rel"] for t in over):+.1f}..{max(t["rel"] for t in over):+.1f}, max dhi {max(t["dh"] for t in over):+.2f}')
        # constants refit on these rows (to compare with 8.3's -0.56 / -5.93)
        P(f'   constants refit on these rows: c_lo={statistics.fmean(t["lo"]-RHO*(t["S"]-t["T"]) for t in rows):.3f} '
          f'c_hi={statistics.fmean(t["hi"]-RHO*t["S"] for t in rows):.3f}')
    if len(by_speed) > 1:
        for sp, rows in sorted(by_speed.items()):
            rows = [t for t in rows if t not in first64]
            bins = defaultdict(list)
            for t in rows:
                bins[round(t['rel'])].append(t['dh'])
            bm = {k: statistics.fmean(v) for k, v in bins.items() if len(v) >= 3}
            kmax = max(bm, key=bm.get)
            far = [t['dh'] for t in rows if t['rel'] < -4 or t['rel'] > 10]
            ref = statistics.fmean(far) if far else 0.0
            P(f'dev2 speed {sp}: rel range {min(t["rel"] for t in rows):+.1f}..{max(t["rel"] for t in rows):+.1f}, n outside 2.1 zone={len(far)}')
            P(f'dev2 speed {sp}: n={len(rows)} max bin mean dhi={bm[kmax]:+.2f} at S-T/2={kmax:+d} tick; '
              f'baseline mean dhi far from rise={ref:+.2f}; excess={bm[kmax]-ref:+.2f}; '
              f'first bin with mean dhi>baseline+0.5: {min([k for k in bm if bm[k]>ref+0.5], default=None)}; '
              f'mean dlo={statistics.fmean(t["dl"] for t in rows):+.2f}')


if __name__ == '__main__':
    main()
