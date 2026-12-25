# test_sdf.py 가 재는 FF 의 instance 이름표를 netlist MD5 별로 두고, 이름이 그 netlist 의 FF 와 RTL 이름에 맞는지 확인하는 모듈
# SPDX-License-Identifier: Apache-2.0
"""Instance names of the flip-flops that test_sdf.py watches, one table per netlist.

Synthesis names the cells _NNNNN_ in its own order, so a name of one netlist is another
cell in the next one (_36092_, u_spw.hsr[0] in H5, is an a22oi gate in the netlist of
2ad37f2). Each table therefore belongs to one netlist, keyed by the first eight hex digits
of the MD5 of the flow's netlist file (final/nl/*.nl.v, which test/run_sdf_gl.sh passes in
NETLIST before it renames anything), and table() checks every name of it against that file:

  - each flip-flop of reset_ffs, rst_s, rst_m and hold_ffs is a flip-flop cell
    (sg13cmos5l_df...) whose Q pin drives the net of the RTL name beside it;
  - each launching register of hold_ffs is the Q net of a flip-flop cell;
  - each (flip-flop, net) of reset_nets is a flip-flop of reset_ffs with RESET_B on that net.

A netlist without a table, or a name that does not match, fails the test: a name that
happens to be another flip-flop in a new netlist would otherwise be measured without a word.

usage (outside the simulator): python3 test/nl_names.py NETLIST [MD5]
  checks the table of NETLIST, or the table MD5 against NETLIST (a control: a table on the
  wrong netlist must fail); exit 1 on a problem.
"""
import hashlib
import re
import sys

TABLES = {
    # Hardening H5 (14cdf53), final/nl. The names were picked from its post-route STA.
    "f8da4a45": {
        "run": "H5 (14cdf53)",
        # Flip-flops reset by rst_s whose recovery or removal check is the tightest (all three
        # corners give the same order): the nine falling-edge flip-flops, clocked by the
        # inverted clock (the smallest recovery slack), the three rising-edge ones with the
        # smallest removal slack and the two rising-edge ones with the smallest recovery slack.
        "reset_ffs": [("_35133_", "u_eth.b", "falling"), ("_36794_", "u_usb.b[1]", "falling"),
                      ("_36793_", "u_usb.b[0]", "falling"), ("_36259_", "u_usb.rx_b[1]", "falling"),
                      ("_36258_", "u_usb.rx_b[0]", "falling"), ("_36256_", "usbn_m[0]", "falling"),
                      ("_36257_", "usbn_m[1]", "falling"), ("_36260_", "rxn_m", "falling"),
                      ("_36261_", "rxn_s", "falling"), ("_35308_", "eth_mac[22]", "rising"),
                      ("_36121_", "u_spw.pchr[5]", "rising"), ("_36159_", "u_usb.len[3]", "rising"),
                      ("_34810_", "u_core1.u_rf.flat[116]", "rising"),
                      ("_34806_", "u_core1.u_rf.flat[112]", "rising")],
        # The two flip-flops of the reset synchronizer.
        "rst_s": ("_36289_", "rst_s"), "rst_m": ("_36288_", "rst_m"),
        # None: the pair test_sdf.py named before (_35419_ on net4328, _36410_ on net4454) is
        # that of H4d, where both were in the reset list and the wire delay printed (2 and 3 ps,
        # evidence/sdf_h4d_d5b3ea52); the retarget to H5 (4fe501e) did not change it. In H5
        # those cells are u_in_fifo.mem3[5] and u_core1.ldw_addr[0], not in reset_ffs, so the
        # line never printed on H5.
        "reset_nets": [],
        # The flip-flop pairs with the smallest hold slack in the fast corner (post-route):
        # capturing flip-flop, its Q, the launching flip-flop's Q, STA hold slack (ps). The
        # first six of the report, then three next ones in its first 30 picked as ones that a
        # firmware and the host move (the host's SPI byte into eth_wdata, the store queue of
        # core 1's shared SRAM, the pin P1 into the capture's sample; the calibration samplers
        # of the delay lines move by themselves). In the H5 runs the D pins of u_spw.hsr[0]
        # (the SpaceWire link does not run here) and of u_shm1.hf_d[12] did not change and are
        # reported with 0 changes; the USB phase counter (u_usb.ph) and the launcher's
        # u_pel.tsl did change.
        "hold_ffs": [("_36092_", "u_spw.hsr[0]", "u_spw.got_null", 79.9),
                     ("_34293_", "u_core.crc0_q[8]", "u_core.crc1_q[8]", 86.9),
                     ("_36782_", "u_usb.ph[2]", "u_usb.tph[1]", 88.1),
                     ("_36830_", "u_dly.cs_s[10]", "u_dly.cs_m[10]", 92.5),
                     ("_35640_", "u_pel.tsl[12]", "u_pel.tsl[6]", 93.0),
                     ("_34620_", "u_core1.crc0_q[9]", "u_core1.crc1_q[9]", 95.1),
                     ("_35360_", "eth_wdata[7]", "u_host.rx_sr[6]", 101.0),
                     ("_36666_", "u_shm1.hf_d[12]", "u_shm1.qd1[12]", 103.6),
                     ("_36271_", "capmem_wdata[9]", "pins_m[1]", 113.3)],
    },
    # F5t-d66 with the area reduction, 2ad37f2 (local run int6_d66_area_f_lrc_pinb_drti),
    # final/nl. Picked from its post-route STA (57-openroad-stapostpnr) by the rules of H5.
    "a816f7af": {
        "run": "2ad37f2 (area reduction)",
        # Reset by rst_s (paths that start at rst_s; rst_m and rst_s themselves start at
        # rst_n and are left out). The falling-edge flip-flops are 86 here, most of them in
        # the collar of u_capmem's SRAM (u_mbc4), so not all of them as in H5: the eleven with
        # the smallest recovery slack, the same eleven in all three corners in different
        # orders (fast 7.827 to 7.878 ns); then the three rising-edge ones with the smallest
        # removal slack (fast 0.457 to 0.458 ns) and the two with the smallest recovery slack
        # (fast 17.520 and 17.521 ns), the same in all three corners.
        "reset_ffs": [("_38802_", "mb_addr4[3]", "falling"), ("_38803_", "mb_addr4[4]", "falling"),
                      ("_38816_", "u_mbc4.o_bg[2]", "falling"), ("_38804_", "mb_addr4[5]", "falling"),
                      ("_38806_", "mb_addr4[7]", "falling"), ("_38798_", "u_mbc4.bist_men", "falling"),
                      ("_38811_", "mb_din4[15]", "falling"), ("_38815_", "u_mbc4.o_bg[1]", "falling"),
                      ("_38805_", "mb_addr4[6]", "falling"), ("_38801_", "mb_addr4[2]", "falling"),
                      ("_38814_", "u_mbc4.o_bg[0]", "falling"),
                      ("_39066_", "core_pin_out[4]", "rising"), ("_39068_", "core_pin_out[6]", "rising"),
                      ("_39039_", "core_pin_oe[6]", "rising"),
                      ("_37896_", "u_mbc4.el[0]", "rising"), ("_37892_", "u_mbc4.op[2]", "rising")],
        "rst_s": ("_38631_", "rst_s"), "rst_m": ("_38630_", "rst_m"),
        # RESET_B nets of the first falling-edge one and of the first removal one.
        "reset_nets": [("_38802_", "net2846"), ("_39066_", "net2608")],
        # Hold, fast corner: the first six of the report, then three that the loop and the
        # host move. The first 30 of this report are the hart state sets that trade places
        # every clock (lr, per, poly, tmr, pre, psc, frz of both cores), the collars'
        # background registers (c_bg), a tick generator counter and a debug register; an
        # exploratory fast run of test_sdf_hold_margin on 105 candidates (the first 60 of the
        # report and 45 of the host, shared SRAM, pin, CRC and capture paths after them) saw
        # the D pin move at 20 of them and at none of the first six. Of the first 30 only
        # u_core1.frzB (6,014 changes; the freeze flag, which this loop never sets: only
        # waitp with its freeze bit does), the tick generator's cnt[14] (2, by itself),
        # u_core.polyA[12] (1, the crcpoly at the start) and u_core.crcA[5] moved. The three
        # taken are the first in the report, one per path, that the loop or the host moves on
        # purpose: core 0's CRC register (rank 21, 515 changes), the read path of core 0's
        # shared SRAM that the host reads while the harts store (u_shm.xq, rank 75, 150) and
        # the enable of P3 in the delay line block, which woe toggles (rank 330, 2,088).
        "hold_ffs": [("_39129_", "u_core1.lrB[3]", "u_core1.lrA[3]", 47.0),
                     ("_38921_", "u_core.perA[5]", "u_core.perB[5]", 47.7),
                     ("_39191_", "u_core1.perA[1]", "u_core1.perB[1]", 47.7),
                     ("_38617_", "capmem_wdata[13]", "pins_m[5]", 48.7),
                     ("_39196_", "u_core1.perA[6]", "u_core1.perB[6]", 49.6),
                     ("_38791_", "u_mbc3.c_bg[2]", "u_mbc3.bg[2]", 49.6),
                     ("_38985_", "u_core.crcA[5]", "u_core.crcB[5]", 55.9),
                     ("_39350_", "u_shm.xq[1]", "u_shm.pd[1]", 65.4),
                     ("_39618_", "u_dly.oe_p[3]", "core_pin_oe[3]", 87.3)],
    },
    # Plan A rehearsal on rc1 (02469ed2 = 74484140 + segmented strap + root_only NDR),
    # final/nl of 07_WT/reh_rc1_Cp_A (sub2 12-09, GATE/RC1_FF43_20261209.md; hold_ffs v2 12-09,
    # GATE/GL_PLANA_RC1_D5E01A4C_20261209.md). Picked by
    # GATE/rc1_ff43_20261209/nl_names_pick.py from its post-route STA, by the rules of a816f7af.
    "d5e01a4c": {
        "run": "rc1 plan A rehearsal (02469ed2)",
        # Falling-edge flip-flops reset by rst_s with the smallest recovery slack: the eleven
        # in the first 13 of all three corners (fast 7.025 to 7.254 ns; fast and typ have the
        # same first 11, slow puts mb_addr3[0] eleventh and su1_x[3], su1_x[4] lower). Then
        # the three rising-edge ones with the smallest removal slack whose Q is an RTL name
        # (fast 0.210 to 0.346 ns; _45088_, 0.209 ns, drives net7868 and is left out) and the
        # two with the smallest recovery slack (fast 14.231 ns).
        "reset_ffs": [("_45012_", "u_mbc3.o_bg[0]", "falling"), ("_45013_", "u_mbc3.o_bg[1]", "falling"),
                      ("_45014_", "u_mbc3.o_bg[2]", "falling"), ("_44998_", "mb_addr3[2]", "falling"),
                      ("_45000_", "mb_addr3[4]", "falling"), ("_44999_", "mb_addr3[3]", "falling"),
                      ("_45001_", "mb_addr3[5]", "falling"), ("_45006_", "u_mbc3.o_w", "falling"),
                      ("_45015_", "u_mbc3.bist_men", "falling"), ("_45010_", "mb_din3[15]", "falling"),
                      ("_45016_", "mb_addr3[0]", "falling"),
                      ("_45096_", "core_pin_out[6]", "rising"), ("_44840_", "gpi_m[0]", "rising"),
                      ("_44844_", "gpi_m[4]", "rising"),
                      ("_46454_", "pel_period[0]", "rising"), ("_46455_", "pel_period[1]", "rising")],
        "rst_s": ("_44851_", "rst_s"), "rst_m": ("_44850_", "rst_m"),
        # RESET_B nets of the first falling-edge one and of the first removal one.
        "reset_nets": [("_45012_", "net12405"), ("_45096_", "rst_s")],
        # Hold, fast corner: the first six of the report (two are inside the kept u_pblock,
        # named with a slash; test_sdf_tight_hold moves them in _tight_more), then the first in
        # the report, one per path, that the loop or the host moves on purpose, in rank order: the
        # host's SPI shift register (u_host.tx_sr, rank 12, the host interface path of H5's
        # eth_wdata), core 1's CRC register (rank 39) and the read path of core 0's shared SRAM
        # that the host reads while the harts store (u_shm.xq, rank 50). The host SPI path takes
        # the place of a816f7af's delay line path (a category substitute, not the rule as is). Core 0's crcA and u_dly.oe_p of
        # a816f7af are not in the first 1,000 hold paths of this netlist; the u_dly paths in them
        # (chg1, cs_m: pin change detectors and calibration samplers) are not moved by the loop
        # or the host (u_dly.chg1[4], picked first, is input pin 0's change, which no step drives).
        "hold_ffs": [("_44913_", "u_mbist.fcnt[12]", "u_mbist.fcnt[14]", 71.3),
                     ("_45733_", "u_shm.hf_d[10]", "u_shm.qd3[10]", 75.1),
                     ("u_pblock/_17600_", "su_frd[6]", "sy_d[6]", 78.1),
                     ("u_pblock/_16890_", "u_pblock/pdbl", "u_pblock/xr_q", 79.3),
                     ("_46100_", "u_sym.tsr[5]", "u_sym.tsr[5]", 79.4),
                     ("_46533_", "u_pblock1.smpr[2]", "u_pblock1.smpr[2]", 81.8),
                     ("_47341_", "u_host.tx_sr[3]", "u_host.tx_sr[3]", 84.0),
                     ("_45451_", "u_core1.crcB[12]", "u_core1.crcA[12]", 88.0),
                     ("_45801_", "u_shm.xq[14]", "u_shm.pd[14]", 88.9)],
    },
    # v2 (6b7d6b93, src a3aca5e2), final/nl of 07_WT/v2_nop0_m2adj_20261221/runs/wokwi (local
    # LibreLane 3.1.0rc1). Picked by GATE/rc1_ff43_20261209/nl_names_pick.py from its post-route
    # STA (57-openroad-stapostpnr), by the rules of d5e01a4c.
    "a00336ae": {
        "run": "v2 (6b7d6b93)",
        # Falling-edge flip-flops reset by rst_s with the smallest recovery slack: the first
        # eleven, the same set in all three corners (fast 6.905 to 7.103 ns). Then the three
        # rising-edge ones with the smallest removal slack (fast 0.276 to 0.277 ns, all with an
        # RTL name) and the two with the smallest recovery slack (fast 13.467 and 13.468 ns).
        "reset_ffs": [("_45041_", "u_mbc3.o_w", "falling"), ("_45049_", "u_mbc3.o_bg[2]", "falling"),
                      ("_45050_", "u_mbc3.bist_men", "falling"), ("_45045_", "mb_din3[15]", "falling"),
                      ("_45047_", "u_mbc3.o_bg[0]", "falling"), ("_45036_", "mb_addr3[5]", "falling"),
                      ("_45037_", "mb_addr3[6]", "falling"), ("_45035_", "mb_addr3[4]", "falling"),
                      ("_45038_", "mb_addr3[7]", "falling"), ("_45034_", "mb_addr3[3]", "falling"),
                      ("_45048_", "u_mbc3.o_bg[1]", "falling"),
                      ("_46006_", "u_dly.out_p[2]", "rising"), ("_46007_", "u_dly.out_p[3]", "rising"),
                      ("_46002_", "u_dly.oe_p[2]", "rising"),
                      ("_46780_", "u_pblock1.rqv[59]", "rising"), ("_46777_", "u_pblock1.rqv[56]", "rising")],
        "rst_s": ("_44886_", "rst_s"), "rst_m": ("_44885_", "rst_m"),
        # RESET_B nets of the first falling-edge one and of the first removal one.
        "reset_nets": [("_45041_", "net12508"), ("_46006_", "net12742")],
        # Hold, fast corner: the first six of the report (five in u_sym, one in u_shm's store
        # queue), then the first in the report, one per path, that the loop or the host moves on
        # purpose, in rank order: the read path of core 0's shared SRAM that the host reads while
        # the harts store (u_shm.xq, rank 24, as in d5e01a4c), core 0's CRC polynomial register
        # (u_core.polyB, rank 50, set by crcpoly; the CRC registers crcA/crcB of both cores are not
        # in the first 1,000 hold paths) and the host's input FIFO that the SPI writes
        # (u_in_fifo.mem1, rank 56; u_host.tx_sr of d5e01a4c is not in the first 1,000). The last
        # two are category substitutes, not the rule as is. The first six are not what
        # _tight_run or _tight_more were written to move (those target 2ad37f2 and d5e01a4c).
        "hold_ffs": [("_46113_", "u_sym.nx[0]", "u_sym.hu1[0]", 68.8),
                     ("_46133_", "u_sym.tsr[8]", "u_sym.tsr[9]", 75.2),
                     ("_46146_", "u_sym.tq1[6]", "u_sym.tql[6]", 76.7),
                     ("_45805_", "u_shm.qd2[15]", "lw_data[15]", 77.5),
                     ("_46140_", "u_sym.tq1[0]", "u_sym.tql[0]", 77.7),
                     ("_46122_", "u_sym.nx[9]", "u_sym.hu1[9]", 78.6),
                     ("_45833_", "u_shm.xq[11]", "u_shm.pd[11]", 85.3),
                     ("_45163_", "u_core.polyB[14]", "u_core.polyA[14]", 89.2),
                     ("_47338_", "u_in_fifo.mem1[1]", "u_in_fifo.mem1[1]", 89.5)],
    },
    # v4 (9cae4381, src 8c316b21), final/nl of 07_WT/v4_harden_20261223/runs/wokwi (local
    # LibreLane 3.1.0rc1). Picked by GATE/rc1_ff43_20261209/nl_names_pick.py and
    # GATE/v3v4_20261222/sdf_v4/hold_rank.py from its post-route STA (57-openroad-stapostpnr),
    # by the rules of d5e01a4c.
    "4ea9936d": {
        "run": "v4 (9cae4381)",
        # Falling-edge flip-flops reset by rst_s with the smallest recovery slack: the first
        # eleven, the same set in all three corners (fast 6.956 to 7.345 ns). Then the three
        # rising-edge ones with the smallest removal slack (fast 0.118 to 0.253 ns, all with an
        # RTL name) and the two with the smallest recovery slack (fast 15.089 ns).
        "reset_ffs": [("_45107_", "mb_addr3[7]", "falling"), ("_45109_", "mb_addr3[9]", "falling"),
                      ("_45102_", "mb_addr3[2]", "falling"), ("_45108_", "mb_addr3[8]", "falling"),
                      ("_45120_", "mb_addr3[0]", "falling"), ("_45121_", "mb_addr3[1]", "falling"),
                      ("_45104_", "mb_addr3[4]", "falling"), ("_45106_", "mb_addr3[6]", "falling"),
                      ("_45103_", "mb_addr3[3]", "falling"), ("_45105_", "mb_addr3[5]", "falling"),
                      ("_45110_", "u_mbc3.o_w", "falling"),
                      ("_45198_", "core_pin_out[4]", "rising"), ("_46105_", "u_dly.cs_s[18]", "rising"),
                      ("_45201_", "core_pin_out[7]", "rising"),
                      ("_46160_", "u_sym.mu[5]", "rising"), ("_46158_", "u_sym.mu[3]", "rising")],
        "rst_s": ("_44955_", "rst_s"), "rst_m": ("_44954_", "rst_m"),
        # RESET_B nets of the first falling-edge one and of the first removal one.
        "reset_nets": [("_45107_", "net12336"), ("_45198_", "rst_s")],
        # Hold, fast corner: the first six of the report, then the first in the report, one per
        # path, that the loop or the host moves on purpose, in rank order: the host's SPI shift
        # register (u_host.tx_sr, rank 21), the read path of core 0's shared SRAM that the host
        # reads while the harts store (u_shm.xq, rank 128) and core 0's CRC register
        # (u_core.crcB, rank 184). These are the categories of d5e01a4c as they are (a00336ae
        # needed substitutes because tx_sr and the CRC registers were not in its first 1,000).
        # Then ranks 7 to 9 of the report, so that the nine with the smallest hold slack are all
        # in (twelve; the nine of the rule stay, to compare with v2).
        "hold_ffs": [("_46070_", "u_dly.g_pin[0].u_in.on", "u_dly.chg2[0]", 78.9),
                     ("_46770_", "u_pblock1.tq0[3]", "u_pblock1.tq0[3]", 81.1),
                     ("_46203_", "u_sym.tsr[4]", "u_sym.tsr[4]", 81.6),
                     ("_46190_", "u_sym.nx[3]", "u_sym.nx[3]", 83.9),
                     ("_46217_", "u_sym.tq1[3]", "u_sym.tq1[3]", 84.1),
                     ("_46639_", "u_pblock1.smpr[3]", "u_pblock1.smpr[3]", 84.3),
                     ("_46216_", "u_sym.tq1[2]", "u_sym.tq1[2]", 84.6),
                     ("_46201_", "u_sym.tsr[2]", "u_sym.tsr[2]", 85.1),
                     ("_47545_", "start3[9]", "start3[9]", 85.4),
                     ("_47447_", "u_host.tx_sr[4]", "u_host.tx_sr[4]", 87.5),
                     ("_45893_", "u_shm.xq[2]", "u_shm.pd[2]", 92.6),
                     ("_45293_", "u_core.crcB[8]", "u_core.crcA[8]", 94.1)],
    },
}

FF = re.compile(r"sg13cmos5l_s?df")


def cells(text):
    """{instance: (cell, {pin: net})} of a netlist, escaped names without the backslash."""
    out = {}
    for m in re.finditer(r"^\s*(sg13cmos5l_\w+)\s+(\\?\S+)\s*\((.*?)\);", text, re.S | re.M):
        cell, inst, body = m.groups()
        pins = {p: n.strip().lstrip("\\") for p, n in re.findall(r"\.(\w+)\(\s*(\\\S+ |[^\s()]+)\s*\)", body)}
        out[inst.lstrip("\\")] = (cell, pins)
    return out


def check(text, t):
    """The problems of table t on the netlist text (empty: every name matches)."""
    c = cells(text)
    qnets = {pins.get("Q") for cell, pins in c.values() if FF.match(cell)}
    bad = []

    def ff(inst, q):
        cell, pins = c.get(inst, (None, {}))
        if cell is None:
            bad.append(f"{inst} ({q}): no such instance")
        elif not FF.match(cell):
            bad.append(f"{inst} ({q}): a {cell}, not a flip-flop")
        elif pins.get("Q") != q:
            bad.append(f"{inst} ({q}): its Q drives {pins.get('Q')}")

    for inst, q, _ in t["reset_ffs"]:
        ff(inst, q)
    ff(*t["rst_s"])
    ff(*t["rst_m"])
    for inst, q, src, _ in t["hold_ffs"]:
        ff(inst, q)
        if src not in qnets:
            bad.append(f"{inst} ({q}): its launching register {src} is not the Q of a flip-flop")
    reset = {inst for inst, _, _ in t["reset_ffs"]}
    for inst, net in t["reset_nets"]:
        got = c.get(inst, (None, {}))[1].get("RESET_B")
        if inst not in reset:
            bad.append(f"reset net {net}: {inst} is not one of reset_ffs")
        elif got != net:
            bad.append(f"reset net {net}: RESET_B of {inst} is on {got}")
    return bad


def table(path, md5=None):
    """(MD5, table) for the netlist file at path, after check(); an assertion fails when
    there is no table for it or a name does not match. md5 picks a table by hand (a control)."""
    assert path, "NETLIST is not set: run test_sdf.py through test/run_sdf_gl.sh"
    with open(path, "rb") as f:
        data = f.read()
    own = hashlib.md5(data).hexdigest()[:8]
    key = md5 or own
    assert key in TABLES, (f"no instance table for the netlist {path} (MD5 {own}) in "
                           f"test/nl_names.py; tables: {', '.join(sorted(TABLES))}")
    bad = check(data.decode(), TABLES[key])
    assert not bad, (f"table {key} ({TABLES[key]['run']}) on the netlist with MD5 {own}: "
                     f"{len(bad)} names do not match: " + "; ".join(bad))
    return own, TABLES[key]


if __name__ == "__main__":
    try:
        own, t = table(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    except AssertionError as e:
        print(f"NL_NAMES FAIL: {e}")
        sys.exit(1)
    n = len(t["reset_ffs"]) + 2 + len(t["hold_ffs"])
    print(f"NL_NAMES PASS: netlist MD5 {own}, table {t['run']}, {n} flip-flops and "
          f"{len(t['reset_nets'])} reset nets match")
