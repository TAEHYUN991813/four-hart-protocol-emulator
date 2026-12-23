/*
 * Copyright (c) 2026 Taehyun Kim
 * SPDX-License-Identifier: Apache-2.0
 */

// 프로토콜 에뮬레이터 칩 최상위: 2 hart 코어 두 개, 코어별 프로그램 SRAM 과 공유 SRAM, 호스트 SPI, 캡처, 예측 발사기, P0~P3 delay line, 코어 0 의 shift 장치(SU: P0~P7 의 비트 직렬 프로토콜과 frame buffer 선로 프레임) 를 Tiny Tapeout 핀에 연결
`default_nettype none

// ui_in[0]=SCK, ui_in[1]=CS_N, ui_in[2]=MOSI, ui_in[7:3]=general inputs
// uo_out[0]=MISO, uo_out[1]=core data ready, uo_out[7:2]=general outputs
// uio[7:0]=protocol pins P0 to P7
// (driven by the harts or by the shift unit SU, which also takes the line frames of the
// frame buffer; the pins of P0 to P3 that SU selects take the fine taps of the delay lines, pe_dly)
module tt_um_taehyun9999_protocol_emulator (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  // Reset synchronizer: rst_n low resets every flip-flop at once, without a clock; after
  // rst_n rises the internal reset rst_s is released by the second rising clk edge, so
  // every flip-flop leaves reset at the same edge with a whole clock of recovery time
  // (half a clock for the falling-edge flip-flops), wherever in the cycle rst_n rose.
  reg rst_m, rst_s;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      rst_m <= 1'b0;
      rst_s <= 1'b0;
    end else begin
      rst_m <= 1'b1;
      rst_s <= rst_m;
    end
  end

  // P0 to P3 come in through their delay lines (pe_dly at the end of this file; bypassed
  // after reset, so pins_d is uio_in).
  wire [3:0] pin_dly;
  wire [7:0] pins_d = {uio_in[7:4], pin_dly};

  // Two flip-flop synchronizer for the protocol pins and the general inputs.
  reg [7:0] pins_m, pins_s;
  reg [4:0] gpi_m, gpi_s;
  always @(posedge clk or negedge rst_s) begin
    if (!rst_s) begin
      pins_m <= 8'd0;
      pins_s <= 8'd0;
      gpi_m  <= 5'd0;
      gpi_s  <= 5'd0;
    end else begin
      pins_m <= pins_d;
      pins_s <= pins_m;
      gpi_m  <= ui_in[7:3];
      gpi_s  <= gpi_m;
    end
  end

  // The same for all eight uio pins (G5): the Protocol Block's edge timing samples the
  // watched lane on both clock edges, pins_s and pins_fs half a clock apart.
  reg [7:0] pins_fm, pins_fs;
  always @(negedge clk or negedge rst_s) begin
    if (!rst_s) begin
      pins_fm <= 8'd0;
      pins_fs <= 8'd0;
    end else begin
      pins_fm <= pins_d;
      pins_fs <= pins_fm;
    end
  end

  // Protocol Block pin inputs retimed one rising clock (timing, 11-26): pins_fs (falling edge)
  // fed the unit's bit logic in the same clock, a half-clock path. Delaying pins_s, pins_m and
  // pins_fs together keeps their half-clock relation and removes the half-clock path.
  reg [7:0] su_pin_s, su_pin_m, su_pin_fs;
  always @(posedge clk or negedge rst_s) begin
    if (!rst_s) begin
      su_pin_s <= 8'd0; su_pin_m <= 8'd0; su_pin_fs <= 8'd0;
    end else begin
      su_pin_s <= pins_s; su_pin_m <= pins_m; su_pin_fs <= pins_fs;
    end
  end

  // Two cores (branch int5): core 0 runs harts 0 and 1, core 1 harts 2 and 3, each with
  // its own program SRAM, shared SRAM and host FIFOs. Core 0 alone drives the capture and
  // the line units (its shared SRAM holds the frame buffer); the pins are the wired AND of
  // all four harts, formed by core 0's pad registers; a shared register written by both
  // cores in one clock takes core 0's value. Peer FIFOs carry bytes between the cores.
  wire [3:0]  run, halted, late;
  // Debug unit (branch int6, docs/debug.md): breakpoints and steps turn the host's run bits
  // into go, what the cores take; one injected instruction at a time. While an SRAM self
  // test runs (mb_busy) no hart executes: steps and injections wait for its end.
  wire [3:0]  go;
  wire        mb_busy;   // SRAM self test running (u_mbist below)
  wire [1:0]  inj_req, inj_ack, cslot;
  wire        inj_hart, dbg_we;
  wire [15:0] inj_word;
  wire [7:0]  cflags, dbg_wdata, dbg_rdata;
  wire [3:0]  dbg_addr;
  wire        soft_rst, soft_rst_next;
  wire [9:0]  start1, start3, fetch_addr, fetch1, pc0, pc1, pc2, pc3, prog_addr, prog_raddr;
  pe_dbg u_dbg (
      .clk     (clk),
      .rst_n   (rst_s),
      .soft_rst(soft_rst),
      .we      (dbg_we),
      .waddr   (dbg_addr),
      .wdata   (dbg_wdata),
      .raddr   (dbg_addr),
      .rdata   (dbg_rdata),
      .run     (run),
      .halted  (halted),
      .slot    (cslot),
      .pc      ({pc3, pc2, pc1, pc0}),
      .start1  (start1),
      .start3  (start3),
      .flags   (cflags),
      .go      (go),
      .inj_req (inj_req),
      .inj_hart(inj_hart),
      .inj_word(inj_word),
      .inj_ack (inj_ack),
      .hold    (mb_busy)
  );
  wire        prog_we, prog_rd, hcore, x_core;
  wire [15:0] prog_wdata, prog_rdata, prog_rdata1;

  wire        in_push, in_pop, in_empty, in_full;
  wire [7:0]  in_wdata, in_rdata;
  wire [2:0]  in_count;
  wire        out_push, out_pop, out_empty, out_full;
  wire [7:0]  out_wdata, out_rdata;
  wire [2:0]  out_count;
  // Host FIFOs of core 1 and the peer FIFOs (p01: core 0 to core 1, p10: back).
  wire        in_push1, in_pop1, in_empty1, in_full1, out_push1, out_pop1, out_empty1, out_full1;
  wire [7:0]  in_rdata1, out_wdata1, out_rdata1;
  wire [2:0]  in_count1, out_count1;
  wire        h_in_push, h_out_pop;
  wire        p01_push, p01_pop, p01_empty, p01_full, p10_push, p10_pop, p10_empty, p10_full;
  wire [7:0]  p01_rdata, p10_rdata;
  wire [2:0]  p01_count, p10_count;

  wire        dm_req, dm_we, dm_gnt, dm_x;
  wire [1:0]  dm_page;
  wire [7:0]  dm_addr;
  wire [7:0]  dm_wdata, dm_rdata;
  wire        core_rx_arm, core_eth_start;
  wire [7:0]  core_eth_len;

  wire [7:0]  cap_mask, cap_tmask, cap_tval;
  wire [3:0]  cap_prescale;
  wire [2:0]  cap_pre;
  wire [4:0]  cap_tedge;
  wire        cap_deep, cap_deep_on, cap_trig, cap_view;
  wire        host_arm, host_stop, core_arm, core_stop;
  wire [8:0]  cap_addr, cap_draddr, cap_tpos;
  wire [9:0]  cap_count;
  wire [1:0]  cap_state;
  wire        capmem_we, cap_fb_ok;
  wire [8:0]  capmem_addr;
  wire [15:0] capmem_wdata, capmem_rdata;

  wire [5:0]  gpo;
  wire        miso;

  wire        frame_we, tx_start, tx_busy;
  wire [7:0]  core_pin_out, core_pin_oe, core_pin_x;
  wire [15:0] frame_wdata;
  wire [7:0]  tx_len;

  wire        rx_arm_req, rx_cancel, rx_own, rx_done, rx_crc_ok;
  wire [10:0] rx_len;
  // Line mode of the Protocol Block (pe_pblock of core 0, G1 to G3, PE_SU_ABSORB_PLAN 31.1): its
  // own settings (lm_tx, lm_rx, written by LINE_W) take FRAME_TX/txframe and RX_ARM/rxarm from the
  // old line units above while they are on, so one command never runs two units at once.
  wire        su_cfg_we, lm_tx, lm_rx, su_rxlock, su_fbbusy, su_fbwe, su_crcok;
  wire [3:0]  su_cfg_sel;
  wire [7:0]  su_cfg_d;
  wire [5:0]  su_fbraddr, su_fbwaddr;
  wire [15:0] su_fbwdata;
  wire [10:0] su_rxlen;
  reg         su_rxarm, su_rxdone;    // a receive into the buffer is armed; its frame has ended
  wire        su_rxend, su_frnow;     // the receive ends in this clock; EDGE bit 4 of the unit (4b A1)
  wire        su_rxeok;               // EDGE emode 2 or 3 is on: a line-mode arm is taken only then
  // A frame start (host FRAME_TX or a hart's txframe) and its length, for whichever unit takes it.
  wire        line_go  = (tx_start || core_eth_start) && !rx_own;
  wire        l_busy   = su_fbbusy;   // a unit feeds a frame (u_shm)
  wire [7:0]  line_len = core_eth_start ? core_eth_len : tx_len;
  assign tx_busy  = su_fbbusy;
  // A receiver's words go through the write queue of the shared SRAM; it counts as
  // owning the buffer until the queue is empty, so rxwait, RX_STATUS, a send and a capture
  // arm see the whole frame in the SRAM.
  wire        shm_wpend;
  // su_rxend: the Protocol Block's receive ends in this clock (a frame end that is not dropped, or
  // a quiet event, SPMH bit 6); with EDGE bit 4 (su_frnow) done and the buffer's release come in
  // this clock instead of the next (4b A1), otherwise su_rxdone takes them one clock later.
  wire        su_done  = su_rxdone || (su_frnow && su_rxend);   // the line-mode done of RX_STATUS
  assign rx_own    = shm_wpend || (su_rxarm && !(su_frnow && su_rxend));
  assign rx_done   = lm_rx ? su_done : 1'b0;
  // Line mode keeps the RX_STATUS ABI of the old receivers: fcs ok only with done, and len reads 0
  // after a cancel (an arm restarts su_rxlen itself). ok and len use the same done as rx_done.
  assign rx_crc_ok = lm_rx ? (su_crcok && su_done) : 1'b0;
  assign rx_len    = lm_rx ? (su_rxlen & {11{su_rxarm || su_done}}) : 11'd0;
  // The receiver may take the frame buffer only while the transmitter and the capture
  // are idle. While it owns the buffer, capture arming, FRAME_W and FRAME_TX are ignored.
  wire        rx_arm = (rx_arm_req || core_rx_arm) && !tx_busy && (cap_state == 2'd0);
  // An arm request (RX_ARM 1 or rxarm) means the frame before has been read: when it is not taken
  // (transmit, capture, or line mode without EDGE emode 2 or 3) and no receive is in progress, it
  // still clears done, fcs ok and len (rx_void), so rxwait and RX_STATUS never show the frame before as
  // a new one. A receive in progress (rx_own, or the Protocol Block armed) is left as it is.
  wire        rx_take_lm = rx_arm && lm_rx && su_rxeok;
  wire        rx_void = (rx_arm_req || core_rx_arm) && !rx_own && !su_rxarm && !(rx_arm && (!lm_rx || su_rxeok));

  // Load/store address space, all in the core's shared SRAM (pe_shm): 0x00-0x1F and
  // 0xA0-0xFF data memory (SRAM bytes 0x000 to 0x07F, address[6:0]), 0x20-0x9F frame
  // buffer byte address - 0x20 (SRAM bytes 0x200 to 0x27F, two per word as for the line
  // units). A store to the frame buffer goes the way of an FRAME_W write: only while the
  // capture is idle, the transmitter is not busy and the receiver does not own the
  // buffer. Otherwise it is dropped (dm_skip: the SRAM is not asked).
  // ldx/stx (dm_x) reach the whole 1 KB at {dm_page, dm_addr}; pages 2 and 3 are the frame
  // buffer area and a stx there follows the same rule.
  wire        dm_ram  = (dm_addr[7:5] == 3'd0) || (dm_addr >= 8'hA0);
  wire        dm_fb   = dm_x ? dm_page[1] : !dm_ram;
  wire [7:0]  fb_off  = dm_addr - 8'h20;
  wire        fb_we   = dm_we && dm_fb;
  wire        fb_ok;
  wire        dm_skip  = fb_we && !fb_ok;
  wire [9:0]  shm_addr = dm_x ? {dm_page, dm_addr} : dm_ram ? {3'b000, dm_addr[6:0]} : {2'b10, fb_off};
  wire        shm_hreq = dm_req && !dm_skip;
  wire        shm_hwe  = shm_hreq && dm_we;   // a store that asks the SRAM (formal sink)

  wire        pel_fire, pel_fire_val, pel_busy, pel_locked, pel_err;
  wire        pel_fire_oe, pel_ref_oe, c1_sel_oe, c1_ref_oe;   // v2 C1
  wire        cont_take;                                       // v2 C2: host CONT_R read
  wire [7:0]  cont_q;
  wire [1:0]  pel_fire_hart;
  wire        pel_arm, pel_arm_val, pel_ref_pol;
  wire [1:0]  pel_arm_hart;
  wire [2:0]  pel_fire_pin, pel_arm_pin, pel_ref_pin;
  wire [7:0]  pel_arm_off;
  wire [22:0] pel_period;   // period estimate of the launcher, 15.8 fixed point
  // Launcher requests of each core; core 0 wins an arm in the same clock and core 1 then
  // waits as for a busy launcher. A fire goes to the core of the arming hart.
  wire        pel_arm0, pel_arm_h0, pel_arm_v0, pel_arm1, pel_arm_h1, pel_arm_v1;
  wire [2:0]  pel_arm_p0, pel_arm_p1;
  wire [7:0]  pel_arm_o0, pel_arm_o1;
  assign pel_arm      = pel_arm0 || pel_arm1;
  assign pel_arm_hart = pel_arm0 ? {1'b0, pel_arm_h0} : {1'b1, pel_arm_h1};
  assign pel_arm_pin  = pel_arm0 ? pel_arm_p0 : pel_arm_p1;
  assign pel_arm_val  = pel_arm0 ? pel_arm_v0 : pel_arm_v1;
  assign pel_arm_off  = pel_arm0 ? pel_arm_o0 : pel_arm_o1;
  // Core 1's pins, general outputs and launcher reference, through core 0.
  wire [7:0]  c1_low, c1_high, c1_oe;
  wire        c1_gpo_we, c1_sel_we;
  wire [5:0]  c1_gpo_wd;
  wire [15:0] x_rdata0, x_rdata1;   // host reads of the two shared SRAMs
  // Delay line registers (pe_dly): both cores write and read them.
  wire        dly_we0, dly_rcal0, dly_we1, dly_rcal1;
  wire [2:0]  dly_sel0, dly_sel1;
  wire [7:0]  dly_rdata0, dly_rdata1;
  // v4 pelper: dlyr.cal with sel 1 to 3 reads the launcher's period estimate: 1 the fraction,
  // 2 the integer part mod 256, 3 its upper 7 bits. sel 0 and 4 to 7 read the calibration
  // value, as before. The estimate changes at a reference edge only, all bits in one clock.
  wire [7:0]  dly_rd0, dly_rd1;     // read data of u_dly
  wire        dly_per0 = dly_rcal0 && !dly_sel0[2] && dly_sel0[1:0] != 2'd0;
  wire        dly_per1 = dly_rcal1 && !dly_sel1[2] && dly_sel1[1:0] != 2'd0;
  assign dly_rdata0 = !dly_per0    ? dly_rd0 :
                      !dly_sel0[1] ? pel_period[7:0] :
                      !dly_sel0[0] ? pel_period[15:8] : {1'b0, pel_period[22:16]};
  assign dly_rdata1 = !dly_per1    ? dly_rd1 :
                      !dly_sel1[1] ? pel_period[7:0] :
                      !dly_sel1[0] ? pel_period[15:8] : {1'b0, pel_period[22:16]};

  // SRAM self test (pe_mbist, docs/mbist.md), started and read by the host only (MBIST
  // 0x48, MBIST_R 0x49). mb_en[i] switches macro i to its BIST pins and mb_hold[i] keeps
  // its functional port idle. Macro numbers: 0 u_prog, 1 u_shm, 2 u_capmem, 3 u_prog1,
  // 4 u_shm1. The BIST pins of macro i come from its collar u_mbc<i> (pe_mbist_col), which
  // the placer puts by the macro's pins: u_mbist sends only run, alg and allbg to the five
  // collars and gets back the syndrome of the read compared in each clock, ORed along two
  // chains in the macros' order on the die (x: u_prog, u_shm, u_capmem, u_shm1, u_prog1),
  // u_mbc0 -> u_mbc1 -> u_mbc2 from the left and u_mbc3 -> u_mbc4 from the right. Until
  // the host sends MBIST mb_en and mb_hold are 0, the collars hold the BIST pins at 0 (the
  // data pins keep the last pattern for one clock after a run, without access), and
  // every macro works on its functional port as before.
  wire        mb_start, mb_done_unused, mb_run, mb_alg, mb_allbg;
  wire [7:0]  mb_cfg, mb_byte;
  wire [3:0]  mb_idx;
  wire [4:0]  mb_en, mb_hold;
  wire [4:0]  mb_men, mb_wen, mb_ren;                      // BIST pins of macro i
  wire [9:0]  mb_addr0, mb_addr1, mb_addr2, mb_addr3, mb_addr4;
  wire [15:0] mb_din0, mb_din1, mb_din2, mb_din3, mb_din4;
  wire [15:0] mb_syn0, mb_syn1, mb_syn2, mb_syn3, mb_syn4; // chain outputs
  wire [15:0] mb_dout1, mb_dout4;
`ifdef LITE_NO_MBIST
  // Area experiment (branch int6_lite): no SRAM self test; the collars stay idle (constant
  // inputs) and the BIST pins of the macros at 0.
  assign mb_busy = 1'b0;
  assign mb_done_unused = 1'b0;
  assign mb_byte = 8'd0;
  assign mb_en = 5'd0;
  assign mb_hold = 5'd0;
  assign mb_run = 1'b0;
  assign mb_alg = 1'b0;
  assign mb_allbg = 1'b0;
`else
  pe_mbist #(.NMAC(5), .BIG(5'b01001)) u_mbist (
      .clk       (clk),
      .rst_n     (rst_s),
      .start     (mb_start),
      .cfg       (mb_cfg),
      .rd_idx    (mb_idx),
      .rd_byte   (mb_byte),
      .busy      (mb_busy),
      .done      (mb_done_unused),
      .bist_en   (mb_en),
      .func_hold (mb_hold),
      .bist_run  (mb_run),
      .bist_alg  (mb_alg),
      .bist_allbg(mb_allbg),
      .syn       (mb_syn2 | mb_syn4)
  );
`endif

  pe_mbist_col #(.BIG(1'b1), .FIRST(1'b1)) u_mbc0 (
      .clk(clk), .rst_n(rst_s), .en(mb_en[0]), .run(mb_run), .alg(mb_alg), .allbg(mb_allbg),
      .bist_men(mb_men[0]), .bist_wen(mb_wen[0]), .bist_ren(mb_ren[0]), .bist_addr(mb_addr0),
      .bist_din(mb_din0), .dout(prog_rdata), .syn_in(16'd0), .syn_out(mb_syn0));
  pe_mbist_col #(.BIG(1'b0)) u_mbc1 (
      .clk(clk), .rst_n(rst_s), .en(mb_en[1]), .run(mb_run), .alg(mb_alg), .allbg(mb_allbg),
      .bist_men(mb_men[1]), .bist_wen(mb_wen[1]), .bist_ren(mb_ren[1]), .bist_addr(mb_addr1),
      .bist_din(mb_din1), .dout(mb_dout1), .syn_in(mb_syn0), .syn_out(mb_syn1));
  pe_mbist_col #(.BIG(1'b0)) u_mbc2 (
      .clk(clk), .rst_n(rst_s), .en(mb_en[2]), .run(mb_run), .alg(mb_alg), .allbg(mb_allbg),
      .bist_men(mb_men[2]), .bist_wen(mb_wen[2]), .bist_ren(mb_ren[2]), .bist_addr(mb_addr2),
      .bist_din(mb_din2), .dout(capmem_rdata), .syn_in(mb_syn1), .syn_out(mb_syn2));
  pe_mbist_col #(.BIG(1'b1), .FIRST(1'b1)) u_mbc3 (
      .clk(clk), .rst_n(rst_s), .en(mb_en[3]), .run(mb_run), .alg(mb_alg), .allbg(mb_allbg),
      .bist_men(mb_men[3]), .bist_wen(mb_wen[3]), .bist_ren(mb_ren[3]), .bist_addr(mb_addr3),
      .bist_din(mb_din3), .dout(prog_rdata1), .syn_in(16'd0), .syn_out(mb_syn3));
  pe_mbist_col #(.BIG(1'b0)) u_mbc4 (
      .clk(clk), .rst_n(rst_s), .en(mb_en[4]), .run(mb_run), .alg(mb_alg), .allbg(mb_allbg),
      .bist_men(mb_men[4]), .bist_wen(mb_wen[4]), .bist_ren(mb_ren[4]), .bist_addr(mb_addr4),
      .bist_din(mb_din4), .dout(mb_dout4), .syn_in(mb_syn3), .syn_out(mb_syn4));

  // Program memory, 1024 words in one SRAM macro with one port (512 up to branch int4). The core owns the port
  // while any hart runs; with both stopped the host writes (PROG_W) and reads (PROG_R)
  // through it, and between those the core keeps fetching so a start finds the word.
  // prog_raddr is prog_addr while prog_we is 1 (PROG_W state), so one address serves both.
  pe_progmem1k u_prog (
      .clk  (clk),
      .we   (prog_we && !hcore),
      .addr (((prog_we || prog_rd) && !hcore) ? prog_raddr : fetch_addr),
      .wdata(prog_wdata),
      .rdata(prog_rdata),
      .bist_en  (mb_en[0]),
      .bist_hold(mb_hold[0]),
      .bist_men (mb_men[0]),
      .bist_wen (mb_wen[0]),
      .bist_ren (mb_ren[0]),
      .bist_addr(mb_addr0),
      .bist_din (mb_din0)
  );

  // Program memory of core 1 (PROG_W/PROG_R 0x14/0x15).
  pe_progmem1k u_prog1 (
      .clk  (clk),
      .we   (prog_we && hcore),
      .addr (((prog_we || prog_rd) && hcore) ? prog_raddr : fetch1),
      .wdata(prog_wdata),
      .rdata(prog_rdata1),
      .bist_en  (mb_en[3]),
      .bist_hold(mb_hold[3]),
      .bist_men (mb_men[3]),
      .bist_wen (mb_wen[3]),
      .bist_ren (mb_ren[3]),
      .bist_addr(mb_addr3),
      .bist_din (mb_din3)
  );

  // Declared before u_core, which takes the peer select of core 1 (Icarus 13 rejects use before declaration).
  wire [2:0]  c1_sel_pin, c1_ref_pin;
  wire        c1_sel_pol, c1_ref_pol;
  // Shift unit of core 0 (u_pblock below, branch int7): its port to the owner hart and its pins.
  // su_owner: SU_OWN bit 0 names the owner hart of core 0's unit, bit 1 that of core 1's.
  wire [1:0]  su_owner;
  wire        su_wr, su_rd, su_stall;
  reg         su_owner_q;   // the owner of the last clock: a change puts the unit back on page 0
  // (core 1's unit u_pblock1 is ADV 0, which has no page, so a change of SU_OWN bit 1 has nothing to undo)
  // Shared sub-modules of the Protocol Block (G8 pulse, G10 frame rules, G12 symbol layer;
  // PE_SU_ABSORB_PLAN 28, user decision 2026-11-25: one set, used by one Protocol Block at a
  // time). Reached through the unit's page 2 window: x_idx[7:6] the module, [5:0] its register.
  wire        su_xwe;
  wire [7:0]  su_xidx, su_xwd, su_xrd;
  wire [7:0]  xr_pulse, xr_frule, xr_sym;
  wire        su_frv, su_frs, su_fre, fr_drop, fr_rearm, fr_lev, su_qev;
  wire [7:0]  su_frd;
  wire [10:0] su_fridx;
  wire [1:0]  su_frln;
  wire [3:0]  fr_hit;
  wire        pl_txa, pl_txe, pl_rxf, pl_idle, p_drv, p_hold;
  wire [1:0]  p_val;
  wire        sy_sbv, sy_sb, sy_sync, sy_v, sy_req, sy_tv, sy_tb;
  wire [9:0]  sy_d;
  assign su_xrd = (su_xidx[7:6] == 2'd0) ? xr_pulse : (su_xidx[7:6] == 2'd1) ? xr_frule :
                  (su_xidx[7:6] == 2'd2) ? xr_sym : 8'd0;
  pe_pulse u_pulse (
      .clk(clk), .rst_n(rst_s), .clear(soft_rst),
      .x_we(su_xwe && su_xidx[7:6] == 2'd0), .x_addr(su_xidx[5:0]), .x_wd(su_xwd), .x_rd(xr_pulse),
      .tx_act(pl_txa), .tx_end(pl_txe), .rx_frame(pl_rxf), .idle_ok(pl_idle),
      .p_drv(p_drv), .p_val(p_val), .p_hold(p_hold)
  );
  pe_frule u_frule (
      .clk(clk), .rst_n(rst_s), .clear(soft_rst),
      .x_we(su_xwe && su_xidx[7:6] == 2'd1), .x_addr(su_xidx[5:0]), .x_wd(su_xwd), .x_rd(xr_frule),
      .rb_v(su_frv), .rb_d(su_frd), .rb_idx(su_fridx), .rf_start(su_frs), .rf_end(su_fre), .ln_v(1'b1), .ln(su_frln),
      .f_drop(fr_drop), .f_hit(fr_hit), .f_rearm(fr_rearm), .f_ln_ev(fr_lev)
  );
  pe_sym u_sym (
      .clk(clk), .rst_n(rst_s), .clear(soft_rst),
      .x_we(su_xwe && su_xidx[7:6] == 2'd2), .x_addr(su_xidx[5:0]), .x_wd(su_xwd), .x_rd(xr_sym),
      .sb_v(sy_sbv), .sb(sy_sb), .s_sync(sy_sync),
      .sy_v(sy_v), .sy_d(sy_d), .sy_err(), .sy_drop(),
      .st_req(sy_req), .st_bit_v(sy_tv), .st_bit(sy_tb), .st_fill()
  );
  always @(posedge clk or negedge rst_s)
    if (!rst_s) su_owner_q <= 1'b0;
    else su_owner_q <= su_owner[0];
  wire [4:0]  su_sel;
  wire [7:0]  su_rdata, su_out, su_oe, su_x, su_flip;
  wire [3:0]  su_fine;          // the pins of P0..P3 that take the Protocol Block's fine edges
  wire [1:0]  su_tsel;
  // The Protocol Block's pin value in the first half of its last clock (before its falling
  // edge flips su_x by su_flip): the pads show it one clock later, and pe_pad flips them at
  // the falling edge after that (PE_SU_ABSORB_PLAN 21.6).
  wire [7:0]  su_v1 = su_out ^ su_x ^ su_flip;
  // Protocol Block of core 1 (u_pblock1 below, G4 functions only): its port to its owner hart and
  // its pins, the same as core 0's.
  wire        su1_wr, su1_rd, su1_stall;
  wire [4:0]  su1_sel;
  wire [7:0]  su1_rdata, su1_out, su1_oe, su1_x, su1_flip;
  wire [7:0]  su1_v1 = su1_out ^ su1_x ^ su1_flip;
  // The two Protocol Blocks join the wired AND for each half clock on its own: a pin is low in
  // a half when either block drives it low in that half (pb_low1: first half, pb_low2: second
  // half, after each block's falling-edge flip). pe_pad flips at the falling edge the pins
  // whose value changes between the halves; an OR of the two flip masks would be wrong where
  // one block holds a pin low while the other moves it.
  wire [7:0]  pb_low1 = (su_oe & ~su_v1) | (su1_oe & ~su1_v1);
  wire [7:0]  pb_low2 = (su_oe & ~(su_v1 ^ su_flip)) | (su1_oe & ~(su1_v1 ^ su1_flip));
  wire [7:0]  pb_oe   = su_oe | su1_oe;
`ifdef LITE_NO_TG
  pe_core #(.TG(0)) u_core (
`else
  pe_core u_core (
`endif
      .clk     (clk),
      .rst_n   (rst_s),
      .soft_rst(soft_rst),
      .soft_rst_next(soft_rst_next),
      .run     (go[1:0] & ~{2{mb_busy}}),
      .start1  (start1),
      .fetch_addr(fetch_addr),
      .fetch_ins(prog_rdata),
      .pins_in (pins_s),
      .gpi     (gpi_s),
      .pin_out (core_pin_out),
      .pin_oe  (core_pin_oe),
      .pin_x   (core_pin_x),
      .gpo     (gpo),
      .in_empty(in_empty),
      .in_data (in_rdata),
      .in_pop  (in_pop),
      .out_full(out_full),
      .out_data(out_wdata),
      .out_push(out_push),
      .pin_empty(p10_empty),
      .pin_data (p10_rdata),
      .pin_pop  (p10_pop),
      .pout_full(p01_full),
      .pout_push(p01_push),
      // Core 1's harts and the two shift units join core 0's pad registers as further
      // drivers of the wired AND.
      .peer_low (c1_low | pb_low1),
      .peer_high(c1_high | (pb_oe & ~pb_low1)),
      .peer_oe  (c1_oe | pb_oe),
      .pb_oe    (pb_oe),
      .pb_flip  (pb_low1 ^ pb_low2),
      .other_low(c1_low),
      .own_low  (),
      .own_high (),
      .own_oe   (),
      .peer_gpo_we (c1_gpo_we),
      .peer_gpo    (c1_gpo_wd),
      .peer_sel_we (c1_sel_we),
      .peer_sel_pin(c1_sel_pin),
      .peer_sel_pol(c1_sel_pol),
      .peer_sel_oe (c1_sel_oe),
      .gpo_we   (),
      .gpo_wd   (),
      .sel_we   (),
      .sel_pin  (),
      .sel_pol  (),
      .sel_oe   (),
      .dm_req  (dm_req),
      .dm_we   (dm_we),
      .dm_addr (dm_addr),
      .dm_wdata(dm_wdata),
      .dm_x    (dm_x),
      .dm_page (dm_page),
      .dm_skip (dm_skip),
      .dm_io   (1'b0),
      .dm_io_rdata(8'd0),
      .dm_gnt  (dm_gnt),
      .dm_rdata(dm_rdata),
      .tx_busy (tx_busy),
      .rx_own   (rx_own),
      .rx_done  (rx_done),
      .rx_crc_ok(rx_crc_ok),
      .rx_len   (rx_len),
      .rx_arm   (core_rx_arm),
      .tx_start(core_eth_start),
      .tx_len  (core_eth_len),
      .cap_arm (core_arm),
      .cap_stop(core_stop),
      .halted  (halted[1:0]),
      .late    (late[1:0]),
      .pc0     (pc0),
      .pc1     (pc1),
      .inj_req (inj_req[0] && !mb_busy),
      .inj_hart(inj_hart),
      .inj_word(inj_word),
      .inj_ack (inj_ack[0]),
      .slot_o  (cslot[0]),
      .flags   (cflags[3:0]),
      .pel_fire    (pel_fire && !pel_fire_hart[1]),
      .pel_fire_hart(pel_fire_hart[0]),
      .pel_fire_pin(pel_fire_pin),
      .pel_fire_val(pel_fire_val),
      .pel_fire_oe (pel_fire_oe),
      .pel_busy    (pel_busy),
      .pel_arm     (pel_arm0),
      .pel_arm_hart(pel_arm_h0),
      .pel_arm_pin (pel_arm_p0),
      .pel_arm_val (pel_arm_v0),
      .pel_arm_off (pel_arm_o0),
      .pel_ref_pin (pel_ref_pin),
      .pel_ref_pol (pel_ref_pol),
      .pel_ref_oe  (pel_ref_oe),
      .dly_we      (dly_we0),
      .dly_sel     (dly_sel0),
      .dly_rcal    (dly_rcal0),
      .dly_rdata   (dly_rdata0),
      .su_own      ({su_owner[0], !su_owner[0]}),
      .su_wr       (su_wr),
      .su_rd       (su_rd),
      .su_sel      (su_sel),
      .su_rdata    (su_rdata),
      .su_stall    (su_stall)
  );

  // ---------------- core 1: harts 2 and 3 ----------------
  // Its ld/st map is that of core 0 in its own shared SRAM (u_shm1), without a frame
  // buffer rule (no line unit uses it). Its
  // line frame (rxarm, txframe) and capture instructions see idle units and start nothing; its pad
  // registers are not used (core 0 forms the pads from the drives of all four harts).
  wire        dm_req1, dm_we1, dm_gnt1, dm_x1;
  wire [1:0]  dm_page1;
  wire [7:0]  dm_addr1, dm_wdata1, dm_rdata1;
  wire        dm_ram1   = (dm_addr1[7:5] == 3'd0) || (dm_addr1 >= 8'hA0);
  wire [7:0]  fb_off1   = dm_addr1 - 8'h20;
  wire [9:0]  shm1_addr = dm_x1 ? {dm_page1, dm_addr1} : dm_ram1 ? {3'b000, dm_addr1[6:0]} : {2'b10, fb_off1};
  wire        c1_rx_arm, c1_eth_start, c1_cap_arm, c1_cap_stop;
  wire [7:0]  c1_eth_len, c1_pin_out, c1_pin_oe;
  wire [5:0]  c1_gpo;
`ifdef LITE_NO_TG1
  pe_core #(.TG(0)) u_core1 (
`elsif LITE_NO_TG
  pe_core #(.TG(0)) u_core1 (
`else
  pe_core u_core1 (
`endif
      .clk     (clk),
      .rst_n   (rst_s),
      .soft_rst(soft_rst),
      .soft_rst_next(soft_rst_next),
      .run     (go[3:2] & ~{2{mb_busy}}),
      .start1  (start3),
      .fetch_addr(fetch1),
      .fetch_ins(prog_rdata1),
      .pins_in (pins_s),
      .gpi     (gpi_s),
      .pin_out (c1_pin_out),
      .pin_oe  (c1_pin_oe),
      .pin_x   (),
      .gpo     (c1_gpo),
      .in_empty(in_empty1),
      .in_data (in_rdata1),
      .in_pop  (in_pop1),
      .out_full(out_full1),
      .out_data(out_wdata1),
      .out_push(out_push1),
      .pin_empty(p01_empty),
      .pin_data (p01_rdata),
      .pin_pop  (p01_pop),
      .pout_full(p10_full),
      .pout_push(p10_push),
      .peer_low (8'd0),
      .peer_high(8'd0),
      .peer_oe  (8'd0),
      .pb_oe    (8'd0),
      .pb_flip  (8'd0),
      .other_low(8'd0),
      .own_low  (c1_low),
      .own_high (c1_high),
      .own_oe   (c1_oe),
      .peer_gpo_we (1'b0),
      .peer_gpo    (6'd0),
      .peer_sel_we (1'b0),
      .peer_sel_pin(3'd0),
      .peer_sel_pol(1'b0),
      .peer_sel_oe (1'b0),
      .gpo_we   (c1_gpo_we),
      .gpo_wd   (c1_gpo_wd),
      .sel_we   (c1_sel_we),
      .sel_pin  (c1_sel_pin),
      .sel_pol  (c1_sel_pol),
      .sel_oe   (c1_sel_oe),
      .dm_req  (dm_req1),
      .dm_we   (dm_we1),
      .dm_addr (dm_addr1),
      .dm_wdata(dm_wdata1),
      .dm_x    (dm_x1),
      .dm_page (dm_page1),
      .dm_skip (1'b0),
      .dm_io   (1'b0),
      .dm_io_rdata(8'd0),
      .dm_gnt  (dm_gnt1),
      .dm_rdata(dm_rdata1),
      .tx_busy (1'b0),
      .rx_own   (1'b0),
      .rx_done  (1'b0),
      .rx_crc_ok(1'b0),
      .rx_len   (11'd0),
      .rx_arm   (c1_rx_arm),
      .tx_start(c1_eth_start),
      .tx_len  (c1_eth_len),
      .cap_arm (c1_cap_arm),
      .cap_stop(c1_cap_stop),
      .halted  (halted[3:2]),
      .late    (late[3:2]),
      .pc0     (pc2),
      .pc1     (pc3),
      .inj_req (inj_req[1] && !mb_busy),
      .inj_hart(inj_hart),
      .inj_word(inj_word),
      .inj_ack (inj_ack[1]),
      .slot_o  (cslot[1]),
      .flags   (cflags[7:4]),
      .pel_fire    (pel_fire && pel_fire_hart[1]),
      .pel_fire_hart(pel_fire_hart[0]),
      .pel_fire_pin(pel_fire_pin),
      .pel_fire_val(pel_fire_val),
      .pel_fire_oe (pel_fire_oe),
      .pel_busy    (pel_busy || pel_arm0),
      .pel_arm     (pel_arm1),
      .pel_arm_hart(pel_arm_h1),
      .pel_arm_pin (pel_arm_p1),
      .pel_arm_val (pel_arm_v1),
      .pel_arm_off (pel_arm_o1),
      .pel_ref_pin (c1_ref_pin),
      .pel_ref_pol (c1_ref_pol),
      .pel_ref_oe  (c1_ref_oe),
      .dly_we      (dly_we1),
      .dly_sel     (dly_sel1),
      .dly_rcal    (dly_rcal1),
      .dly_rdata   (dly_rdata1),
      .su_own      ({su_owner[1], !su_owner[1]}),
      .su_wr       (su1_wr),
      .su_rd       (su1_rd),
      .su_sel      (su1_sel),
      .su_rdata    (su1_rdata),
      .su_stall    (su1_stall)
  );

  wire [15:0] fb_rdata;
  wire        shm_wfull, shm_swr, shm_lhit, shm_steal;
  // Shift unit of core 0 (pe_pblock, branch int7, docs/pblock.md), used by the hart the host names
  // with SU_OWN (0x46) bit 0. The data of pbwrite is rd (dm_wdata of core 0). Its inputs are the
  // two synchronizer stages of the protocol pins; its pin flip-flops join the wired AND of
  // core 0's pad registers above (one more clock to the pads, as for a hart's write). Soft
  // reset clears it; an SRAM self test leaves it alone (no hart executes then).
  pe_pblock u_pblock (
      .clk     (clk),
      .rst_n   (rst_s),
      .clear   (soft_rst),
      .page_clr(su_owner[0] != su_owner_q),
      .x_we    (su_xwe),
      .x_idx   (su_xidx),
      .x_wd    (su_xwd),
      .x_rd    (su_xrd),
      .fr_v    (su_frv),
      .fr_d    (su_frd),
      .fr_idx  (su_fridx),
      .fr_start(su_frs),
      .fr_end  (su_fre),
      .fr_ln   (su_frln),
      .fr_drop (fr_drop),
      .fr_hit  (fr_hit),
      .fr_rearm(fr_rearm),
      .fr_lev  (fr_lev),
      .fr_now  (su_frnow),
      .q_ev    (su_qev),
      .pl_tx_act(pl_txa),
      .pl_tx_end(pl_txe),
      .pl_rx_frame(pl_rxf),
      .pl_idle_ok(pl_idle),
      .p_drv   (p_drv),
      .p_val   (p_val),
      .p_hold  (p_hold),
      .sb_v    (sy_sbv),
      .sb      (sy_sb),
      .s_sync  (sy_sync),
      .sy_v    (sy_v),
      .sy_d    (sy_d),
      .st_req  (sy_req),
      .sl_v    (sy_tv),
      .sl_b    (sy_tb),
      .wr      (su_wr),
      .rd      (su_rd),
      .sel     (su_sel),
      .wdata   (dm_wdata),
      .rdata   (su_rdata),
      .stall   (su_stall),
      .pins_in (su_pin_s),
      .pins_pre(su_pin_m),
      .pins_fin(su_pin_fs),
      .pin_out (su_out),
      .pin_oe  (su_oe),
      .pin_x   (su_x),
      .pin_flip(su_flip),
      .fine_pins(su_fine),
      .fine_tsel(su_tsel),
      // line mode (G1 to G3, PE_SU_ABSORB_PLAN 31.1): LINE_W writes the settings; FRAME_TX and
      // txframe start a frame here when the settings take frames from the buffer (lm_tx), RX_ARM
      // and rxarm arm a receive into it (lm_rx); the buffer is reached through the line-unit
      // ports of the shared SRAM (u_shm), as the old line units reach it.
      .cfg_we  (su_cfg_we),
      .cfg_hold(l_busy || rx_own),   // no switch while a unit feeds a frame or a receive holds the buffer
      .cfg_sel (su_cfg_sel),
      .cfg_d   (su_cfg_d),
      .fb_go   (line_go),
      .fb_len  (line_len),
      .fb_raddr(su_fbraddr),
      .fb_rdata(fb_rdata),
      .fb_hit  (shm_lhit),
      .fb_busy (su_fbbusy),
      .fb_we   (su_fbwe),
      .fb_waddr(su_fbwaddr),
      .fb_wdata(su_fbwdata),
      .fb_wbusy(shm_wfull),
      .rx_start(rx_take_lm || (su_rxarm && su_fre && fr_drop)),   // a dropped frame: start over
      .rx_on   (su_rxarm),   // done holds the frame until RX_ARM arms again
      .rx_len  (su_rxlen),
      .crc_ok  (su_crcok),
      .lm_tx   (lm_tx),
      .lm_rx   (lm_rx),
      .rx_lock (su_rxlock),
      .rx_eok  (su_rxeok)
  );

  // Shift unit of core 1 (pe_pblock with ADV 0: the G4 functions, docs/pblock.md), used by the hart of
  // core 1 that SU_OWN bit 1 names; the data of pbwrite is dm_wdata1. Its pin inputs are core 0's
  // unit's, and its pins join the wired AND above. It has no page 1, 2 or 3, so no sub-module
  // and no page reset; it has no line mode (the frame buffer and LINE_W are core 0's) and does
  // not drive the delay lines' fine taps (fine_pins: core 0's unit only), so its edges come on
  // the half-clock grid. ADV 0 refuses the settings of these functions and sets cfg_late
  // (pe_pblock.v adv0_rej). Soft reset clears it.
  pe_pblock #(.ADV(0)) u_pblock1 (
      .clk     (clk),
      .rst_n   (rst_s),
      .clear   (soft_rst),
      .page_clr(1'b0),
      .x_we    (),
      .x_idx   (),
      .x_wd    (),
      .x_rd    (8'd0),
      .fr_v    (),
      .fr_d    (),
      .fr_idx  (),
      .fr_start(),
      .fr_end  (),
      .fr_ln   (),
      .fr_drop (1'b0),
      .fr_hit  (4'd0),
      .fr_rearm(1'b0),
      .fr_lev  (1'b0),
      .fr_now  (),
      .q_ev    (),
      .pl_tx_act(),
      .pl_tx_end(),
      .pl_rx_frame(),
      .pl_idle_ok(),
      .p_drv   (1'b0),
      .p_val   (2'd0),
      .p_hold  (1'b0),
      .sb_v    (),
      .sb      (),
      .s_sync  (),
      .sy_v    (1'b0),
      .sy_d    (10'd0),
      .st_req  (),
      .sl_v    (1'b0),
      .sl_b    (1'b0),
      .wr      (su1_wr),
      .rd      (su1_rd),
      .sel     (su1_sel),
      .wdata   (dm_wdata1),
      .rdata   (su1_rdata),
      .stall   (su1_stall),
      .pins_in (su_pin_s),
      .pins_pre(su_pin_m),
      .pins_fin(su_pin_fs),
      .pin_out (su1_out),
      .pin_oe  (su1_oe),
      .pin_x   (su1_x),
      .pin_flip(su1_flip),
      .fine_pins(),
      .fine_tsel(),
      .cfg_we  (1'b0),
      .cfg_hold(1'b0),
      .cfg_sel (4'd0),
      .cfg_d   (8'd0),
      .fb_go   (1'b0),
      .fb_len  (8'd0),
      .fb_raddr(),
      .fb_rdata(16'd0),
      .fb_hit  (1'b0),
      .fb_busy (),
      .fb_we   (),
      .fb_waddr(),
      .fb_wdata(),
      .fb_wbusy(1'b0),
      .rx_start(1'b0),
      .rx_on   (1'b0),
      .rx_len  (),
      .crc_ok  (),
      .lm_tx   (),
      .lm_rx   (),
      .rx_lock (),
      .rx_eok  (),
      .cfg_late()
  );

  // Shared SRAM of the core (pe_shm, one 512 x 16 macro): data memory and frame buffer
  // for ld/st, shared by both harts, so one hart can hand bytes to the other. Soft reset
  // keeps its contents, like the program memory; the first 128 clocks after rst_n write
  // 0 to the data memory and the frame buffer, which were reset flip-flops before. The
  // host reads and writes it through DATA_R/DATA_W (ld/st addresses; DATA_W only while
  // both harts are stopped), FRAME_W and CAP_R. The line units read the frame through a
  // four-word cache and write it through a four-word queue. steal_s: a hart waited a
  // tick because the host or a line unit had the SRAM at its edge (STATUS byte 6 bit 5).
  reg         l_busy_q, steal_s;
  wire [5:0]  l_r6    = su_fbraddr;
  wire        lw_we   = su_fbwe;
  wire [5:0]  lw_a6   = su_fbwaddr;
  wire [15:0] lw_data = su_fbwdata;
  wire [8:0]  shm_sword;
  wire        x_req, x_we, p_req;
  wire [8:0]  x_word, p_word;
  wire [15:0] x_wdata, x_bm, x_rdata;
  pe_shm u_shm (
      .clk    (clk),
      .rst_n  (rst_s),
      .clear  (soft_rst),
      .h_req  (shm_hreq),
      .h_we   (dm_we),
      .h_addr (shm_addr),
      .h_wdata(dm_wdata),
      .h_gnt  (dm_gnt),
      .h_rdata(dm_rdata),
      .x_req  (x_req && !x_core),
      .x_we   (x_we),
      .x_word (x_word),
      .x_wdata(x_wdata),
      .x_bm   (x_bm),
      .x_rdata(x_rdata0),
      .p_req  (p_req && !x_core),
      .p_word (p_word),
      .l_start(l_busy && !l_busy_q),
      .l_sw   (su_fbbusy ? {3'b100, su_fbraddr} : 9'h100),
      .l_busy (l_busy),
      .l_raddr({3'b100, l_r6}),
      .l_rdata(fb_rdata),
      .l_hit  (shm_lhit),
      .w_we   (lw_we),
      .w_a6   (lw_a6),
      .w_data (lw_data),
      .w_full (shm_wfull),
      .w_pend (shm_wpend),
      .s_wr   (shm_swr),
      .s_word (shm_sword),
      .steal  (shm_steal),
      .bist_en  (mb_en[1]),
      .bist_hold(mb_hold[1]),
      .bist_men (mb_men[1]),
      .bist_wen (mb_wen[1]),
      .bist_ren (mb_ren[1]),
      .bist_addr(mb_addr1[8:0]),
      .bist_din (mb_din1),
      .bist_dout(mb_dout1)
  );

  // Shared SRAM of core 1: the same map, no line unit (its frame buffer area is plain
  // memory for ldx/stx and ld/st 0x20 to 0x9F), host DATA_W/DATA_R 0x16/0x17.
  wire [15:0] l_unused1;
  wire        shm1_steal, w_unused1, wp_unused1, s_unused1, lh_unused1;
  wire [8:0]  sw_unused1;
  assign x_rdata = x_core ? x_rdata1 : x_rdata0;
  pe_shm #(.LINE(0)) u_shm1 (
      .clk    (clk),
      .rst_n  (rst_s),
      .clear  (soft_rst),
      .h_req  (dm_req1),
      .h_we   (dm_we1),
      .h_addr (shm1_addr),
      .h_wdata(dm_wdata1),
      .h_gnt  (dm_gnt1),
      .h_rdata(dm_rdata1),
      .x_req  (x_req && x_core),
      .x_we   (x_we),
      .x_word (x_word),
      .x_wdata(x_wdata),
      .x_bm   (x_bm),
      .x_rdata(x_rdata1),
      .p_req  (p_req && x_core),
      .p_word (p_word),
      .l_start(1'b0),
      .l_sw   (9'd0),
      .l_busy (1'b0),
      .l_raddr(9'd0),
      .l_rdata(l_unused1),
      .l_hit  (lh_unused1),
      .w_we   (1'b0),
      .w_a6   (6'd0),
      .w_data (16'd0),
      .w_full (w_unused1),
      .w_pend (wp_unused1),
      .s_wr   (s_unused1),
      .s_word (sw_unused1),
      .steal  (shm1_steal),
      .bist_en  (mb_en[4]),
      .bist_hold(mb_hold[4]),
      .bist_men (mb_men[4]),
      .bist_wen (mb_wen[4]),
      .bist_ren (mb_ren[4]),
      .bist_addr(mb_addr4[8:0]),
      .bist_din (mb_din4),
      .bist_dout(mb_dout4)
  );
  always @(posedge clk or negedge rst_s) begin
    if (!rst_s) begin
      l_busy_q <= 1'b0;
      steal_s  <= 1'b0;
    end else begin
      l_busy_q <= l_busy;
      if (soft_rst) steal_s <= 1'b0;
      else if (shm_steal || shm1_steal) steal_s <= 1'b1;
    end
  end
  assign su_rxend = su_rxarm && ((su_fre && !fr_drop) || su_qev);
  // Receive of the Protocol Block into the buffer (lm_rx): armed by RX_ARM or rxarm, ended by
  // the unit's frame end (EDGE emode 2 or 3: the receive frame ends; docs/pblock.md "Line mode"),
  // cancelled by RX_ARM 0 or a soft reset (arm and cancel both clear done). Its frame end reports
  // done (RX_STATUS, rxwait), unless a frame rule dropped the frame (G10, for example an address
  // filter): then the receive stays armed and the next frame starts over at buffer word 0.
  always @(posedge clk or negedge rst_s) begin
    if (!rst_s) begin
      su_rxarm  <= 1'b0;
      su_rxdone <= 1'b0;
    end else if (soft_rst || rx_cancel || !lm_rx) begin
      su_rxarm  <= 1'b0;
      su_rxdone <= 1'b0;
    end else if (rx_take_lm) begin
      su_rxarm  <= 1'b1;
      su_rxdone <= 1'b0;
    end else if (rx_void) begin
      // a request not taken (EDGE emode 0 or 1, transmit, capture) with nothing armed: done is
      // cleared, nothing is armed (4f commits 5 and 6)
      su_rxdone <= 1'b0;
    end else if (su_rxend) begin
      su_rxarm  <= 1'b0;
      su_rxdone <= 1'b1;
    end
  end

  // Predictive launcher: learns the period of a host clock pin and changes a pin at a
  // programmed offset from the next predicted edge.
  pe_pel u_pel (
      .clk      (clk),
      .rst_n    (rst_s),
      .soft_rst (soft_rst),
      .pins_sync(pins_s),
      .ref_pin  (pel_ref_pin),
      .ref_pol  (pel_ref_pol),
      .arm      (pel_arm),
      .arm_hart (pel_arm_hart),
      .arm_pin  (pel_arm_pin),
      .arm_val  (pel_arm_val),
      .arm_oe   (pel_ref_oe),
      .arm_off  (pel_arm_off),
      .fire     (pel_fire),
      .fire_hart(pel_fire_hart),
      .fire_pin (pel_fire_pin),
      .fire_val (pel_fire_val),
      .fire_oe  (pel_fire_oe),
      .busy     (pel_busy),
      .locked   (pel_locked),
      .err      (pel_err),
      .period_q (pel_period)
  );

  // Host FIFO commands go to the core hcore names (FIFO_W/R 0x20/0x21 core 0, 0x22/0x23
  // core 1); uo_out[1] stays core 0's "data ready".
  assign in_push  = h_in_push && !hcore;
  assign in_push1 = h_in_push && hcore;
  assign out_pop  = h_out_pop && !hcore;
  assign out_pop1 = h_out_pop && hcore;

  pe_fifo u_in_fifo (
      .clk  (clk),
      .rst_n(rst_s),
      .clear(soft_rst),
      .push (in_push),
      .din  (in_wdata),
      .pop  (in_pop),
      .dout (in_rdata),
      .empty(in_empty),
      .full (in_full),
      .count(in_count)
  );

  pe_fifo u_out_fifo (
      .clk  (clk),
      .rst_n(rst_s),
      .clear(soft_rst),
      .push (out_push),
      .din  (out_wdata),
      .pop  (out_pop),
      .dout (out_rdata),
      .empty(out_empty),
      .full (out_full),
      .count(out_count)
  );

  pe_fifo u_in_fifo1 (
      .clk  (clk),
      .rst_n(rst_s),
      .clear(soft_rst),
      .push (in_push1),
      .din  (in_wdata),
      .pop  (in_pop1),
      .dout (in_rdata1),
      .empty(in_empty1),
      .full (in_full1),
      .count(in_count1)
  );

  pe_fifo u_out_fifo1 (
      .clk  (clk),
      .rst_n(rst_s),
      .clear(soft_rst),
      .push (out_push1),
      .din  (out_wdata1),
      .pop  (out_pop1),
      .dout (out_rdata1),
      .empty(out_empty1),
      .full (out_full1),
      .count(out_count1)
  );

  // Peer FIFOs between the cores (txp of one core, rxp of the other), four bytes each.
  pe_fifo u_p01 (
      .clk  (clk),
      .rst_n(rst_s),
      .clear(soft_rst),
      .push (p01_push),
      .din  (out_wdata),
      .pop  (p01_pop),
      .dout (p01_rdata),
      .empty(p01_empty),
      .full (p01_full),
      .count(p01_count)
  );

  pe_fifo u_p10 (
      .clk  (clk),
      .rst_n(rst_s),
      .clear(soft_rst),
      .push (p10_push),
      .din  (out_wdata1),
      .pop  (p10_pop),
      .dout (p10_rdata),
      .empty(p10_empty),
      .full (p10_full),
      .count(p10_count)
  );

  // Capture memory: a second SRAM macro of the same type, 512 entries, for the deep and
  // the default capture alike. Only the capture writes it and only the host reads it
  // (CAP_R with bit 7 of the address, or a word that holds a default-mode entry).
  pe_progmem u_capmem (
      .clk  (clk),
      .we   (capmem_we),
      .addr (capmem_addr),
      .wdata(capmem_wdata),
      .rdata(capmem_rdata),
      .bist_en  (mb_en[2]),
      .bist_hold(mb_hold[2]),
      .bist_men (mb_men[2]),
      .bist_wen (mb_wen[2]),
      .bist_ren (mb_ren[2]),
      .bist_addr(mb_addr2[8:0]),
      .bist_din (mb_din2)
  );

  assign fb_ok = cap_fb_ok && !(su_rxarm && su_rxlock);   // rx_lock: TXBASE bit 6 (4c M2)

  pe_capture u_capture (
      .clk     (clk),
      .rst_n   (rst_s),
      .clear   (soft_rst),
      .pins    (pins_s),
      .mask    (cap_mask),
      .prescale(cap_prescale),
      .deep    (cap_deep),
      .pre     (cap_pre),
      .tmask   (cap_tmask),
      .tval    (cap_tval),
      .tedge   (cap_tedge),
      .arm     ((host_arm || core_arm) && !rx_own),
      .stop    (host_stop || core_stop),
      // A transmitter owns the frame buffer while busy: it reads the frame, and neither
      // the host nor a store may write it, and a default capture pauses.
      .ext_busy(tx_busy),
      .fb_ok   (cap_fb_ok),
      .fbw     (shm_swr && shm_sword[8:6] == 3'b100),
      .fbw_word(shm_sword[5:0]),
      .draddr  (cap_draddr),
      .vaddr   (cap_draddr[5:0]),
      .view    (cap_view),
      .mem_we  (capmem_we),
      .mem_addr(capmem_addr),
      .mem_wdata(capmem_wdata),
      .count   (cap_count),
      .state   (cap_state),
      .deep_on (cap_deep_on),
      .trig    (cap_trig),
      .tpos    (cap_tpos)
  );

  pe_hostif u_host (
      .clk         (clk),
      .rst_n       (rst_s),
      .sck         (ui_in[0]),
      .cs_n        (ui_in[1]),
      .mosi        (ui_in[2]),
      .miso        (miso),
      .run         (run),
      .soft_rst    (soft_rst),
      .soft_rst_next(soft_rst_next),
      .start1      (start1),
      .start3      (start3),
      .hcore       (hcore),
      .x_core      (x_core),
      .prog_addr   (prog_addr),
      .prog_raddr  (prog_raddr),
      .prog_we     (prog_we),
      .prog_wdata  (prog_wdata),
      .prog_rdata  (hcore ? prog_rdata1 : prog_rdata),
      .prog_rd     (prog_rd),
      .x_req       (x_req),
      .x_we        (x_we),
      .x_word      (x_word),
      .x_wdata     (x_wdata),
      .x_bm        (x_bm),
      .x_rdata     (x_rdata),
      .p_req       (p_req),
      .p_word      (p_word),
      .fb_ok       (fb_ok),
      .steal       (steal_s),
      .in_push     (h_in_push),
      .in_data     (in_wdata),
      .in_full     (hcore ? in_full1 : in_full),
      .in_count    (in_count),
      .in_count1   (in_count1),
      .out_count1  (out_count1),
      .out_data    (hcore ? out_rdata1 : out_rdata),
      .out_empty   (hcore ? out_empty1 : out_empty),
      .out_pop     (h_out_pop),
      .out_count   (out_count),
      .cap_mask    (cap_mask),
      .cap_prescale(cap_prescale),
      .cap_arm     (host_arm),
      .cap_stop    (host_stop),
      .cap_deep    (cap_deep),
      .cap_pre     (cap_pre),
      .cap_tmask   (cap_tmask),
      .cap_tval    (cap_tval),
      .cap_tedge   (cap_tedge),
      .cap_addr    (cap_addr),
      .cap_draddr  (cap_draddr),
      .cap_drdata  (capmem_rdata),
      .cap_view    (cap_view),
      .cap_count   (cap_count),
      .cap_state   (cap_state),
      .cap_deep_on (cap_deep_on),
      .cap_trig    (cap_trig),
      .cap_tpos    (cap_tpos),
      .frame_we      (frame_we),
      .frame_wdata   (frame_wdata),
      .tx_len     (tx_len),
      .tx_start   (tx_start),
      .tx_busy    (tx_busy),
      .rx_arm      (rx_arm_req),
      .rx_cancel   (rx_cancel),
      .rx_own      (rx_own),
      .rx_done     (rx_done),
      .rx_crc_ok   (rx_crc_ok),
      .rx_len      (rx_len),
      .halted      (halted),
      .late        (late),
      .pc0         (pc0),
      .pc1         (pc1),
      .pc2         (pc2),
      .pc3         (pc3),
      .pel_locked  (pel_locked),
      .pel_err     (pel_err),
      .pel_period  (pel_period[15:0]),
      .cont_in     (cont_q),
      .cont_take   (cont_take),
      .dbg_we      (dbg_we),
      .dbg_addr    (dbg_addr),
      .dbg_wdata   (dbg_wdata),
      .dbg_rdata   (dbg_rdata),
      .mb_start    (mb_start),
      .mb_cfg      (mb_cfg),
      .mb_idx      (mb_idx),
      .mb_byte     (mb_byte),
      .mb_busy     (mb_busy),
      .su_owner    (su_owner),
      .lw_we       (su_cfg_we),
      .lw_sel      (su_cfg_sel),
      .lw_d        (su_cfg_d)
  );

  wire [7:0] core_pad = core_pin_out ^ core_pin_x;   // both flip-flops, changing at different edges
  wire [7:0] pad_out = core_pad;
  wire [7:0] pad_oe  = core_pin_oe;

  // v2 C2: pin contention flags (GATE/v2_20261220/SPEC_C1_C2.md). cont[i] is set when the chip
  // has driven pin i high (pad_oe and pad_out 1) for the two clocks that decide the
  // synchronized level pins_s (hi_d2: the drive the sampled pad level came from, hi_d3: one
  // clock before, so a pad path delay under one clock never flags a drive change), and that
  // level is 0. Sticky; the host command CONT_R (0x35) reads the flags and clears them (a
  // set in the same clock stays); reset and soft reset clear them.
  reg [7:0] hi_d1, hi_d2, hi_d3, cont_r;
  always @(posedge clk or negedge rst_s) begin
    if (!rst_s) begin
      hi_d1 <= 8'd0; hi_d2 <= 8'd0; hi_d3 <= 8'd0; cont_r <= 8'd0;
    end else if (soft_rst) begin
      hi_d1 <= 8'd0; hi_d2 <= 8'd0; hi_d3 <= 8'd0; cont_r <= 8'd0;
    end else begin
      hi_d1  <= pad_oe & pad_out;
      hi_d2  <= hi_d1;
      hi_d3  <= hi_d2;
      cont_r <= (cont_r & ~{8{cont_take}}) | (hi_d2 & hi_d3 & ~pins_s);
    end
  end
  assign cont_q = cont_r;

  // Delay lines of P0 to P3 (branch int5 part D1, docs/dly.md): the output bit and the
  // enable of a pin go through two lines on the same tap, the input through a third, in
  // front of the synchronizers above. Bypassed after reset and soft reset, and whenever
  // the calibration value is out of range. dlyw writes rd, which a core gives on dm_wdata.
  wire [3:0] dly_out, dly_oe;
  pe_dly u_dly (
      .clk     (clk),
      .rst_n   (rst_s),
      .soft_rst(soft_rst),
      .we0     (dly_we0),
      .sel0    (dly_sel0),
      .wdata0  (dm_wdata),
      .rcal0   (dly_rcal0),
      .rdata0  (dly_rd0),
      .we1     (dly_we1),
      .sel1    (dly_sel1),
      .wdata1  (dm_wdata1),
      .rcal1   (dly_rcal1),
      .rdata1  (dly_rd1),
      // fine edges: the Protocol Block's (G4 tap address)
      .fine_pins(su_fine),
      .fine_tsel(su_tsel),
      .out_in  (pad_out[3:0]),
      .oe_in   (pad_oe[3:0]),
      .out_dly (dly_out),
      .oe_dly  (dly_oe),
      .pin_in  (uio_in[3:0]),
      .pin_dly (pin_dly)
  );
  assign uio_out = {pad_out[7:4], dly_out};
  assign uio_oe  = {pad_oe[7:4], dly_oe};

  // uo_out[7:2]: gpo.
  assign uo_out = {gpo, !out_empty, miso};

  // cap_addr[8:6] only matter to the deep memory, which takes cap_draddr.
  wire _unused = &{ena, mb_done_unused, prog_addr, cap_addr[8:6], frame_we, frame_wdata, shm_lhit, c1_rx_arm, c1_eth_start, c1_eth_len,
                   c1_cap_arm, c1_cap_stop, c1_pin_out, c1_pin_oe, c1_gpo, c1_ref_pin, c1_ref_pol, c1_ref_oe,
                   l_unused1, lh_unused1, w_unused1, wp_unused1, s_unused1, sw_unused1, p01_count,
                   p10_count, 1'b0};

endmodule
