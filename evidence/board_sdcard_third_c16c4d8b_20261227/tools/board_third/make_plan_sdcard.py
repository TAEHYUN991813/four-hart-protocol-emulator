# SD 카드 셋째 판 보드 시험의 목록 plan_third.tsv 와 plan_third_dev.tsv 를 만드는 스크립트: 줄마다 G474 이미지, 칩 이미지, 역할, 시간 한도, 단계, 견줄 truth 줄 (난수 씨는 줄 이름의 해시)
"""usage: python3 -B make_plan_sdcard.py          writes plan_third.tsv (the run that counts), plan_third_dev.tsv and plan_third_dev2.tsv (development runs before it) beside this file
Columns (tab): row, image of the microcontroller, image of the chip, role, seconds, steps with ';' between them, row with the true range or -
Images of the microcontroller: truth = our program (g474/main_truth.c), 700000 1400000 2700000 = ../host/images/max_<n>/zephyr.bin,
nodma_<n> = host_nodma/images/nodma_<n>/zephyr.bin (the same host, but the processor moves every byte of the SPI unit itself),
paced_2700000 = host_nodma/images/paced_2700000/zephyr.bin (as 2700000, but the DMA channel that sends follows timer 6: a byte at every beat).
Images of the chip (card_layout.tsv): search = the third version of the card, as it is to be published; search_m = the same with the meter of the
pauses in hart 3; search_prev_m = the version before (2cd61cbf..) with the same meter.
Rows of plan_third.tsv, named and made as in plan_compare.tsv of the run of 2026-12-27 10:52; steps, seeds and time limits are the same, but for "long:"
  truth   our own program, the three clocks
  dma     the third version with the host of the first run, the three clocks
  nodma   the host without DMA: at 0.664 MHz once more with the version before (is the failure of the last run seen again? not judged), then the third
          version at the three clocks. The last command, "fs read_test", gets a second capture ("long:"), at the first pause that holds up a block
  paced   2.656 MHz, a beat of 529 or 536 cycles of 170 MHz (8 bits are 512), so 100 or 141 ns between the bytes: the third version, twice each, by turns
The rows stand in the order of the images, so that each image is written once; our own program comes first, because the checks of the pins
and of the idle reply line need a microcontroller that drives nothing.
plan_third_dev.tsv shows whether the new parts work (meter, second capture, larger log buffer) and leaves out nodma_664_new, the row that failed.
plan_third_dev2.tsv is for the changes after that run (the right log buffer, a meter that holds the last command only): nodma_664_prev alone, behind the row
of our own program that run_sdcard.sh wants first."""
import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BR = {"664": 6, "1328": 5, "2656": 4}                       # 85 MHz / 2^(BR+1), g474/main_truth.c
HOST = {"664": "700000", "1328": "1400000", "2656": "2700000"}
SHOW = ["reset", "fs mount fat /SD:", "fs ls /SD:", "fs cat /SD:/HELLO.TXT"]
READ, TEST = "fs read /SD:/DATA.BIN 20480", "fs read_test /SD:/DATA.BIN 1"
arr = lambda ticks: "devmem 0x4000102C 32 0x%X" % (ticks - 1)                          # TIM6_ARR; ARPE is set, so it holds from the next beat on
# clock of timer 6 on (bit 4 of RCC_APB1ENR1 through its bit-band address), 25 us for a byte (the start clock needs 24.1), UDE: a DMA request at every beat, CEN and ARPE
TIMER = ["devmem 0x42420B10 32 0x1", arr(4250), "devmem 0x4000100C 32 0x100", "devmem 0x40001000 32 0x81"]


def seed(row):
    return int(hashlib.sha256(("sdcard " + row).encode()).hexdigest()[:8], 16) or 1        # nobody picks a seed


def truth(k):
    n = "truth_" + k
    return [n, "truth", "truth", "truth", "60", ";".join(["speed %d" % BR[k], "search", "search", "pairs 500 %d" % seed(n), "record"]), "-"]


def card(name, host, key, role, steps):
    return [name, host, key, role, "120", ";".join(steps), "truth_" + name.split("_")[1]]


def dma(k):
    return card("dma_%s_new" % k, HOST[k], "search", "found", SHOW + ["ila:" * (k == "2656") + READ, TEST])


def nodma(k, version):
    return card("nodma_%s_%s" % (k, version), "nodma_" + HOST[k], {"new": "search_m", "prev": "search_prev_m"}[version], {"new": "right", "prev": "fault"}[version], SHOW + ["ila:" + READ, "long:" + TEST])


def paced(ticks, n):
    return card("paced_2656_t%d_new_%d" % (ticks, n), "paced_2700000", "search", "right", SHOW[:1] + TIMER + SHOW[1:2] + [arr(ticks)] + SHOW[2:] + ["ila:" + READ])


def write(name, rows):
    with open(os.path.join(HERE, name), "w") as f:
        f.write("# row\thost image\tchip image\trole\tseconds\tsteps\trow with the true range\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    print(name, len(rows), "rows, images", " ".join(sorted({r[1] for r in rows}, key=[r[1] for r in rows].index)))


write("plan_third.tsv", [truth(k) for k in HOST] + [dma(k) for k in HOST] + [nodma("664", "prev")] + [nodma(k, "new") for k in HOST] + [paced(t, n) for n in (1, 2) for t in (529, 536)])
write("plan_third_dev.tsv", [truth("664"), truth("2656"), nodma("664", "prev"), nodma("2656", "new")])
write("plan_third_dev2.tsv", [truth("664"), nodma("664", "prev")])
