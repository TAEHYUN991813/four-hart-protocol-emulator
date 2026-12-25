// 수신기 시험에 쓰는 프레임 생성(CRC-32), SPI host, Manchester 선로 driver class 묶음
`timescale 1ns / 1ps

package pe_tb_pkg;

  typedef byte unsigned bq_t[$];

  localparam byte unsigned FRAME_W = 8'h40, FRAME_TX = 8'h41, LINE_CFG = 8'h42;
  localparam byte unsigned RXC = 8'h43, RXS = 8'h44;
  localparam byte unsigned CAP_CFG = 8'h30, CAP_ARM = 8'h31, CAP_R = 8'h32, CAP_STOP = 8'h33;
  localparam byte unsigned STATUS = 8'h03, CTRL = 8'h01;
  localparam longint BIT_PS = 100000;  // 10 Mb/s

  // ---------------------------------------------------------------- random numbers
  // Own xorshift64 generator. XSim 2023.1 re-seeds the thread RNG at the first clock edge
  // once concurrent assertions are present (measured: the same $urandom values after the
  // first @(posedge clk) for SEED=2026 and SEED=7), so $urandom ignores the seed.
  longint unsigned rng_state = 64'h9E37_79B9_7F4A_7C15;

  function automatic void rng_seed(int unsigned seed);
    rng_state = 64'h9E37_79B9_7F4A_7C15 ^ (longint'(seed) * 64'hBF58_476D_1CE4_E5B9);
    if (rng_state == 0) rng_state = 1;
  endfunction

  function automatic int unsigned rnd();
    rng_state ^= rng_state << 13;
    rng_state ^= rng_state >> 7;
    rng_state ^= rng_state << 17;
    return rng_state[63:32];
  endfunction

  // ---------------------------------------------------------------- frames
  // Reflected CRC-32 register after the data, without the final complement.
  function automatic bit [31:0] crc_register(bq_t d);
    bit [31:0] c = 32'hFFFF_FFFF;
    foreach (d[i])
      for (int k = 0; k < 8; k++)
        c = (c[0] ^ d[i][k]) ? ((c >> 1) ^ 32'hEDB8_8320) : (c >> 1);
    return c;
  endfunction

  // body + FCS (CRC-32, low byte first), as Ethernet sends it.
  function automatic bq_t with_fcs(bq_t body);
    bit [31:0] f = ~crc_register(body);
    bq_t r = body;
    for (int k = 0; k < 4; k++) r.push_back(f[8*k+:8]);
    return r;
  endfunction

  // Header + payload padded to 60 bytes + FCS.
  function automatic bq_t build_frame(bit [47:0] dst, bit [47:0] src, bit [15:0] etype, string payload);
    bq_t b;
    for (int k = 5; k >= 0; k--) b.push_back(dst[8*k+:8]);
    for (int k = 5; k >= 0; k--) b.push_back(src[8*k+:8]);
    b.push_back(etype[15:8]);
    b.push_back(etype[7:0]);
    foreach (payload[i]) b.push_back(payload[i]);
    while (b.size() < 60) b.push_back(8'h00);
    return with_fcs(b);
  endfunction

  // n bytes: n-4 random data bytes plus a correct FCS.
  function automatic bq_t frame_of(int n);
    bq_t b;
    repeat (n - 4) b.push_back(byte'(rnd()));
    return with_fcs(b);
  endfunction

  function automatic longint uniform(longint lo, longint hi);
    return lo + longint'(rnd() % (hi - lo + 1));
  endfunction

  function automatic string hex(bq_t d);
    string s = "";
    foreach (d[i]) s = {s, $sformatf("%02x", d[i])};
    return s;
  endfunction

  // ---------------------------------------------------------------- receiver status
  typedef struct {
    bit own;
    bit done;
    bit fcs_ok;
    int len;
  } rxst_t;

  function automatic string st_str(rxst_t s);
    return $sformatf("{own %0d, done %0d, fcs_ok %0d, len %0d}", s.own, s.done, s.fcs_ok, s.len);
  endfunction

  function automatic bit st_is(rxst_t s, bit own, bit done, bit fcs_ok, int len);
    return s.own == own && s.done == done && s.fcs_ok == fcs_ok && s.len == len;
  endfunction

  // ---------------------------------------------------------------- SPI host
  // Mode 0 host on ui[0]=SCK, ui[1]=CS_N, ui[2]=MOSI; MISO on uo[0]. Five clocks per
  // SCK half period, as the cocotb Bench.
  class spi_host;
    virtual tt_if vif;
    localparam int HALF = 5;

    function new(virtual tt_if vif);
      this.vif = vif;
    endfunction

    task wait_clk(int n);
      repeat (n) @(posedge vif.clk);
      #1;
    endtask

    task xfer(input bq_t tx, output bq_t rx);
      rx = {};
      vif.ui_in[1] = 1'b0;
      wait_clk(HALF);
      foreach (tx[i]) begin
        byte unsigned v;
        v = 0;
        for (int b = 7; b >= 0; b--) begin
          vif.ui_in[2] = tx[i][b];
          wait_clk(HALF);
          v = {v[6:0], vif.uo_out[0]};
          vif.ui_in[0] = 1'b1;
          wait_clk(HALF);
          vif.ui_in[0] = 1'b0;
          wait_clk(HALF);
        end
        rx.push_back(v);
      end
      vif.ui_in[1] = 1'b1;
      wait_clk(HALF);
    endtask

    task cmd(bq_t tx);
      bq_t rx;
      xfer(tx, rx);
    endtask

    // 0x44 RX_STATUS: {own, done, fcs_ok, 00, len[10:8]}, len[7:0].
    task rx_status(output rxst_t s);
      bq_t rx;
      xfer('{RXS, 8'h00, 8'h00}, rx);
      s.own = rx[1][7];
      s.done = rx[1][6];
      s.fcs_ok = rx[1][5];
      s.len = {rx[1][2:0], rx[2]};
    endtask

    // 0x32 CAP_R: two bytes per word from word 0.
    task read_buffer(int nbytes, output bq_t d);
      bq_t tx, rx;
      int nwords = (nbytes + 1) / 2;
      tx = '{CAP_R, 8'h00};
      repeat (2 * nwords) tx.push_back(8'h00);
      xfer(tx, rx);
      d = rx[2:2+nbytes-1];
    endtask

    // 0x03 STATUS: byte 0 = flags {.., eth busy (bit 3), .., capture state [1:0]}.
    task status_flags(output byte unsigned f);
      bq_t rx;
      xfer('{STATUS, 0, 0, 0, 0, 0, 0}, rx);
      f = rx[1];
    endtask
  endclass

  // ---------------------------------------------------------------- line driver
  typedef struct {
    longint t;   // ps from the start of play()
    bit     lv;  // 1 = TD+ above TD- (what the LVDS receiver reports)
  } ev_t;

  function automatic ev_t mk_ev(longint t, bit lv);
    ev_t e;
    e.t  = t;
    e.lv = lv;
    return e;
  endfunction

  // Independent Manchester encoder (IEEE 802.3 7.3.1.1: second half of a cell is the bit)
  // that plays level changes on ui[7].
  class line_driver;
    virtual tt_if vif;

    function new(virtual tt_if vif);
      this.vif = vif;
    endfunction

    static function void put(ref ev_t ev[$], ref bit lvl, input real t, input bit lv, input longint jit);
      if (lv != lvl) begin
        ev_t e;
        // XSim 2023.1: a cast inside an assignment pattern fails at elaboration (43-3254).
        e.t  = longint'(t);
        e.t += jit ? uniform(-jit, jit) : 0;
        e.lv = lv;
        ev.push_back(e);
        lvl = lv;
      end
    endfunction

    // Preamble bytes 0x55, SFD 0xD5, frame, then TP_IDL: 300 ns high, then idle low.
    static function void manchester(bq_t frame, real ppm, longint jit, int preamble, ref ev_t ev[$]);
      bq_t all;
      bit lvl;
      real t, bitp;
      ev = {};
      lvl = 0;
      t = 0.0;
      bitp = BIT_PS * (1.0 + ppm * 1.0e-6);
      repeat (preamble) all.push_back(8'h55);
      all.push_back(8'hD5);
      foreach (frame[i]) all.push_back(frame[i]);
      foreach (all[i])
        for (int k = 0; k < 8; k++) begin
          put(ev, lvl, t, !all[i][k], jit);
          put(ev, lvl, t + bitp / 2.0, all[i][k], jit);
          t += bitp;
        end
      put(ev, lvl, t, 1'b1, jit);
      put(ev, lvl, t + 300000.0, 1'b0, jit);
    endfunction

    task play(ev_t ev[$], longint offset_ps = 0);
      longint now = 0;
      ev.sort() with (item.t);
      if (offset_ps > 0) #(offset_ps * 1ps);
      foreach (ev[i]) begin
        if (ev[i].t > now) #((ev[i].t - now) * 1ps);
        now = ev[i].t;
        vif.ui_in[7] = ev[i].lv;
      end
    endtask
  endclass

endpackage
