#!/usr/bin/env python3
# sigrok 목록의 영문 README(첫 문단의 수 하나와 60 행 표)를 rows.tsv, judge_all 결과 json, 행 노트에서 만드는 스크립트: 예측은 결과처럼 쓰지 않음
"""usage: python3 make_readme.py [RESULT_judge_all*.json ...] > README.md
A new row counts only with verdict PASS from judge_all.py (clean copy); a new row without it is "not done yet".
An existing row counts as "read by sigrok" on its earlier record (replay R, sigrok_judge S); EXISTING_rows.md, if present,
says which of the five conditions each one has on record."""
import glob, json, os, re, sys
S = os.path.dirname(os.path.abspath(__file__))
rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(S, "rows.tsv")) if not l.startswith("#")]
plan_pred = {}
for l in open(os.path.join(S, "PLAN_sigrok_list.md"), encoding="utf8"):
    m = re.match(r"\| (\d+) \| ([a-z0-9_]+) \|", l)
    if m: plan_pred[m.group(2)] = l
res = {}
for p in (sys.argv[1:] or sorted(glob.glob(os.path.join(S, "RESULT_judge_all*.json")))):
    for k, v in json.load(open(p))["rows"].items():
        if v.get("verdict") in ("PASS", "FAIL"): res[k] = v
REPLAY = {}
for l in open(os.path.join(S, "replay_expect_decoders.tsv")):
    job, fw, dec = l.rstrip("\n").split("\t")
    REPLAY.setdefault(dec, []).append(fw)
SPEED = {"규격": "spec", "느리게": "slower", "시간축을 줄여": "time base shortened"}
SPEED_EN = {"ac97": "slower (BIT_CLK 1 MHz; spec 12.288 MHz)", "am230x": "spec", "aud": "slower (AUDCK 893 kHz)", "avr_pdi": "spec (PDI_CLK 1.04 MHz)",
    "dcf77": "time base shortened x25000 (1 s = 40 us)", "dsi": "the decoder's bit time (1666.7 us)", "em4100": "spec", "em4305": "spec",
    "flexray": "slower (2.5 Mbit/s; spec 10)", "iec": "spec", "lpc": "slower (LCLK 781 kHz; spec 33 MHz)", "maple_bus": "slower (1.19 Mbit/s; spec 2)",
    "miller": "spec", "sda2506": "slower (CLK 100 kHz)", "seven_segment": "spec", "signature": "spec", "st7735": "slower (SCL 6.25 MHz, inside spec timing)",
    "stepper_motor": "spec", "swim": "spec (low-speed bit 2.76 us)", "t55xx": "spec", "tdm_audio": "slower (BCK 1.5625 MHz; spec 12.288)", "tlc5620": "spec"}
WHY_EN = {"lpc": "sigrok's lpc decoder (0.5.3) takes the clock after LFRAME# rises as START; LPC 1.1 says START is the last clock with LFRAME# low. "
                 "It reads a hand-made waveform of the standard the same way. The firmware follows the standard.",
    "ac97": "predicted not possible; works when slower, not at 12.288 MHz", "em4305": "predicted maybe; works",
    "swim": "decoded through srzip: sigrok-cli 0.7.2 gives a VCD's samplerate too late for this decoder", "sda2506": "written from the decoder source (datasheet not reachable)",
    "dsi": "written from the decoder source", "dcf77": "the decoder is given the shortened time base as its samplerate"}
def speed(v, row=None):
    if row in SPEED_EN: return SPEED_EN[row]
    s = (v or {}).get("speed") or ""
    for k, e in SPEED.items():
        if s.startswith(k): return e + s[len(k):].replace("(", " (").replace("  ", " ")
    return s or "-"
def note_reason(row):
    p = os.path.join(S, "notes", row + ".md")
    return "see [notes](notes/%s.md)" % row if os.path.exists(p) else ""
new_pass = [r[0] for r in rows if r[1] == "new" and res.get(r[0], {}).get("verdict") == "PASS"]
new_fail = [r[0] for r in rows if r[1] == "new" and res.get(r[0], {}).get("verdict") == "FAIL"]
iec = res.get("iec", {}).get("verdict")
EXISTING_NO = {"ook": "the chip only receives in this firmware (condition 1 not met); see EXISTING_rows.md",
               "pwm": "sigrok decoded nothing from the simulation record (GATE expect 101_servo, empty); see EXISTING_rows.md"}
ALL5 = {"can", "cec", "dmx512", "i2c", "microwire", "onewire_link", "spi", "swd", "uart"}
# controls for the other 18 existing rows (PLAN_controls18.md, ctl18_table.py)
CTL = {l.split("\t")[0]: l.rstrip("\n").split("\t") for l in open(os.path.join(S, "ctl18_summary.tsv")) if not l.startswith("#")} if os.path.exists(os.path.join(S, "ctl18_summary.tsv")) else {}
ALL5 |= {k for k, v in CTL.items() if v[4] == "yes"}
def ctl_note(row):
    v = CTL[row]; lack = []
    if v[2] not in ("DETECTED", "on record"): lack.append("flipped record %s" % v[2].replace("_", " ").lower())
    if v[3] not in ("CAUGHT", "on record"): lack.append("planted bug %s" % v[3].replace("_", " ").lower())
    return "controls added: " + ("; ".join(lack) if lack else "all five now") + "; see [CONTROLS18_RESULT.md](CONTROLS18_RESULT.md)"
existing = [r[0] for r in rows if r[1] == "existing" and r[0] not in EXISTING_NO]
n_read = len(new_pass) + len(existing) + (1 if iec == "PASS" else 0)
out = []
out.append("# The chip against every line-level decoder of sigrok\n")
out.append(("**%d of the 60 sigrok decoders that read wires directly decode the chip's own pins as the protocol.** "
            "The list is not ours: it is every decoder of libsigrokdecode4 0.5.3 whose input is `logic` (60 of 111; the other 51 decode "
            "the output of another decoder). %d of the %d (firmware written for this check, and iec on the repository's cbm_iec firmware) were judged here from a clean copy of "
            "the repository (the test passes, sigrok-cli 0.7.2 decodes exactly what the test expected, a record with one bit flipped decodes "
            "differently, a planted firmware bug is caught); %d rest on earlier records (the FPGA replay or `tools/sigrok_judge.py`; " + str(len(ALL5)) + " of them also have a flipped-record control and a planted-bug control: 9 earlier, " + str(len(ALL5) - 9) + " added by CONTROLS18_RESULT.md). "
            "%d cannot be done with 8 pins, %d are measuring tools rather than protocols, and %d are not counted: " + ", ".join("`%s`" % r[0] for r in rows if (r[1] == "existing" and r[0] in EXISTING_NO) or (r[1] in ("new", "existing_nojudge") and res.get(r[0], {}).get("verdict") != "PASS")) + ".\n")
           % (n_read, len(new_pass) + (1 if iec == "PASS" else 0), n_read, len(existing), sum(r[1] == "pins" for r in rows), sum(r[1] == "tool" for r in rows),
              60 - n_read - sum(r[1] in ("pins", "tool") for r in rows)))
out.append("The firmware and tests of the new rows were written by the same session (an AI agent); the only outside judge is sigrok. "
           "The plan, the list and a prediction for every row were time-stamped before the new firmware was written: "
           "[PLAN_sigrok_list.md](PLAN_sigrok_list.md) ([in English](PLAN_sigrok_list.en.md)), [SHA256SUMS_plan.txt](SHA256SUMS_plan.txt) with its OpenTimestamps proof.\n")
out.append("| # | Decoder | Firmware | Speed | Result | Why not, or what to know |")
out.append("|---|---|---|---|---|---|")
for i, (row, cls, basis) in enumerate(rows, 1):
    v = res.get(row)
    if cls == "new" or (cls == "existing_nojudge"):
        fw = "[fw/%s.pe](fw/%s.pe)" % (row, row) if os.path.exists(os.path.join(S, "fw", row + ".pe")) else "-"
        if v and v["verdict"] == "PASS": r = "read by sigrok (judged here)"
        elif v: r = "not counted: " + ("the test does not pass" if not v["main"]["ok"] else "sigrok reads it differently" if " AGREES " not in v["sigrok"] + " " else "planted bug not caught")
        else: r = "not done yet"
        out.append("| %d | `%s` | %s | %s | %s | %s |" % (i, row, fw, speed(v, row) if v else "-", r, "; ".join(x for x in (WHY_EN.get(row, ""), note_reason(row)) if x)))
    elif cls == "existing" and row in EXISTING_NO:
        out.append("| %d | `%s` | %s | earlier record | **not counted** | %s |" % (i, row, ", ".join(sorted(set(REPLAY.get(row, [])))[:3]) or "-", EXISTING_NO[row]))
    elif cls == "existing":
        fws = sorted(set(REPLAY.get(row, [])))[:3]
        fw = ", ".join("[%s](../../firmware/%s)" % (f, f) for f in fws) or "see [tools/sigrok_judge.py](../../tools/sigrok_judge.py)"
        out.append("| %d | `%s` | %s | earlier record | read by sigrok (%s) | %s |" % (i, row, fw, {"R": "FPGA replay", "S": "sigrok_judge", "R,S": "FPGA replay and sigrok_judge"}[basis],
                                                                                    (ctl_note(row) if row in CTL else "all five conditions on record" if row in ALL5 else "a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md)") if os.path.exists(os.path.join(S, "EXISTING_rows.md")) else ""))
    elif cls == "tool":
        out.append("| %d | `%s` | %s | - | measuring tool, not a protocol | %s |" % (i, row, ", ".join(sorted(set(REPLAY.get(row, [])))) or "-", "used as a check in the replay" if basis == "R" else ""))
    elif cls == "pins":
        out.append("| %d | `%s` | - | - | cannot be done | needs more than 8 pins |" % (i, row))
out.append("\nPredictions that came out differently are listed in [RESULT_sigrok_list.md](RESULT_sigrok_list.md); the notes of each new row say how it was made.")
print("\n".join(out))
