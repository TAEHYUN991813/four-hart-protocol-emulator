# 1 단계(호스트가 고정 offset 으로 직접 잰 창)의 결과 폴더에서 2 단계 판정기 judge_auto2.py 의 예측 파일을 손을 대지 않고 만드는 도구 (K3b v4)
"""usage: make_prediction.py <run_sweep dir> <out.json> | --selftest
lo, hi = the window of sweep_judge_k3b.py (the run of offsets around 0 with 48 of 48 reads right);
offset = floor((lo + hi) / 2) and the coarse run are the rule of spi_device_pel_auto2.pe;
the tolerances (1 clock, 1 coarse step) are those of prediction_k3b_20261123.json.
Refuses (exit 1, no file) a missing rate, an unreadable offset, a gap or an end on the edge of the swept range."""
import glob, json, os, re, sys
from sweep_judge_k3b import rounds, window


def entry(hz, lo, hi):
    return {"sck_hz": hz, "coarse_lo_k": -(-lo // 4) + 16, "coarse_hi_k": hi // 4 + 16, "tol_k": 1,
            "lo": lo, "hi": hi, "offset": (lo + hi) // 2, "tol_clk": 1}


def make(d):
    out = {}
    for br, hz in ((6, 1125000), (7, 562500)):
        res = {}
        for f in glob.glob(os.path.join(d, "br%d_off_*.txt" % br)):
            res[int(re.search(r"_off_(-?\d+)\.txt$", f).group(1))] = rounds(open(f, errors="replace").read(), br)
        if not res or None in res.values():
            raise SystemExit("PREDICTION_REFUSED BR%d not measured or not readable" % br)
        lo, hi, note = window(res)
        if lo is None or note:
            raise SystemExit("PREDICTION_REFUSED BR%d %s" % (br, note))
        out[str(br)] = entry(hz, lo, hi)
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:   # the rule must give the frozen 2026-11-23 prediction from its own lo and hi
        old = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "prediction_k3b_20261123.json")))
        ok = all(entry(p["sck_hz"], p["lo"], p["hi"]) == {k: v for k, v in p.items() if not k.startswith("g6")} for p in (old["6"], old["7"]))
        print("PREDICTION_SELFTEST %s" % ("PASS" if ok else "FAIL"))
        sys.exit(0 if ok else 1)
    r = make(sys.argv[1])
    open(sys.argv[2], "w").write(json.dumps(r, indent=1) + "\n")
    print("PREDICTION " + " ".join("BR%s lo %+d hi %+d offset %+d" % (b, r[b]["lo"], r[b]["hi"], r[b]["offset"]) for b in ("6", "7")))
