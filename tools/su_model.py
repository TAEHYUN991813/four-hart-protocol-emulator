# shift 장치(pe_pblock)의 clock 단위 동작 모델: 레지스터, FIFO, unit timer, strobe, RX 조립, 핀 flip-flop 을 RTL 과 같은 순서로 계산
"""Reference model of src/pe_pblock.v (docs/pblock.md), clock exact.

ShiftUnit mirrors every flip-flop of the RTL under the same name. A clock edge is
step(wr, rd, sel, wdata, pins_in, pins_pre, clear): the arguments are the inputs during the
clock that ends at that edge (the owner hart's access, already qualified by its execute
slot, the two synchronizer stages, the soft reset). Before the edge the hart side reads
stall(...) and rdata(sel), which depend on the state before the edge only.

The ISS (tools/peiss) steps one ShiftUnit for core 0, and the lockstep tests compare every
register listed in STATE with the RTL's flip-flops of the same name (FIFO entries as tq0,
tq1; the RX FIFO as the packed vectors rqv and rrv of the RTL, entry i at bits 8i and 4i).

Not modelled (2026-11-26): sel 16..31 settings, that is page 1 (EDGE, G5 edge timing), page 2
(SLNK: G12 lane pair and symbol link, pdbl), page 3 (SPMH, QIET: QUIET-PAIR), ITAB, LCFG, FINIT,
FSEL, RAW. The random generators never write them; _check raises NotModeled on such an access,
so the random lockstep does not cover these functions (unit, chip and formal tests do).
Modelled since 2026-11-27 (RXN, 4a): page 2 reads of sel 29 (RXN: the head's repeats, the whole
entry taken, its value into snap), 30 and 31 (SNAP, snap_v); bits 9..8 of SNAP are 0 here because
sym_rx is not modelled.
"""
import os
import re

# Register numbers (docs/pblock.md, Register map).
R_CTRL, R_PINS, R_PIN2, R_CLK, R_DIVI, R_DIVK, R_DIVM, R_DIVH = range(8)
R_W00, R_W01, R_W10, R_W11, R_LVL, R_LEN, R_STUF, R_SMP = range(8, 16)
R_TXD, R_TXO, R_RXW, R_RXD, R_STAT, R_FLAG, R_SYNC, R_CMD = range(16, 24)
NAMES = ("CTRL", "PINS", "PIN2", "CLKC", "DIVI", "DIVK", "DIVM", "DIVH", "W00", "W01", "W10",
         "W11", "LVL", "LEN", "STUF", "SMP", "TXD", "TXO", "RXW", "RXD", "STAT", "FLAG", "SYNC",
         "CMD")
CFG = ("ctrl", "pins", "pin2", "clkc", "divi", "divk_l", "divm_l", "divh", "w00", "w01", "w10",
       "w11", "lvl", "len", "stuf", "smpr")
DEPTH = 2        # entries of the TX FIFO (the adopted variant)


def _rx_depth():
    """RXD of src/pe_pblock.v: the RX FIFO depth is set there only (B6)."""
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "pe_pblock.v")
    m = re.search(r"`define PE_SU_RXD (\d+)", open(src, encoding="utf8").read())
    return int(m.group(1))


RXD = _rx_depth()   # entries of the RX FIFO
STAGES = 3       # sample strobe stages: SMP 0 to 3

# Every flip-flop of pe_pblock.v with its reset value; the order is the comparison order.
STATE = (
    [(n, 0) for n in CFG]
    + [("tq0", 0), ("tq1", 0), ("twp", 0), ("trp", 0), ("tcnt", 0),
       ("rqv", 0), ("rwp", 0), ("rrp", 0), ("rqc", 0), ("rrv", 0),
       ("act", 0), ("ph", 0), ("cst", 0), ("wdrv", 1), ("wkind", 0), ("wl", 0), ("wn", 0),
       ("cur", 0), ("dlevel", 0), ("tsr", 0), ("tleft", 0), ("rrep", 0), ("run", 0),
       ("rlast", 0), ("ucnt", 0), ("ulast", 0), ("xc", 0), ("facc", 0), ("mk", 0), ("fon", 0),
       ("scnt", 0), ("slast", 0), ("dsel_q", 0), ("dfirst", 0), ("ck_q", 0), ("wr_q", 0),
       ("nb_ok", 0), ("nb_drv", 0), ("nb_cur", 0), ("nb_wl", 0), ("nb_kind", 0),
       ("dlv", 0), ("dlr", 0), ("dlc", 0), ("dll", 0), ("stb", 0), ("stb_r", 0), ("stb_c", 0),
       ("stb_l", 0), ("sv", 0), ("s_r", 0), ("s_c", 0), ("s_l", 0), ("s_v", 0), ("rsr", 0),
       ("rcnt", 0), ("rrun", 0), ("rlb", 0), ("rprev", 0), ("rp_v", 0), ("rp_d", 0),
       ("under", 0), ("over", 0), ("lost", 0), ("serr", 0), ("cfg_late", 0), ("tflush", 0),
       ("rx_idle_q", 0), ("ck_in", 0), ("sel_r", 0), ("pin_out", 0), ("pin_oe", 0), ("mst_q", 0),
       ("snap", 0), ("snap_v", 0)])
FIELDS = tuple(n for n, _ in STATE)


def stuf_txa(v):
    """Transmit stuffing active in STUF value v (pe_pblock.v st_cfg): tx on, rule not off, n not 0."""
    return bool(v >> 7 & 1) and (v >> 4 & 3) != 3 and (v & 0xF) != 0


def stuf_bad(old, new):
    """A STUF write that turns an enable on (stx or srx 0 -> 1), or changes rule or n while stx or
    srx is on after it (pe_pblock.v stuf_bad)."""
    on_up = (not old >> 7 & 1 and new >> 7 & 1) or (not old >> 6 & 1 and new >> 6 & 1)
    return bool(on_up or ((new >> 6 & 3) != 0 and (new & 0x3F) != (old & 0x3F)))


def lcount(l):
    return 1 if l == 0 else 2 if l == 1 else 4


def lmask(l):
    return 1 if l == 0 else 3 if l == 1 else 15


def take(v, l):
    return v & lmask(l)


def shf(v, l):
    return v >> lcount(l)


def msb_order(v, l, n):
    """MSB first into send order: reverse the l-lane groups, drop the 8 - n low positions."""
    if l == 0:
        r = int(f"{v:08b}"[::-1], 2)
    elif l == 1:
        r = ((v & 3) << 6) | ((v >> 2 & 3) << 4) | ((v >> 4 & 3) << 2) | (v >> 6 & 3)
    else:
        r = ((v & 15) << 4) | (v >> 4)
    return r >> (8 - n)


def rotl(v, s):
    return ((v << s) | (v >> (8 - s))) & 0xFF


def rotr(v, s):
    return ((v >> s) | (v << (8 - s))) & 0xFF


def lv_apply(c, lv):
    return 0 if c == 0 else 1 if c == 1 else (1 - lv) if c == 2 else lv


class NotModeled(Exception):
    """An access to a register that pe_pblock.v defines but this model does not compute."""


class ShiftUnit:
    def __init__(self, adv=True):
        self.adv = adv                 # ADV of pe_pblock (core 0: 1): pages of sel 24..28 exist
        self.reset()

    def _check(self, wr, rd, sel):
        """Raise NotModeled for a sel and page that the RTL defines and the model does not:
        a write to sel 24..31 (ITAB0..3, EDGE..ENDGAP, XIDX, SLNK, SPVL..QIET, LCFG, FINIT, FSEL,
        RAW: none of them is modelled), a read of sel 28..30 (LCFG or its page, FINIT, FSEL) other
        than page 2 sel 29 and 30, and a read of page 2 sel 25 (X_RD), 26 (FR_HIT) or 28 (RXH).
        Page 2 sel 29 (RXN), 30 and 31 (SNAP) are modelled. Reads of sel 24..27 otherwise give
        the reset value, which is right because the model takes no write there."""
        page = self._page()
        if wr and 24 <= sel <= 31:
            raise NotModeled(f"write of sel {sel} (page {page})")
        if rd and page == 2 and sel in (29, 30, 31):
            return
        if rd and (28 <= sel <= 30 or (page == 2 and sel in (25, 26))):
            raise NotModeled(f"read of sel {sel} (page {page})")

    def _page(self):
        return ((self.len >> 3 & 1) << 1 | (self.len >> 7 & 1)) if self.adv else 0

    def reset(self):
        for n, v in STATE:
            setattr(self, n, v)

    def state(self):
        return tuple(getattr(self, n) for n in FIELDS)

    def set_state(self, values):
        for n, v in zip(FIELDS, values):
            setattr(self, n, int(v))

    # ---------------------------------------------------------------- fields
    def _cfg(self):
        c = {}
        ctrl, pins, pin2, clkc = self.ctrl, self.pins, self.pin2, self.clkc
        c["en"], c["mode"], c["lanes"] = ctrl >> 7 & 1, ctrl >> 5 & 3, ctrl >> 3 & 3
        c["lsb"], c["od"], c["frame"] = ctrl >> 2 & 1, ctrl >> 1 & 1, ctrl & 1
        c["txp"], c["rxp"] = pins >> 4 & 7, pins & 7
        c["sel_en"], c["selp"], c["ckoe"], c["ckp"] = pin2 >> 7 & 1, pin2 >> 4 & 7, pin2 >> 3 & 1, pin2 & 7
        c["cpol"], c["cpha"], c["early"], c["didle"] = clkc >> 7 & 1, clkc >> 6 & 1, clkc >> 5 & 1, clkc >> 4 & 1
        c["rb_en"], c["rbstop"] = clkc >> 3 & 1, clkc >> 2 & 1
        c["divk"] = ((self.divh & 15) << 8) | self.divk_l
        c["divm"] = ((self.divh >> 4) << 8) | self.divm_l
        c["rxlen"], c["wlen"] = self.len >> 4 & 7, self.len & 7
        s = self.stuf
        c["stx"], c["srx"], c["rule"], c["stn"] = s >> 7 & 1, s >> 6 & 1, s >> 4 & 3, s & 15
        c["rnrzi"], c["smp"] = self.smpr >> 7 & 1, self.smpr & 3
        return c

    def _fifo(self):
        tq = (self.tq0, self.tq1)
        return (self.tcnt == 0, self.tcnt >> 1 & 1, tq[self.trp],
                self.rqc == 0, int(self.rqc == RXD), self.rqv >> (8 * self.rrp) & 0xFF)

    def _rx_idle(self):
        return (self.dlv == 0 and not self.stb and not self.sv and self.rcnt == 0
                and not self.rp_v)

    def idle(self):
        tempty = self.tcnt == 0
        return tempty and not self.act and self._rx_idle()

    # ---------------------------------------------------------------- hart side
    def stall(self, wr, rd, sel):
        tfull = self.tcnt >> 1 & 1
        rempty = self.rqc == 0
        return bool((wr and sel in (R_TXD, R_TXO, R_RXW) and tfull)
                    or (rd and sel == R_RXD and rempty)
                    or (rd and sel == R_SYNC and not self.idle()))

    def rdata(self, sel):
        self._check(False, True, sel)
        tempty, tfull, _, rempty, rfull, rhead = self._fifo()
        if sel < 16:
            return getattr(self, CFG[sel])
        if sel == R_RXD:
            return rhead
        if sel in (R_STAT, R_SYNC):
            return ((self.act << 7) | (int(self.idle()) << 6) | (tfull << 5) | (int(tempty) << 4)
                    | (rfull << 3) | (int(rempty) << 2) | (self.dsel_q << 1))   # bit 0 frame (G5 emode 2): 0, emode is outside the model
        if sel == R_FLAG:
            return (self.cfg_late << 4) | (self.under << 3) | (self.over << 2) | (self.lost << 1) | self.serr
        if self._page() == 2 and sel in (29, 30, 31):
            # RXN: {empty, 0, 0, 0, repeats of the head}; SNAP low byte; {snap_v, 0 x5, SNAP 9..8}
            rr_h = self.rrv >> (4 * self.rrp) & 15
            if sel == 29:
                return (int(rempty) << 7) | rr_h
            if sel == 30:
                return self.snap & 0xFF
            return (self.snap_v << 7) | (self.snap >> 8)
        if 24 <= sel <= 27:
            # ITAB0..3 (page 0, line mode, since 0684405d), EDGE..MIDWIN (page 1), XIDX, SLNK
            # (page 2), SPVL..SPMH (page 3): not modelled, and _check refuses every write there,
            # so they hold their reset value 0 (page 2 X_RD and FR_HIT are refused by _check)
            return 0
        return ((self.rqc >> 4) << 6) | (self.tcnt << 4) | (self.rqc & 15)   # rx count bit 4 at bit 6 (B6b)

    # ---------------------------------------------------------------- one edge
    def step(self, wr=False, rd=False, sel=0, wdata=0, pins_in=0, pins_pre=0, clear=False):
        self._check(wr, False, sel)
        s = self                       # values before the edge
        c = self._cfg()
        tempty, tfull, thead, rempty, rfull, rhead = self._fifo()
        en, mode, lanes, lsb, od, frame = c["en"], c["mode"], c["lanes"], c["lsb"], c["od"], c["frame"]
        didle, cpol, cpha = c["didle"], c["cpol"], c["cpha"]
        rule, stn = c["rule"], c["stn"]

        on = en and mode != 3 and not clear
        mst = on and mode != 2
        ext = on and mode == 2
        tbl = mode == 1
        diff = lanes != 0

        tx_wsel = sel in (R_TXD, R_TXO, R_RXW)
        dl_any = s.dlv != 0
        rx_idle = self._rx_idle()
        idle = tempty and not s.act and rx_idle
        stall = ((wr and tx_wsel and tfull) or (rd and sel == R_RXD and rempty)
                 or (rd and sel == R_SYNC and not idle))
        wr_ok = wr and not stall
        rd_ok = rd and not stall
        tpush = wr_ok and tx_wsel
        tkind = 0 if sel == R_TXD else 1 if sel == R_TXO else 2
        tlanes = 0 if tbl else lanes
        tn8 = 8 if c["wlen"] == 0 else c["wlen"]
        tdata = wdata if (lsb or tkind == 2) else msb_order(wdata, tlanes, tn8)
        tentry = (tkind << 13) | (tlanes << 11) | (c["wlen"] << 8) | tdata
        tflush_w = wr_ok and sel == R_CMD and wdata & 1
        rflush = wr_ok and sel == R_CMD and (wdata >> 1) & 1
        rpop = rd_ok and sel == R_RXD
        # RX FIFO repeat compression (SMP bit 5 rpt): rrv, the repeats still in each entry
        rpt = self.smpr >> 5 & 1
        rtp = (s.rwp - 1) % RXD                          # the tail
        rr_h = s.rrv >> (4 * s.rrp) & 15
        rr_t = s.rrv >> (4 * rtp) & 15
        # RXN (page 2 sel 29): the whole head entry leaves, its value into SNAP
        rxn_rd = rd_ok and sel == 29 and self._page() == 2
        rxn_pop = rxn_rd and not rempty
        rpop_e = (rpop and rr_h == 0) or rxn_pop          # the read frees the head entry
        rspace = (not rfull) or rpop_e

        # unit timer
        trun = mst and (s.act or dl_any)
        utick = trun and s.ulast and not s.xc
        f_add = s.facc + c["divk"]
        f_sub = (s.facc - s.mk) & 0x1FFF
        f_c = s.fon and not (f_sub >> 12) & 1
        seg_end = utick and s.slast

        # next bit
        cL = lcount(s.wl)
        st_on = c["stx"] and rule != 3 and stn != 0 and s.act and s.wdrv and s.wl == 0
        b0 = s.cur & 1
        run_i = 15 if s.run == 15 else s.run + 1
        if rule == 0:
            run_a = run_i if (s.run != 0 and b0 == s.rlast) else 1
        elif rule == 1:
            run_a = run_i if b0 else 0
        else:
            run_a = run_i if not b0 else 0
        need_st = st_on and run_a == stn
        st_v = (1 - b0) if rule == 0 else int(rule == 2)
        hk, hl, hd = thead >> 13 & 3, thead >> 11 & 3, thead & 0xFF
        hn = 8 if (thead >> 8 & 7) == 0 else thead >> 8 & 7
        hL = lcount(hl)
        nx_ok, nx_st, nx_pop, nx_drv = 1, 0, 0, s.wdrv
        nx_cur, nx_tsr, nx_tleft, nx_rrep = s.cur, s.tsr, s.tleft, s.rrep
        nx_kind, nx_wl, nx_wn = s.wkind, s.wl, s.wn
        if s.act and need_st:
            nx_cur, nx_st = st_v, 1
        elif s.act and s.tleft != 0:
            nx_cur = take(s.tsr, s.wl)
            nx_tsr = shf(s.tsr, s.wl)
            nx_tleft = s.tleft - cL if s.tleft > cL else 0
        elif s.act and s.wkind == 2 and s.rrep != 0:
            nx_cur = 0xF
            nx_tleft = s.wn - cL if s.wn > cL else 0
            nx_rrep = s.rrep - 1
        elif not tempty:
            nx_pop, nx_kind, nx_wl, nx_wn = 1, hk, hl, hn
            nx_drv = int(hk != 2)
            nx_cur = 0xF if hk == 2 else take(hd, hl)
            nx_tsr = shf(hd, hl)
            nx_tleft = hn - hL if hn > hL else 0
            nx_rrep = hd if hk == 2 else 0
        else:
            nx_ok = 0

        # transitions
        go = s.nb_ok
        start_m = mst and not s.act and go and s.rx_idle_q and not s.wr_q
        m_seg1 = mst and s.act and seg_end and not s.ph
        m_bit = mst and s.act and seg_end and s.ph and go
        m_stop = mst and s.act and seg_end and s.ph and not go
        rise = s.ck_in and not s.ck_q
        fall = (not s.ck_in) and s.ck_q
        lead = fall if cpol else rise
        trail = rise if cpol else fall
        e_smp = trail if cpha else lead
        e_lau = e_smp if c["early"] else (lead if cpha else trail)
        sel_act = (not c["sel_en"]) or s.sel_r
        dsel = ext and sel_act
        d_start = dsel and not s.dsel_q and not s.wr_q
        d_on = dsel and s.dsel_q
        d_off = s.dsel_q and not dsel
        d_lau = d_on and e_lau and not s.dfirst
        d_bit = (d_lau and go) or (d_start and go)
        d_stop = d_lau and not go
        d_smp = d_on and e_smp
        t_bit = (start_m or m_bit or d_bit) and not s.tflush
        # the unit timer is loaded at a frame start and when a loaded word starts being clocked
        # by this side (a switch to a master mode inside a word; pe_pblock.v t_ini, G4 follow-up)
        t_ini = start_m or (mst and not s.mst_q and s.act)
        t_end = m_stop or d_stop or d_off or s.tflush or not on
        tpop = t_bit and nx_pop

        # output pins
        lvl = s.lvl
        cl0, cl1, cl2, cl3 = lvl & 3, lvl >> 2 & 3, lvl >> 4 & 3, lvl >> 6 & 3
        code_s0n = cl2 if s.nb_cur & 1 else cl0
        code_s1 = cl3 if s.cur & 1 else cl1
        lev_act = s.dlevel if s.act else didle
        if t_bit:
            o_lev = lv_apply(code_s0n, lev_act)
        elif t_end:
            o_lev = didle
        elif m_seg1:
            o_lev = lv_apply(code_s1, s.dlevel)
        else:
            o_lev = lev_act
        o_sel = d_start or (s.dsel_q and dsel)
        frc = int(bool(s.lost and c["rbstop"] and mst))
        cands = []
        for k in range(4):
            if k == 0:
                ca, cc, cdr, cl, cp, clv = 1, s.nb_cur, s.nb_drv, s.nb_wl, 0, lv_apply(code_s0n, lev_act)
            elif k == 1:
                ca, cc, cdr, cl, cp, clv = 0, s.cur, s.wdrv, s.wl, 0, didle
            elif k == 2:
                ca, cc, cdr, cl, cp, clv = s.act, s.cur, s.wdrv, s.wl, 1, lv_apply(code_s1, s.dlevel)
            else:
                ca, cc, cdr, cl, cp, clv = s.act, s.cur, s.wdrv, s.wl, s.ph, lev_act
            cln = int(diff) if tbl else (cl if ca else lanes)
            if tbl:   # SMP bit 6 pz: the second lane 0 between frames instead of the complement
                cv = ((0 if (self.smpr >> 6 & 1 and not ca) else 1 - (clv | frc)) << 1) | (clv | frc)
            elif ca:
                cv = (cc & 0xE) | ((cc & 1) | frc)
            else:
                cv = 0xF if didle else 0
            crel = (ext and not o_sel) or not cdr
            cm = rotl(lmask(cln), c["txp"]) if on else 0
            cd = rotl(cv, c["txp"])
            cclv = cpol ^ int(bool(ca and (cp ^ cpha)))
            cck = ((1 << c["ckp"]) & ~cm & 0xFF) if (mst and c["ckoe"]) else 0
            oe = (0 if crel else ((cm & ~cd & 0xFF) if od else cm)) | cck
            out = (0 if (crel or od) else (cm & cd)) | (cck if cclv else 0)
            cands.append((oe, out))
        pv = cands[0] if t_bit else cands[1] if t_end else cands[2] if m_seg1 else cands[3]
        want_oe, want_out = pv
        up_first = ~s.pin_oe & ~s.pin_out & want_oe & want_out & 0xFF
        down_first = s.pin_oe & s.pin_out & ~want_oe & 0xFF

        # RX path
        rin = rotr(pins_in & 0xFF, c["rxp"])
        smp_e = s.stb or d_smp
        sL = lcount(s.s_l)
        nrz = int((s.s_v & 1) == s.rprev) if c["rnrzi"] else s.s_v & 1
        ds_on = c["srx"] and rule != 3 and stn != 0 and s.s_l == 0
        is_st = ds_on and s.rrun == stn
        rrun_i = 15 if s.rrun == 15 else s.rrun + 1
        if rule == 0:
            rrun_a = rrun_i if (s.rrun != 0 and nrz == s.rlb) else 1
        elif rule == 1:
            rrun_a = rrun_i if nrz else 0
        else:
            rrun_a = rrun_i if not nrz else 0
        if rule == 0:
            bad = nrz == s.rlb
        elif rule == 1:
            bad = nrz == 1
        else:
            bad = nrz == 0
        st_bad = is_st and bad
        rdv = (nrz if s.s_l == 0 else s.s_v) & lmask(s.s_l)
        take_b = s.sv and s.s_r and not is_st
        if lsb:
            rsr_n = (s.rsr | (rdv << (s.rcnt & 7))) & 0xFF
        else:
            rsr_n = ((s.rsr << sL) | rdv) & 0xFF
        rcnt_n = (s.rcnt + sL) & 0xF
        rxl8 = 8 if c["rxlen"] == 0 else c["rxlen"]
        r_done = take_b and rcnt_n >= rxl8
        r_fl = (not s.sv and not smp_e and s.rcnt != 0 and not s.act and not dl_any and not s.stb
                and not s.dsel_q)
        rpv = rsr_n if r_done else s.rsr
        rpush = r_done or r_fl
        r_tail = s.rqv >> (8 * rtp) & 0xFF
        rmerge = bool(rpt and s.rp_v and not rempty and s.rp_d == r_tail and rr_t != 15
                      and not (rpop_e and s.rqc == 1))
        rpush_ok = s.rp_v and rspace and not rmerge

        # ---------------------------------------------------------- next state
        n = {}

        def set_(name, v):
            n[name] = int(v)

        # pins
        set_("pin_out", want_out | down_first)
        set_("pin_oe", want_oe & ~up_first & 0xFF)
        set_("mst_q", int(mst))   # reset only by rst_n, like pin_oe
        # configuration registers
        ctrl_rej = False
        if clear:
            for name in CFG:
                set_(name, 0)
        elif wr_ok and sel < 16:
            # a CTRL mode switch (clocked, table, device) while a frame runs or a bit starts is not
            # taken and sets cfg_late; a write in the clock a frame ends is taken (pe_pblock.v ctrl_rej,
            # 4f 2026-12-01). The other causes of cfg_late (line settings from the host port) are
            # not driven here.
            ctrl_rej = (sel == R_CTRL and on and ((s.act and not t_end) or t_bit) and (wdata >> 5 & 3) != mode
                        and (wdata >> 7 & 1) and (wdata >> 5 & 3) != 3 and mode != 2)
            # rbstop with pair_tx (pe_pblock.v rbp_*, 4f 2026-12-01): the write that would complete the
            # pair is not taken and sets cfg_late. SLNK is not modelled (its pair_tx bit is 0 here),
            # so the CLKC and CTRL forms never fire in this model; the SLNK form is a page 2 write,
            # which _check refuses.
            slnk_pair = 0
            pair_tx = slnk_pair and mode == 1
            rbp_rej = ((sel == R_CLK and wdata >> 2 & 1 and pair_tx)
                       or (sel == R_CTRL and (wdata >> 5 & 3) == 1 and mode != 1 and slnk_pair and c["rbstop"]))
            # ADV 0 (pe_pblock.v adv0_rej): CLKC bit 0 (fine) and LEN bits 7 and 3 (page) are not taken,
            # the other bits of the byte are; asking for one of them sets cfg_late. (ITAB0..3, LCFG
            # and FINIT_H, the other refused settings, are sel 24..30: _check does not model them.)
            keep = {R_CLK: 0xFE, R_LEN: 0x77}.get(sel, 0xFF) if not self.adv else 0xFF
            adv0_rej = wdata & ~keep & 0xFF
            ctrl_rej = ctrl_rej or bool(rbp_rej)
            # pair_tx turned on inside a frame while transmit stuffing is active (pe_pblock.v stp_*): the
            # SLNK or CTRL write is not taken and sets cfg_late. With slnk_pair 0 the CTRL form never
            # fires here and the SLNK form is a page 2 write, which _check refuses.
            stp_rej = (sel == R_CTRL and on and ((s.act and not t_end) or t_bit) and (wdata >> 7 & 1)
                       and (wdata >> 5 & 3) == 1 and mode != 1 and slnk_pair and stuf_txa(s.stuf))
            ctrl_rej = ctrl_rej or bool(stp_rej)
            # a frame holding pair_tx with transmit stuffing it did not hold at its first bit sends no
            # stuff bit and sets cfg_late (pe_pblock.v pst_f, st_sup): pair_tx is 0 here, so never.
            # a STUF write inside a frame off the direct path (pe_pblock.v stuf_rej): not taken, cfg_late,
            # when stuf_bad. The direct path is not modelled: test_su_model never writes SLNK
            # (page 2), so seg1, dir and dir_f are 0 in the RTL as here.
            stuf_rej = (sel == R_STUF and on and ((s.act and not t_end) or t_bit)
                        and stuf_bad(s.stuf, wdata & 0xFF))
            ctrl_rej = ctrl_rej or stuf_rej
            if not ctrl_rej:
                set_(CFG[sel], wdata & keep & 0xFF)
            ctrl_rej = ctrl_rej or bool(adv0_rej)
        # TX FIFO
        if clear or s.tflush:
            set_("twp", 0)
            set_("trp", 0)
            set_("tcnt", 0)
        else:
            if tpush:
                set_(f"tq{s.twp}", tentry)
                set_("twp", s.twp ^ 1)
            if tpop:
                set_("trp", s.trp ^ 1)
            if tpush and not tpop:
                set_("tcnt", s.tcnt + 1)
            if tpop and not tpush:
                set_("tcnt", s.tcnt - 1)
        # RX FIFO
        if clear or rflush:
            set_("rwp", 0)
            set_("rrp", 0)
            set_("rqc", 0)
            set_("rrv", 0)
        else:
            rrv = s.rrv

            def put_rr(k, v):
                nonlocal rrv
                rrv = (rrv & ~(15 << (4 * k))) | ((v & 15) << (4 * k))
            if rxn_pop:                      # the whole entry leaves with its repeats
                put_rr(s.rrp, 0)
            if rpush_ok:
                set_("rqv", (s.rqv & ~(0xFF << (8 * s.rwp))) | (s.rp_d << (8 * s.rwp)))
                put_rr(s.rwp, 0)
                set_("rwp", (s.rwp + 1) % RXD)
            # a repeat taken by a read and one added by rmerge to the same entry (one entry
            # held) cancel
            if rmerge and not (rpop and not rpop_e and s.rqc == 1):
                put_rr(rtp, rr_t + 1)
            if rpop and not rpop_e and not (rmerge and s.rqc == 1):
                put_rr(s.rrp, rr_h - 1)
            set_("rrv", rrv)
            if rpop_e:
                set_("rrp", (s.rrp + 1) % RXD)
            if rpush_ok and not rpop_e:
                set_("rqc", s.rqc + 1)
            if rpop_e and not rpush_ok:
                set_("rqc", s.rqc - 1)
        # SNAP (bits 9..8 of a symbol word are 0 in the model: sym_rx is not modelled)
        if clear or rflush:
            set_("snap", 0)
            set_("snap_v", 0)
        elif rxn_pop:
            set_("snap", rhead)
            set_("snap_v", 1)
        elif rxn_rd:
            set_("snap_v", 0)
        # engine, unit timer, strobes, RX, flags
        if clear:
            for name, v in (("act", 0), ("ph", 0), ("cst", 0), ("wdrv", 1), ("tleft", 0),
                            ("rrep", 0), ("run", 0), ("dlevel", 0), ("ucnt", 0), ("facc", 0),
                            ("scnt", 0), ("ulast", 0), ("slast", 0), ("tflush", 0),
                            ("rx_idle_q", 0), ("xc", 0), ("dsel_q", 0), ("dfirst", 0),
                            ("wr_q", 0), ("nb_ok", 0), ("dlv", 0), ("stb", 0), ("sv", 0),
                            ("rsr", 0), ("rcnt", 0), ("rrun", 0), ("rp_v", 0), ("under", 0),
                            ("over", 0), ("lost", 0), ("serr", 0), ("cfg_late", 0)):
                set_(name, v)
        else:
            if ctrl_rej:
                set_("cfg_late", 1)
            set_("wr_q", wr_ok)
            set_("tflush", tflush_w)
            set_("rx_idle_q", rx_idle and not s.act)
            set_("ck_q", s.ck_in)
            set_("ck_in", pins_pre >> c["ckp"] & 1)
            set_("sel_r", not (pins_pre >> c["selp"] & 1))
            set_("mk", (c["divm"] - c["divk"]) & 0x1FFF)
            set_("fon", c["divk"] != 0 and c["divk"] < c["divm"])
            set_("nb_ok", 0 if s.tflush else nx_ok)   # a TX flush empties nb in its clock (pe_pblock.v)
            set_("nb_cur", nx_cur)
            set_("nb_drv", nx_drv)
            set_("nb_wl", nx_wl)
            set_("nb_kind", nx_kind)
            if t_bit:
                set_("act", 1)
                set_("ph", 0)
                set_("cur", s.nb_cur)
                set_("wdrv", s.nb_drv)
                set_("wl", s.nb_wl)
                set_("cst", nx_st)
                set_("wkind", nx_kind)
                set_("wn", nx_wn)
                set_("tsr", nx_tsr)
                set_("tleft", nx_tleft)
                set_("rrep", nx_rrep)
                set_("run", run_a if (s.act and st_on) else 0)
                set_("rlast", b0)
                # a receive-only bit (RXO) has the bit-1 segments (4d+)
                w0 = s.w10 if (s.nb_cur & 1 or s.nb_kind == 2) else s.w00
                set_("scnt", w0 if tbl else 1)
                set_("slast", (w0 == 1) if tbl else 1)
                set_("dlevel", o_lev)
            elif t_end:
                set_("act", 0)
                set_("ph", 0)
                set_("dlevel", didle)
            elif m_seg1:
                set_("ph", 1)
                w1 = s.w11 if (s.cur & 1 or s.wkind == 2) else s.w01
                set_("scnt", w1 if tbl else 1)
                set_("slast", (w1 == 1) if tbl else 1)
                set_("dlevel", o_lev)
            elif utick:
                set_("scnt", (s.scnt - 1) & 0xFF)
                set_("slast", s.scnt == 2)
            if m_stop and frame:
                set_("under", 1)
            if d_stop and frame:
                set_("under", 1)
            n9 = ((s.divi == 0) << 8) | s.divi
            if t_ini:
                set_("ucnt", n9)
                set_("ulast", s.divi == 1)
                set_("xc", 0)
                set_("facc", c["divk"] if s.fon else 0)
            elif utick:
                set_("ucnt", n9)
                set_("ulast", s.divi == 1)
                set_("xc", f_c)
                if s.fon:
                    set_("facc", (f_sub if f_c else f_add) & 0xFFF)
            elif trun:
                if s.ulast and s.xc:
                    set_("xc", 0)
                else:
                    set_("ucnt", (s.ucnt - 1) & 0x1FF)
                    set_("ulast", s.ucnt == 2)
            if d_start:
                set_("dsel_q", 1)
                set_("dfirst", cpha and not c["early"])
            elif not dsel:
                set_("dsel_q", 0)
                set_("dfirst", 0)
            elif d_on and e_lau:
                set_("dfirst", 0)
            # sample strobes (master)
            if not mst:
                set_("dlv", 0)
                set_("stb", 0)
            else:
                set_("stb", 0)
                if utick:
                    dlv, dlr, dlc, dll = s.dlv, s.dlr, s.dlc, s.dll
                    nv, nr, nc, nl = dlv, dlr, dlc, dll
                    smp = c["smp"]
                    for j in range(STAGES):
                        m = 1 << j
                        if m_seg1 and smp != 0 and j == smp - 1:
                            nv |= m
                            nr = (nr & ~m) | (int(s.wkind != 1) << j)
                            nc = (nc & ~m) | (int(bool(s.wdrv and s.cur & 1)) << j)
                            nl = (nl & ~(3 << 2 * j)) | ((0 if tbl else s.wl) << 2 * j)
                        elif j < STAGES - 1:
                            nv = (nv & ~m) | ((dlv >> (j + 1) & 1) << j)
                            nr = (nr & ~m) | ((dlr >> (j + 1) & 1) << j)
                            nc = (nc & ~m) | ((dlc >> (j + 1) & 1) << j)
                            nl = (nl & ~(3 << 2 * j)) | ((dll >> (2 * j + 2) & 3) << 2 * j)
                        else:
                            nv &= ~m
                    set_("dlv", nv)
                    set_("dlr", nr)
                    set_("dlc", nc)
                    set_("dll", nl)
                    if m_seg1 and smp == 0:
                        set_("stb", 1)
                        set_("stb_r", s.wkind != 1)
                        set_("stb_c", s.wdrv and s.cur & 1)
                        set_("stb_l", 0 if tbl else s.wl)
                    elif dlv & 1:
                        set_("stb", 1)
                        set_("stb_r", dlr & 1)
                        set_("stb_c", dlc & 1)
                        set_("stb_l", dll & 3)
            # RX stage 1
            set_("sv", smp_e)
            if smp_e:
                set_("s_v", rin & 0xF)
                if s.stb:
                    set_("s_r", s.stb_r)
                    set_("s_c", s.stb_c and c["rb_en"])
                    set_("s_l", s.stb_l)
                else:
                    set_("s_r", not (s.act and s.wkind == 1))
                    set_("s_c", 0)
                    set_("s_l", s.wl if s.act else lanes)
            # RX stage 2
            if start_m or d_start:
                set_("rsr", 0)
                set_("rcnt", 0)
                set_("rrun", 0)
                set_("rlb", 0)
                set_("rprev", didle)
            else:
                if s.sv and s.s_r:
                    set_("rprev", s.s_v & 1)
                    if ds_on:
                        set_("rrun", rrun_a)
                        set_("rlb", nrz)
                    if st_bad:
                        set_("serr", 1)
                if r_done or r_fl:
                    set_("rsr", 0)
                    set_("rcnt", 0)
                elif take_b:
                    set_("rsr", rsr_n)
                    set_("rcnt", rcnt_n)
            if s.sv and s.s_c and not (s.s_v & 1):
                set_("lost", 1)
            # RX stage 3
            set_("rp_v", rpush and not rflush)
            set_("rp_d", rpv)
            if s.rp_v and not rspace and not rmerge:
                set_("over", 1)
            if rflush:
                set_("rsr", 0)
                set_("rcnt", 0)
            # flags, write 1 to clear
            if wr_ok and sel == R_FLAG:
                if wdata & 8:
                    set_("under", 0)
                if wdata & 4:
                    set_("over", 0)
                if wdata & 2:
                    set_("lost", 0)
                if wdata & 1:
                    set_("serr", 0)
        for name, v in n.items():
            setattr(self, name, v)
        return stall


def su_word(write, nb, sel, reg):
    """Instruction word of pbread rd,sel (write 0) or pbwrite sel,rs (write 1), .nb when nb."""
    return (0xF010 | (reg << 8) | (write << 7) | (nb << 6) | ((sel >> 4) << 5) | (sel & 15))
