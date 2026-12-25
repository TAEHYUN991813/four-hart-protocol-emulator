// UART 브리지 펌웨어(uart.pe)를 host SPI 와 핀에서 교차 판정하는 UVM 형태의 agent, monitor, driver, scoreboard, coverage class 묶음
`timescale 1ns / 1ps

// The structure follows UVM (an agent on each interface, a scoreboard that pairs what went
// in with what came out, a covergroup), written as plain classes: XSim 2023.1 runs the UVM
// library, but a bench without it builds in seconds and has none of the run_phase objection
// pitfalls. The line side is written from the usual UART frame (start bit 0, eight data bits
// LSB first, stop bit 1, idle 1), not from the firmware or from test/test_uart.py.
package uart_env_pkg;
  import pe_tb_pkg::*;

  localparam byte unsigned FIFO_W = 8'h20, FIFO_R = 8'h21;
  localparam real BIT_NS = 2000.0;  // uart.pe: BIT 50 ticks = 100 clocks of 20 ns

  typedef enum {TX, RX} dir_t;      // TX: host -> chip -> P0; RX: P1 -> chip -> host

  // ---------------------------------------------------------------- host agent
  // Moves bytes through the host FIFOs with the SPI host of pe_tb_pkg. STATUS byte 4 is
  // {0, to_core[2:0], 0, to_host[2:0]} (four entries each way).
  class host_agent;
    spi_host spi;
    byte unsigned to_send[$];   // host -> chip, in order
    byte unsigned got[$];       // chip -> host, in order
    bit stop = 0;

    function new(spi_host spi);
      this.spi = spi;
    endfunction

    task poll_once();
      bq_t rx, tx;
      int to_core, to_host, free;
      spi.xfer('{STATUS, 0, 0, 0, 0}, rx);
      to_core = (rx[4] >> 4) & 7;
      to_host = rx[4] & 7;
      if (to_host > 0) begin
        tx = '{FIFO_R};
        repeat (to_host) tx.push_back(8'h00);
        spi.xfer(tx, rx);
        for (int i = 1; i <= to_host; i++) got.push_back(rx[i]);
      end
      free = 4 - to_core;
      if (free > 0 && to_send.size() > 0) begin
        tx = '{FIFO_W};
        while (free > 0 && to_send.size() > 0) begin
          tx.push_back(to_send.pop_front());
          free--;
        end
        spi.xfer(tx, rx);
      end
    endtask

    task run();
      while (!stop) poll_once();
    endtask
  endclass

  // ---------------------------------------------------------------- line monitor (P0)
  // Hunts a falling edge, samples the middle of each bit on the nominal bit time, checks
  // the stop bit; also keeps the shortest and longest time between two edges of a frame,
  // in bits, which must be whole bits for a firmware whose edges are on its tick grid.
  class line_monitor;
    virtual tt_if vif;
    byte unsigned got[$];
    int framing_errors = 0;
    real worst_edge_err_ns = 0.0;  // |edge interval - n bits|, largest seen

    function new(virtual tt_if vif);
      this.vif = vif;
    endfunction

    task run();
      forever begin
        byte unsigned v;
        realtime t0, tl, t;
        bit lv;
        @(negedge vif.bus[0]);
        t0 = $realtime;
        tl = t0;
        lv = 1'b0;
        v = 0;
        // edges inside the frame, for the interval check
        fork
          begin : edges
            forever begin
              @(vif.bus[0]);
              t = $realtime;
              if (t - t0 < 9.6 * BIT_NS) begin
                real n, e;
                n = $floor((t - tl) / BIT_NS + 0.5);
                e = (t - tl) - n * BIT_NS;
                if (e < 0) e = -e;
                if (e > worst_edge_err_ns) worst_edge_err_ns = e;
                tl = t;
              end
            end
          end
          begin : bits
            #(0.5 * BIT_NS);
            if (vif.bus[0] !== 1'b0) framing_errors++;  // start bit gone: a glitch
            for (int i = 0; i < 8; i++) begin
              #(BIT_NS);
              v[i] = vif.bus[0];
            end
            #(BIT_NS);
            if (vif.bus[0] !== 1'b1) framing_errors++;
            got.push_back(v);
          end
        join_any
        disable fork;
      end
    endtask
  endclass

  // ---------------------------------------------------------------- line driver (P1)
  class line_driver_uart;
    virtual tt_if vif;

    function new(virtual tt_if vif);
      this.vif = vif;
      vif.ext_oe[1] = 1'b1;
      vif.ext_out[1] = 1'b1;
    endfunction

    // One 8N1 frame at a bit time BIT_NS / (1 + rate), then gap_bits of idle.
    task send(byte unsigned d, real rate, int gap_bits);
      real b;
      b = BIT_NS / (1.0 + rate);
      vif.ext_out[1] = 1'b0;
      #(b);
      for (int i = 0; i < 8; i++) begin
        vif.ext_out[1] = d[i];
        #(b);
      end
      vif.ext_out[1] = 1'b1;
      #(b * (1 + gap_bits));
    endtask
  endclass

  // ---------------------------------------------------------------- coverage
  class uart_cov;
    dir_t d;
    byte unsigned v;
    int rate_pc;   // rate in percent, RX only (TX: 0)
    bit b2b;       // sent with no idle bit after the stop bit

    covergroup cg;
      cp_dir: coverpoint d;
      cp_val: coverpoint v {
        bins zero = {8'h00};
        bins ones = {8'hFF};
        bins alt  = {8'h55, 8'hAA};
        bins low  = {[8'h01 : 8'h54], [8'h56 : 8'h7F]};
        bins high = {[8'h80 : 8'hA9], [8'hAB : 8'hFE]};
      }
      cp_rate: coverpoint rate_pc {
        bins slow3 = {-3}; bins slow2 = {-2}; bins slow1 = {-1}; bins nominal = {0};
        bins fast1 = {1}; bins fast2 = {2}; bins fast3 = {3};
      }
      cp_b2b: coverpoint b2b;
      x_dir_val: cross cp_dir, cp_val;
    endgroup

    function new();
      cg = new();
    endfunction

    function void sample(dir_t d, byte unsigned v, int rate_pc, bit b2b);
      this.d = d;
      this.v = v;
      this.rate_pc = rate_pc;
      this.b2b = b2b;
      cg.sample();
    endfunction
  endclass

  // ---------------------------------------------------------------- scoreboard
  // Pairs what went into one side with what came out of the other, in order.
  class scoreboard;
    int matched = 0, mismatched = 0, missing = 0;

    function void compare(string what, ref byte unsigned want[$], ref byte unsigned got[$]);
      int n;
      n = want.size() < got.size() ? want.size() : got.size();
      for (int i = 0; i < n; i++) begin
        if (want[i] == got[i]) matched++;
        else begin
          mismatched++;
          $error("%s byte %0d: got %02x want %02x", what, i, got[i], want[i]);
        end
      end
      if (got.size() != want.size()) begin
        missing += want.size() - n + got.size() - n;
        $error("%s: %0d bytes out for %0d in", what, got.size(), want.size());
      end
    endfunction
  endclass
endpackage
