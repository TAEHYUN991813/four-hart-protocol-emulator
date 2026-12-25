# 정답을 아는 시험(SCK 상승 근처 자리 판)의 판정 도구: 원문(vcp.txt.gz)만 처음부터 다시 읽어 상수, 봉투의 해시, 칩의 답과 설정의 거리를 다시 계산하고 판정 한 줄을 냄
# 사용: judge_ka.py [--need 숨긴 시험 수의 하한, 기본 4995] [--tsv 시험마다의 표] <원문 gz>
import collections, gzip, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ka_common as K

args, need, tsv = sys.argv[1:], 4995, None
while args and args[0].startswith("--"):
    if args[0] == "--need": need = int(args[1])
    elif args[0] == "--tsv": tsv = open(args[1], "w")
    else: sys.exit("unknown option " + args[0])
    args = args[2:]
clk, edges, rows, const, bad = None, [], [], None, []
tr, cur, sent = {}, None, None       # 숨긴 시험: 번호 -> 기록
opened = {}
for l in gzip.open(args[0], "rt", errors="replace"):
    l = l.rstrip("\n")
    if l.startswith("# "):
        if m := K.CONST.match(l):
            if const or tr: bad.append("상수가 두 번 적혔거나 숨긴 시험 뒤에 적힘")
            const = (float(m.group(1)), float(m.group(2)))
        elif (m := K.GUESS.match(l)) and int(m.group(1)) in tr:
            t = tr[int(m.group(1))]
            if "env" in t: bad.append("추정이 봉투보다 늦음 %s" % m.group(1))
            t["guess"] = (float(m.group(2)), float(m.group(3)))
        elif " send " in l:
            sent = l.split(" send ")[1]
            if sent == "H" and const is None: bad.append("상수를 적기 전에 숨긴 시험을 시작함")
    elif m := K.ID.match(l): clk = m.group(1) if int(m.group(2)) == K.SCK_SPEED else "speed " + m.group(2)
    elif K.SPEED.match(l): bad.append("SCK 핀의 빠르기를 도중에 바꿈")
    elif m := K.EDGE.match(l): edges.append((int(m.group(1)), int(m.group(2)), *K.edge_at(m), int(m.group(5))))
    elif m := K.SET.match(l): opened[int(m.group(1))] = (int(m.group(2)), int(m.group(3)))
    elif m := K.SEAL.match(l): tr[int(m.group(1))] = {"seal": m.group(2)}
    elif m := K.CHIP.match(l):
        i = int(m.group(1)); a = K.chip_answer(m)
        if i in tr: tr[i].update(ans=a, err=int(m.group(4)))
        elif i in opened: rows.append((*opened[i], a[0], a[1], a[3] and m.group(4) == "0"))
    elif (m := K.ENV.match(l)) and int(m.group(1)) in tr:
        t = tr[int(m.group(1))]
        if "guess" not in t: bad.append("추정을 적기 전에 봉투가 열림 %s" % m.group(1))
        t["env"], t["hash"] = K.open_envelope(m, t["seal"]); t["used"] = (int(m.group(3)), int(m.group(4)))
        if not (K.outer(*t["env"]) and K.allowed(*t["used"])): bad.append("시험 %s: 정한 범위 밖의 설정 %s %s" % (m.group(1), t["env"], t["used"]))
if not rows or const is None:
    print("KA_JUDGE DIFFERS (열린 설정이나 상수 줄이 없음)"); sys.exit(1)
again = K.constants([r[:4] for r in rows])
if again != const: bad.append("다시 계산한 상수 %s 가 적힌 값 %s 과 다름" % (again, const))
if [r[:2] for r in rows] != K.open_settings() or not all(r[4] for r in rows): bad.append("열린 설정 64 개가 등록된 목록과 다르거나 읽기 오류가 있음")
if clk != "HSE24": bad.append("G474 의 클록이 수정이 아니거나 SCK 핀의 빠르기가 다름: %s" % clk)
full = {i: t for i, t in tr.items() if "used" in t and t["err"] == 0}
st, eh, el, ed, notes, rd = collections.Counter(), [], [], [], [], []
for i, t in sorted(full.items()):
    lo, hi, off, same = t["ans"]
    honest, hit = t["env"] == t["used"], K.matches(t["env"], lo, hi, const)
    e = K.errors(t["used"], lo, hi, const); el.append(e[0]); eh.append(e[1])
    ok = t["hash"] and same and hit == honest and t["guess"] == K.guess(lo, hi, const)
    st["true" if honest else "false", "ok" if ok else "bad"] += 1
    if honest: ed.append((t["guess"][0] - t["used"][0], t["guess"][1] - t["used"][1])); rd.append(K.read_error(t["used"], lo, hi, const))
    if not ok: notes.append("시험 %d: 봉투 %s 쓴 값 %s 칩 %d..%d 해시 %s 지도 같음 %s 맞음 %s" % (i, t["env"], t["used"], lo, hi, t["hash"], same, hit))
    if tsv: tsv.write("\t".join(map(str, (i, *t["env"], *t["used"], lo, hi, off, *t["guess"], "%.2f" % e[0], "%.2f" % e[1], int(honest), int(hit), int(ok)))) + "\n")
lost = len(tr) - len(full)
ns = lambda ticks: ticks * 1000 / 144
print("상수: c_lo %+.2f, c_hi %+.2f clock (열린 설정 %d 개, 그 가운데 맞음의 창 안 %d)" % (*const, len(rows), sum(K.matches(r[:2], r[2], r[3], const) for r in rows)))
for t, r, s, w, err in edges:
    print("호스트의 읽는 순간: 주기 %d tick 에서 SCK 가 오른 것을 S = %s 부터 읽음(오르는 때는 %d), 섞인 구간 %s tick, ERR %d" % (t, s, r, w, err))
sl = K.slopes([(*t["used"], *t["ans"][:2]) for t in full.values()]) if len(full) > 100 else (0, 0)
if full and abs(sl[1] - 1) > K.SLOPE_TOL: bad.append("아래 끝의 기울기가 1 에서 %.2f 넘게 벗어남: %.4f (위 끝은 재기만 함 %.4f)" % (K.SLOPE_TOL, sl[1], sl[0]))
if full:
    print("쓴 설정을 따라가는 기울기(1 이면 1 대 1): 아래 끝 %.5f (판정), 위 끝 %.5f (재기만 함)" % (sl[1], sl[0]))
    q = lambda v: "%.2f ~ %.2f, 절댓값 평균 %.2f" % (min(v), max(v), sum(map(abs, v)) / len(v))
    print("쓴 설정에서 칩의 답까지 [clock]: 아래 끝 %s; 위 끝 %s" % (q(el), q(eh)))
    hon = [e for (i, t), e in zip(sorted(full.items()), zip(el, eh)) if t["env"] == t["used"]]
    print("참인 봉투의 위 끝 [clock]: %.2f ~ %.2f, +3.5 초과 %d, +4.0 초과 %d, +%.1f 초과 %d, %.1f 미만 %d; 아래 끝 |거리| 최대 %.2f" % (
        min(b for a, b in hon), max(b for a, b in hon), sum(b > 3.5 for a, b in hon), sum(b > 4.0 for a, b in hon), K.HI_TOL[1], sum(b > K.HI_TOL[1] for a, b in hon), K.HI_TOL[0],
        sum(b < K.HI_TOL[0] for a, b in hon), max(abs(a) for a, b in hon)))
    a_, b_ = [ns(x) for x, y in rd], [ns(y) for x, y in rd]
    print("읽는 순간 오차(참인 봉투, T 를 앎) [ns]: 아래 끝으로 부호 평균 %+.1f, 절댓값 평균 %.1f, 절댓값 최대 %.1f; 위 끝으로 부호 평균 %+.1f, 절댓값 평균 %.1f, 절댓값 최대 %.1f" % (
        sum(a_) / len(a_), sum(map(abs, a_)) / len(a_), max(map(abs, a_)), sum(b_) / len(b_), sum(map(abs, b_)) / len(b_), max(map(abs, b_))))
    print("추정 오차(참인 봉투, T 도 추정, 첫 시험의 방식, 참고) [ns]: 읽는 순간 최대 %.1f, 평균 %.1f; 주기 최대 %.1f, 평균 %.1f" % (
        ns(max(abs(b) for a, b in ed)), ns(sum(abs(b) for a, b in ed) / len(ed)), ns(max(abs(a) for a, b in ed)), ns(sum(abs(a) for a, b in ed) / len(ed))))
    print("숨긴 설정: 서로 다른 값 %d 가지, 주기 %d ~ %d tick, 읽는 순간 %d ~ %d tick" % (len({t["used"] for t in full.values()}), min(t["used"][0] for t in full.values()),
          max(t["used"][0] for t in full.values()), min(t["used"][1] for t in full.values()), max(t["used"][1] for t in full.values())))
print("숨긴 시험 %d, 못 읽음 %d; 참인 봉투 %d 가운데 맞음 %d; 가짜 봉투 %d 가운데 알아챔 %d" % (len(tr), lost, st["true", "ok"] + st["true", "bad"], st["true", "ok"],
      st["false", "ok"] + st["false", "bad"], st["false", "ok"]))
for x in (notes + bad)[:30]: print("  ", x)
few = len(full) < need or st["false", "ok"] + st["false", "bad"] < need // 32
ok = not few and not bad and not notes and lost * 1000 <= len(tr)
print("KA_JUDGE", "TOO_FEW" if few and not bad and not notes else "AGREES" if ok else "DIFFERS", "true envelopes matched %d of %d, false envelopes noticed %d of %d" % (
      st["true", "ok"], st["true", "ok"] + st["true", "bad"], st["false", "ok"], st["false", "ok"] + st["false", "bad"]))
sys.exit(0 if ok else 1)
