# SD 카드 보드 시험의 목록 plan_main.tsv 와 plan_dev.tsv 를 만드는 스크립트: 줄마다 G474 이미지, 칩 이미지, 역할, 시간 한도, 단계, 견줄 truth 줄 (난수 씨는 줄 이름의 해시)
"""usage: python3 -B make_plan_sdcard.py          writes plan_main.tsv, plan_dev.tsv, plan_dev2.tsv, plan_compare.tsv, plan_compare_fast.tsv
                                              and plan_compare_dev.tsv beside this file
Columns (tab): row, image of the microcontroller, image of the chip, role, seconds, steps with ';' between them, row with the true range or -
Images of the microcontroller: truth = our program (g474/main_truth.c), 700000 1400000 2700000 = host/images/max_<n>/zephyr.bin,
nodma_<n> = host_nodma/images/nodma_<n>/zephyr.bin (the same host, but the processor moves every byte of the SPI unit itself),
paced_2700000 = host_nodma/images/paced_2700000/zephyr.bin (as 2700000, but the DMA channel that sends follows timer 6: a byte at every beat).
plan_compare.tsv: the registered program (reg) and the corrected one (new). The search runs in "fs read", so that every byte of its blocks is
printed and compared; in plan_main.tsv it runs in "fs read_test", which prints nothing. 40 sectors, because a search takes up to 29 blocks and
printing takes 0.22 s a sector. "ila:" asks for a capture of the pins during the command. plan_compare_fast.tsv: the same rows, with the bus of the
SPI unit at 170 MHz. plan_compare_dev.tsv: five rows of the first and one of the second; what it shows decides which of the two is run.
  dma     both programs with the host of the first run, at the three clocks
  nodma   the corrected program with the host without DMA, at the three clocks
  paced   2.656 MHz, a beat of 529, 532 or 536 cycles of 170 MHz (8 bits are 512), so 100, 118 or 141 ns between the bytes: both programs, three
          times each, by turns; and once 512, no pause: the same host image has to be harmless then
The rows stand in the order of the images, so that each image is written once; our own program comes first, because the checks of the pins
and of the idle reply line need a microcontroller that drives nothing."""
import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BR = {"664": 6, "1328": 5, "2656": 4}                       # 85 MHz / 2^(BR+1), g474/main_truth.c
HOST = {"664": "700000", "1328": "1400000", "2656": "2700000"}
SHOW = ["reset", "fs mount fat /SD:", "fs ls /SD:", "fs cat /SD:/HELLO.TXT"]
TEST, ALL = "fs read_test /SD:/DATA.BIN 1", "fs read /SD:/DATA.BIN"


def seed(row):
    return int(hashlib.sha256(("sdcard " + row).encode()).hexdigest()[:8], 16) or 1        # nobody picks a seed


def truth(k):
    n = "truth_" + k
    return [n, "truth", "truth", "truth", "60", ";".join(["speed %d" % BR[k], "search", "search", "pairs 500 %d" % seed(n), "record"]), "-"]


def card(kind, k, role, steps, limit=600):
    return ["%s_%s" % (kind, k), HOST[k], {"find": "search"}.get(kind, kind), role, str(limit), ";".join(steps), "truth_" + k if kind in ("find", "forced") else "-"]


def write(name, rows):
    with open(os.path.join(HERE, name), "w") as f:
        f.write("# row\thost image\tchip image\trole\tseconds\tsteps\trow with the true range\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    print(name, len(rows), "rows, images", " ".join(sorted({r[1] for r in rows}, key=[r[1] for r in rows].index)))


find = lambda k: card("find", k, "find", SHOW + ["until:8:" + TEST, ALL])
plain = lambda k: card("plain", k, "works", SHOW + [TEST, ALL])
late = card("plain", "2656", "fails", SHOW + [TEST])
forced = card("forced", "1328", "refused", SHOW + [TEST, TEST, "fs read /SD:/DATA.BIN 16384"])
once = card("once", "1328", "once", SHOW + [ALL, TEST])
write("plan_main.tsv", [truth("664"), truth("1328"), truth("2656"), find("664"), plain("664"), find("1328"), plain("1328"), forced, once, find("2656"), late])
write("plan_dev.tsv", [truth("1328"), truth("2656"), find("1328"), once, late])
write("plan_dev2.tsv", [truth("1328"), truth("2656"), find("1328"), once, find("2656"), late])      # after the first contact: the fastest search too


def compare(name, host, prog, role, steps):
    return [name, host, {"reg": "search_reg", "new": "search"}[prog], role, "120", ";".join(steps), "truth_" + name.split("_")[1]]


READ = ["fs read /SD:/DATA.BIN 20480", TEST]
CAPT = ["ila:" + READ[0], TEST]
arr = lambda ticks: "devmem 0x4000102C 32 0x%X" % (ticks - 1)                          # TIM6_ARR; ARPE is set, so it holds from the next beat on
# clock of timer 6 on (bit 4 of RCC_APB1ENR1 through its bit-band address), 25 us for a byte (the start clock needs 24.1), UDE: a DMA request at every beat, CEN and ARPE
TIMER = ["devmem 0x42420B10 32 0x1", arr(4250), "devmem 0x4000100C 32 0x100", "devmem 0x40001000 32 0x81"]


def paced(ticks, prog, n):
    return compare("paced_2656_t%d_%s_%d" % (ticks, prog, n), "paced_2700000", prog, "found" if ticks == 512 else {"reg": "fault", "new": "right"}[prog],
                   SHOW[:1] + TIMER + SHOW[1:2] + [arr(ticks)] + SHOW[2:] + (CAPT if ticks == 512 else CAPT[:1]))


nodma = lambda k: compare("nodma_%s_new" % k, "nodma_" + HOST[k], "new", "right", SHOW + CAPT)
COMPARE = ([truth(k) for k in HOST]
      + [compare("dma_%s_%s" % (k, p), HOST[k], p, "found", SHOW + (CAPT if k == "2656" else READ)) for k in HOST for p in ("reg", "new")]
      + [nodma(k) for k in HOST]
      + [paced(512, "reg", 1)] + [paced(t, p, n) for n in (1, 2, 3) for t in (529, 532, 536) for p in ("reg", "new")])
write("plan_compare.tsv", COMPARE)
# only there: four registers read back behind the first mount: clocks of the timers (bit 4), the counter of timer 6 twice, the request number of the DMA channel (8)
look = paced(512, "reg", 1)
look[5] = look[5].replace(SHOW[1], ";".join([SHOW[1], "devmem 0x40021058", "devmem 0x40001024", "devmem 0x40001024", "devmem 0x40020800"]))
# For the case that the SPI unit starts again too late for these pauses: behind the mount its bus runs at 170 instead of 85 MHz
# and its divider is 64 instead of 32 (bit 13 of RCC_CFGR and bit 3 of SPI1_CR1 through their bit-band addresses), so SCK stays and the restart takes half the time.
FAST = ["devmem 0x42420134 32 0x0", "devmem 0x4226000C 32 0x1"]
fast = lambda rows: [r[:5] + [r[5].replace(SHOW[1], ";".join(SHOW[1:2] + FAST)), r[6]] if r[0].startswith("paced") else r for r in rows]
write("plan_compare_fast.tsv", fast(COMPARE))
fast529 = fast([paced(529, "reg", 1)])[0]
fast529[0] = "paced_2656_t529_reg_fast"
write("plan_compare_dev.tsv", [truth("2656"), nodma("2656"), look, paced(529, "reg", 1), paced(536, "reg", 1), fast529])        # shortest and longest pause; shortest, fast bus
