#!/usr/bin/env python3
# 네 hart 동시 실행 보드 기록을 시뮬 예측과 capture entry 단위로 대조하고 신호 판독, 단독 실행과의 모양, 대조군, 반복을 판정하는 도구
"""usage: python3 judge_four.py [--min-repeat N] <board log> [<prediction.json> [<images.json>]]

The log is what four_board.py wrote; the prediction is prediction_four_20261123.json, made
by test/test_four_board.py on the RTL before the board run; images.json is the file both
ran. Defaults: the two files next to this script; --min-repeat 100.

The board agrees when
  (a) the log names the SHA-256 of images.json, and the prediction was made from the same
      images (its images_sha256);
  (b) the log has at least --min-repeat complete repetitions, each with every run of
      images.json, and ends with its DONE line;
  (c) in every repetition every run equals the prediction: all capture entries (pins and
      dt), the entry count, the capture state, the late flags of the four harts (STATUS and
      STATUS2 byte 3, bits 7 and 3) and the eight SPI bytes the chip stored;
  (d) four_decode.check passes on every repetition: the SPI, UART, WS2812 and DShot signals
      decode to the bytes and values sent, each protocol has the same edges in the joint run
      as alone, the nop control moves the DShot edges only, the repeated run is the same.
The judgement uses only what the host read through the chip's host interface (the capture
memory and STATUS): the chip's own capture is the instrument, not a device outside it.
Prints one line per check and 'FOUR_JUDGE AGREES' or 'FOUR_JUDGE DIFFERS'.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import four_decode  # noqa: E402

FIELDS = ("cap_count",)


def late(st):
    return st[3] & 0x88


def compare(res, pre):
    """Differences of one board run from its prediction, as text lines."""
    why = []
    if res["entries"] != pre["entries"]:
        n = min(len(res["entries"]), len(pre["entries"]))
        i = next((k for k in range(n) if res["entries"][k] != pre["entries"][k]), n)
        why.append("entries differ from entry %d (board %s, predicted %s; %d and %d entries)"
                   % (i, res["entries"][i] if i < len(res["entries"]) else None,
                      pre["entries"][i] if i < len(pre["entries"]) else None,
                      len(res["entries"]), len(pre["entries"])))
    if res["cap_count"] != pre["cap_count"]:
        why.append("capture count %d, predicted %d" % (res["cap_count"], pre["cap_count"]))
    if res["status0"][0] & 3 != pre["status0"][0] & 3:
        why.append("capture state %d, predicted %d" % (res["status0"][0] & 3, pre["status0"][0] & 3))
    for k, name in (("status0", "core 0"), ("status1", "core 1")):
        if late(res[k]) != late(pre[k]):
            why.append("late flags of %s %#x, predicted %#x" % (name, late(res[k]), late(pre[k])))
    if res["spi_rx"] != pre["spi_rx"]:
        why.append("SPI bytes stored %s, predicted %s" % (res["spi_rx"], pre["spi_rx"]))
    return why


def main(argv):
    min_rep = 100
    args = list(argv)
    if args[:1] == ["--min-repeat"]:
        if len(args) < 2 or not args[1].isdigit():
            print(__doc__)
            return 2
        min_rep = int(args[1])
        args = args[2:]
    if not 1 <= len(args) <= 3 or any(x.startswith("--") for x in args):
        print(__doc__)
        return 2
    log = args[0]
    pred_p = args[1] if len(args) > 1 else os.path.join(HERE, "prediction_four_20261123.json")
    img_p = args[2] if len(args) > 2 else os.path.join(HERE, "images.json")
    with open(img_p, "rb") as f:
        raw = f.read()
    imgs = json.loads(raw.decode())
    img_sha = hashlib.sha256(raw).hexdigest()
    with open(pred_p) as f:
        pred = json.load(f)
    head, results, done = None, [], None
    with open(log) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith("FOUR_BOARD DONE"):
                done = line
            elif head is None:
                head = json.loads(line)
            else:
                results.append(json.loads(line))
    ok = True

    def say(good, text):
        nonlocal ok
        ok &= bool(good)
        print(("ok    " if good else "WRONG ") + text)

    say(head is not None and head.get("images_sha256") == img_sha and pred.get("images_sha256") == img_sha,
        "images.json %s: log %s, prediction %s" % (img_sha[:16], (head or {}).get("images_sha256", "-")[:16],
                                                    pred.get("images_sha256", "-")[:16]))
    names = [r["name"] for r in imgs["runs"]]
    reps = {}
    for r in results:
        reps.setdefault(r["rep"], {})[r["run"]] = r
    full = [k for k in sorted(reps) if sorted(reps[k]) == sorted(names)]
    say(len(full) >= min_rep and len(full) == len(reps) and done is not None,
        "%d complete repetitions of %d runs (at least %d), DONE line %s"
        % (len(full), len(names), min_rep, "present" if done else "MISSING"))
    bad_rep = 0
    first_bad = None
    for k in full:
        why_all = []
        for name in names:
            why = compare(reps[k][name], pred["results"][name])
            why_all += ["%s: %s" % (name, w) for w in why]
        rep = four_decode.check(imgs, reps[k])
        if not rep["ok"]:
            why_all += [l for l in rep["lines"] if l.startswith("WRONG")]
        if why_all:
            bad_rep += 1
            if first_bad is None:
                first_bad = (k, why_all)
    say(bad_rep == 0, "%d of %d repetitions equal to the prediction entry for entry and pass the decoding checks"
        % (len(full) - bad_rep, len(full)))
    if first_bad:
        print("      first differing repetition %d:" % first_bad[0])
        for w in first_bad[1][:12]:
            print("        " + w)
    if full:
        for l in four_decode.check(imgs, reps[full[0]])["lines"]:
            print("      rep %d: %s" % (full[0], l))
    print("FOUR_JUDGE", "AGREES" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
