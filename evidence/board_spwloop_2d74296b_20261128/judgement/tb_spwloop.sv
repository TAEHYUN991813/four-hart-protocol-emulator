// 칩(우리 RTL)과 SpaceWire Light(제3자 LGPL 코덱, 시험 장비 역할)를 D/S 엇갈림으로 잇고 호스트 SPI 로 펌웨어를 올려 L1 링크와 C1 패킷 대조를 xsim 으로 재는 4a 예측 tb
`timescale 1ns / 1ps
`default_nettype none

// PATH 0: the old path (pe_spw: D/S out on uo[6:7], in on ui[6:7]; firmware spw.pe, ETH_CFG 0x60),
//         used to check this bench itself against a unit that passed its own tests.
// PATH 1: the Protocol Block path (spw_pb.pe: D = P4 out, S = P5 out, D = P6 in, S = P7 in).
module tb_spwloop;
  parameter integer PATH = 0;
  parameter string  MEM = "spw_old.mem";
  parameter integer NWORDS = 229;
  parameter integer HART1 = 187;
  parameter integer MODE = 1;       // chip LinkStart; the peer runs AutoStart
  parameter integer RUNL = 'h40;    // spw.pe RUNL 0x40 as boot_node; spw_pb.pe: 0 = 10 Mbit/s
  parameter integer NPKT = 8;
  parameter integer SEED = 1127;
  parameter integer RXBITS = 11;     // peer receive FIFO 2^RXBITS bytes (F1 uses 6: 64 bytes, so its credit runs out)
  parameter integer TEST = 0;        // 0: L1 + C1, 1: L1 + F1, 2: L1 + E1, 3: L1 + E1b (bit-aligned flip of D2 in a 0x00 character)

  reg clk = 0, pclk = 0;
  always #10 clk = ~clk;            // chip 50 MHz
  always #8.333 pclk = ~pclk;       // peer 60 MHz (a multiple of 10 MHz, asynchronous to the chip)

  reg rst_n = 0, prst = 1;
  reg [7:0] ui = 8'b0000_0010;      // SCK 0, CS_N 1, MOSI 0
  wire [7:0] uo_out, uio_out, uio_oe;
  reg  [7:0] ext_oe = 0, ext_out = 0;
  wire [7:0] bus = (uio_out & uio_oe) | (ext_out & ext_oe & ~uio_oe) | (~uio_oe & ~ext_oe);

  // peer (SpaceWire Light spwstream)
  wire p_do, p_so, p_di, p_si;
  reg  p_txw = 0, p_txf = 0, p_rxr = 0, p_auto = 1, p_start = 0, p_dis = 0;
  reg  [7:0] p_txd = 0;
  wire p_txrdy, p_rxv, p_rxf, p_started, p_conn, p_run, p_edisc, p_epar, p_eesc, p_ecred;
  wire [7:0] p_rxd;
  wire [1:0] p_ctrl_out; wire [5:0] p_time_out; wire p_tick_out, p_txhalff, p_rxhalff;

  spwstream #(.sysfreq(60.0e6), .rxfifosize_bits(RXBITS), .txfifosize_bits(11)) peer (
      .clk(pclk), .rxclk(pclk), .txclk(pclk), .rst(prst), .autostart(p_auto), .linkstart(p_start), .linkdis(p_dis),
      .txdivcnt(8'd5), .tick_in(1'b0), .ctrl_in(2'b00), .time_in(6'd0),
      .txwrite(p_txw), .txflag(p_txf), .txdata(p_txd), .txrdy(p_txrdy), .txhalff(p_txhalff),
      .tick_out(p_tick_out), .ctrl_out(p_ctrl_out), .time_out(p_time_out),
      .rxvalid(p_rxv), .rxhalff(p_rxhalff), .rxflag(p_rxf), .rxdata(p_rxd), .rxread(p_rxr),
      .started(p_started), .connecting(p_conn), .running(p_run),
      .errdisc(p_edisc), .errpar(p_epar), .erresc(p_eesc), .errcred(p_ecred),
      .spw_di(p_di), .spw_si(p_si), .spw_do(p_do), .spw_so(p_so));

  // D/S crossed: chip TX -> peer RX, peer TX -> chip RX
  wire c_d = PATH ? bus[4] : uo_out[6];
  wire c_s = PATH ? bus[5] : uo_out[7];
  assign p_di = c_d;
  assign p_si = c_s;
  reg inj = 0;                      // E1: the peer's D is inverted while inj is 1 (one bit time: a parity error at the chip)
  wire p_do_l = p_do ^ inj;
  reg inj_s = 0;                    // E1b (TEST 3): S inverted together with D for one bit cell = one data bit flipped
  wire p_so_l = p_so ^ inj_s;
  wire [7:0] ui_in = PATH ? ui : {p_so_l, p_do_l, ui[5:0]};
  always @(*) begin
    if (PATH) begin ext_oe = 8'b1100_0000; ext_out = {p_so_l, p_do_l, 6'd0}; end
    else begin ext_oe = 8'd0; ext_out = 8'd0; end
  end

  tt_um_taehyun9999_protocol_emulator user_project (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(bus), .uio_out(uio_out), .uio_oe(uio_oe),
      .ena(1'b1), .clk(clk), .rst_n(rst_n));

  // ---- host SPI (test.py Bench.xfer: SPI_HALF 5 clocks, mode 0, MSB first, MISO on uo_out[0])
  localparam integer SPI_HALF = 5;
  byte unsigned tx[$], rx[$];
  task automatic halfw; repeat (SPI_HALF) @(posedge clk); endtask
  task automatic xfer;
    byte unsigned v;
    rx.delete();
    ui[1] = 0; halfw();
    foreach (tx[i]) begin
      v = 0;
      for (int b = 7; b >= 0; b--) begin
        ui[2] = tx[i][b]; halfw();
        v = {v[6:0], uo_out[0]};
        ui[0] = 1; halfw(); ui[0] = 0; halfw();
      end
      rx.push_back(v);
    end
    ui[1] = 1; halfw();
  endtask
  task automatic cmd(input byte unsigned a, input byte unsigned b = 8'hFF, input byte unsigned c = 8'hFF, input byte unsigned d = 8'hFF, input int n = 2);
    tx.delete(); tx.push_back(a);
    if (n > 1) tx.push_back(b);
    if (n > 2) tx.push_back(c);
    if (n > 3) tx.push_back(d);
    xfer();
  endtask

  logic [15:0] mem [0:1023];
  int chip_state, nerr, lerr, npkt;
  task automatic read_state;   // DATA_R 0x13, address 0x02, 10 bytes: STATE .. NPKT (spw.pe / spw_pb.pe)
    tx.delete(); tx.push_back(8'h13); tx.push_back(8'h02); repeat (10) tx.push_back(8'h00);
    xfer();
    chip_state = rx[2]; nerr = rx[9]; lerr = rx[10]; npkt = rx[11];
  endtask

  // ---- peer side helpers
  byte unsigned sent[$], got[$];
  int got_ends = 0;
  reg hold = 0;                     // F1: the peer stops reading its receive FIFO
  always @(posedge pclk) begin
    p_rxr <= !hold;
    if (p_rxv && p_rxr) begin
      if (p_rxf) begin got.push_back(p_rxd[0] ? 8'hEE : 8'hE0); got_ends++; end   // EEP / EOP markers in the log
      else got.push_back(p_rxd);
    end
  end
  task automatic peer_send(input byte unsigned d, input bit flag);
    @(posedge pclk); while (!p_txrdy) @(posedge pclk);
    p_txw <= 1; p_txf <= flag; p_txd <= d; @(posedge pclk); p_txw <= 0;
  endtask

  // ---- error counters of the peer (any in Run is a finding)
  int n_epar = 0, n_edisc = 0, n_eesc = 0, n_ecred = 0;
  always @(posedge pclk) begin
    n_epar += p_epar; n_edisc += p_edisc; n_eesc += p_eesc; n_ecred += p_ecred;
  end

  int seed = SEED;
  real t_boot, t_run;
  initial begin
    $readmemh(MEM, mem);
    repeat (5) @(posedge clk); rst_n = 1; prst = 1;
    repeat (20) @(posedge pclk); prst = 0;
    repeat (5) @(posedge clk);
    // boot (boot_node / boot_node_pb)
    if (PATH == 0) cmd(8'h42, 8'h60);
    cmd(8'h01, 8'h00);
    tx.delete(); tx.push_back(8'h10); tx.push_back(8'h00);
    for (int i = 0; i < NWORDS; i++) begin tx.push_back(mem[i][15:8]); tx.push_back(mem[i][7:0]); end
    xfer();
    if (HART1 > 255) cmd(8'h02, HART1 >> 8, HART1 & 8'hFF, 8'hFF, 3); else cmd(8'h02, HART1);
    cmd(8'h01, 8'h04);
    cmd(8'h12, 8'h00, MODE, RUNL, 4);
    cmd(8'h01, 8'h03);
    t_boot = $realtime;
    $display("TBINFO boot done t=%0.1f us (PATH %0d, %0d words, hart1 %0d)", t_boot / 1000.0, PATH, NWORDS, HART1);
    // L1: both in Run
    fork
      begin : wait_run
        forever begin
          read_state();
          if (chip_state == 5 && p_run) begin t_run = $realtime; disable wait_run; end
          #2000;
        end
      end
      begin #400000; end
    join_any
    disable fork;
    if (!(chip_state == 5 && p_run)) begin
      $display("TBRESULT L1 FAIL chip state %0d peer started %0b connecting %0b running %0b", chip_state, p_started, p_conn, p_run);
      $finish;
    end
    $display("TBRESULT L1 RUN chip and peer in Run %0.1f us after boot", (t_run - t_boot) / 1000.0);
    if (TEST == 1) begin
      // F1: the peer holds its 64-byte receive FIFO; one 200-byte packet to the chip, which echoes it.
      // The chip may send only what the peer's FCTs allowed: no credit error on either side, the
      // chip stalls; when the peer reads again the rest arrives and the packet matches.
      int g_hold;
      hold = 1;
      for (int j = 0; j < 200; j++) begin byte unsigned d = (7 * j + 3) & 8'hFF; sent.push_back(d); peer_send(d, 0); end
      sent.push_back(8'hE0); peer_send(8'h00, 1);
      #400000;
      g_hold = got.size();
      $display("TBINFO F1 held: peer FIFO %0d chars, received while held (read count) %0d", 1 << RXBITS, g_hold);
      read_state();
      $display("TBRESULT F1a %s chip state %0d nerr %0d lerr %02x; peer running %0b cred errors %0d par %0d",
               (chip_state == 5 && nerr == 0 && p_run && n_ecred == 0) ? "HELD_OK" : "DIFF", chip_state, nerr, lerr, p_run, n_ecred, n_epar);
      hold = 0;
      fork begin wait (got_ends == 1); end begin #20000000; end join_any
      disable fork; #20000; read_state();
      begin int bad = 0; if (got.size() != sent.size()) bad++; foreach (sent[i]) if (i < got.size() && got[i] != sent[i]) bad++;
        $display("TBRESULT F1b %s after release got %0d of %0d chars, mismatches %0d; chip state %0d nerr %0d lerr %02x; peer cred errors %0d",
                 (bad == 0 && got_ends == 1 && nerr == 0 && n_ecred == 0) ? "MATCH" : "DIFF", got.size(), sent.size(), bad, chip_state, nerr, lerr, n_ecred); end
      $finish;
    end
    if (TEST == 2) begin
      // E1: one data character from the peer with D inverted for one bit time (100 ns at 10 Mbit/s):
      // the chip must leave Run on a parity error (LERR 0x20), count it (NERR 1), reconnect, and
      // pass a short C1 again.
      int nerr0;
      read_state(); nerr0 = nerr;
      fork
        begin for (int j = 0; j < 16; j++) peer_send(8'h55, 0); peer_send(8'h00, 1); end
        begin #6000; @(posedge pclk); inj = 1; #100; inj = 0; end
      join
      fork
        begin : wait_rerun
          forever begin read_state(); if (nerr > nerr0 && chip_state == 5 && p_run) disable wait_rerun; #2000; end
        end
        begin #2000000; end
      join_any
      disable fork;
      $display("TBRESULT E1 %s chip nerr %0d -> %0d lerr %02x state %0d; peer running %0b",
               (nerr == nerr0 + 1 && lerr == 8'h20 && chip_state == 5 && p_run) ? "PARITY_SEEN_RELINKED" : "DIFF", nerr0, nerr, lerr, chip_state, p_run);
      got.delete(); got_ends = 0; sent.delete();
    end
    if (TEST == 3) begin
      // E1b (director 11-27, PREDICTION_E1B_960b421b.md 17:54:08): 0x00 characters (P=1 F=0 D0..D7=0 on the line);
      // after 6 us wait for a D rise (P starts), count 4 edges (F, D0, D1 end), then invert D and S for exactly the
      // D2 cell (until the next edge): one data bit flipped, caught by the parity of the next character.
      int nerr0;
      read_state(); nerr0 = nerr;
      fork
        begin for (int j = 0; j < 16; j++) peer_send(8'h00, 0); peer_send(8'h00, 1); end
        begin #6000; @(posedge p_do); repeat (4) @(p_do or p_so); inj = 1; inj_s = 1; @(p_do or p_so); inj = 0; inj_s = 0;
              $display("TBINFO E1b flipped one cell ending t=%0.1f ns", $realtime); end
      join
      fork
        begin : wait_rerun3
          forever begin read_state(); if (nerr > nerr0 && chip_state == 5 && p_run) disable wait_rerun3; #2000; end
        end
        begin #2000000; end
      join_any
      disable fork;
      $display("TBRESULT E1b %s chip nerr %0d -> %0d lerr %02x state %0d; peer running %0b; peer errors par %0d disc %0d esc %0d cred %0d (recorded, not judged)",
               (nerr == nerr0 + 1 && lerr == 8'h20 && chip_state == 5 && p_run) ? "PARITY_SEEN_RELINKED" : "DIFF", nerr0, nerr, lerr, chip_state, p_run, n_epar, n_edisc, n_eesc, n_ecred);
      got.delete(); got_ends = 0; sent.delete();
    end
    // C1: NPKT packets, random lengths 1..64 (short for the check run), EOP, echoed by the chip
    for (int k = 0; k < NPKT; k++) begin
      int n = 1 + ($urandom(seed) % 64); seed++;
      for (int j = 0; j < n; j++) begin byte unsigned d = $urandom(seed + j) & 8'hFF; sent.push_back(d); peer_send(d, 0); end
      sent.push_back(8'hE0); peer_send(8'h00, 1);
      seed += 7;
    end
    fork begin wait (got_ends == NPKT); end begin #20000000; end join_any
    disable fork;
    #20000;
    read_state();
    begin
      int bad = 0;
      if (got.size() != sent.size()) bad++;
      foreach (sent[i]) if (i < got.size() && got[i] != sent[i]) bad++;
      $display("TBRESULT C1 %s sent %0d got %0d chars, mismatches %0d, ends %0d of %0d; chip state %0d nerr %0d lerr %02x npkt %0d; peer errors par %0d disc %0d esc %0d cred %0d",
               (bad == 0 && got_ends == NPKT) ? "MATCH" : "DIFF", sent.size(), got.size(), bad, got_ends, NPKT,
               chip_state, nerr, lerr, npkt, n_epar, n_edisc, n_eesc, n_ecred);
    end
    $finish;
  end
  // record only (sub2 11-27 18:1x): each stop of the chip's lines (no edge for 2 us) with the last four edges before it
  real ce_t[4]; int ce_v[4]; int ce_n = 0;
  always @(c_d or c_s) begin
    if (ce_n > 0 && $realtime - ce_t[(ce_n - 1) % 4] > 2000 && $realtime > 1000)
      $display("TBINFO STOP chip lines idle %0.1f ns; last edges (ns, DS): %0.1f %0d%0d, %0.1f %0d%0d, %0.1f %0d%0d, %0.1f %0d%0d",
               $realtime - ce_t[(ce_n - 1) % 4],
               ce_t[(ce_n + 0) % 4], ce_v[(ce_n + 0) % 4] >> 1, ce_v[(ce_n + 0) % 4] & 1,
               ce_t[(ce_n + 1) % 4], ce_v[(ce_n + 1) % 4] >> 1, ce_v[(ce_n + 1) % 4] & 1,
               ce_t[(ce_n + 2) % 4], ce_v[(ce_n + 2) % 4] >> 1, ce_v[(ce_n + 2) % 4] & 1,
               ce_t[(ce_n + 3) % 4], ce_v[(ce_n + 3) % 4] >> 1, ce_v[(ce_n + 3) % 4] & 1);
    ce_t[ce_n % 4] = $realtime; ce_v[ce_n % 4] = {c_d, c_s}; ce_n++;
  end
endmodule
