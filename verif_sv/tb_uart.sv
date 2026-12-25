// uart.pe 를 칩에 싣고 host FIFO 와 P0/P1 핀 양쪽에서 agent, scoreboard, covergroup, SVA 로 교차 판정하는 XSim Test-bench
`timescale 1ns / 1ps

module tb_uart;
  import pe_tb_pkg::*;
  import uart_env_pkg::*;

  logic clk = 1'b0;
  always #10 clk = ~clk;  // 50 MHz

  tt_if vif (clk);

  tt_um_taehyun9999_protocol_emulator user_project (
      .ui_in  (vif.ui_in),
      .uo_out (vif.uo_out),
      .uio_in (vif.bus),
      .uio_out(vif.uio_out),
      .uio_oe (vif.uio_oe),
      .ena    (vif.ena),
      .clk    (clk),
      .rst_n  (vif.rst_n)
  );

  // ------------------------------------------------------------------ firmware
  // build/uart_fw.memh (one 16-bit word per line) and build/uart_fw.svh (FW_WORDS,
  // FW_HART1) are written by run_xsim_uart.sh from firmware/uart.pe with tools/peasm.py.
  `include "uart_fw.svh"
  logic [15:0] fw[0:FW_WORDS-1];
  initial $readmemh("uart_fw.memh", fw);

  // ------------------------------------------------------------------ SVA
  // On the pins: once the chip drives P0 (TX), every level lasts at least one bit (100
  // clocks; uart.pe puts every edge one tick after a period boundary, so the intervals are
  // whole bits): no glitch and no short bit. live is set after the firmware runs.
  int  sva_fail = 0;
  bit  live = 1'b0;
  int  cover_edges = 0;

  a_tx_min_level: assert property (@(posedge clk) disable iff (!vif.rst_n || !live)
      $changed(vif.bus[0]) |=> $stable(vif.bus[0]) [*98])
    else begin sva_fail++; $error("SVA: P0 changed again within one bit"); end

  a_tx_driven: assert property (@(posedge clk) disable iff (!vif.rst_n || !live)
      vif.uio_oe[0])
    else begin sva_fail++; $error("SVA: P0 released while the bridge runs"); end

`ifdef SVA_CONTROL
  // Control: must fire at every edge of P0, which proves the assertions above are evaluated.
  a_control_must_fail: assert property (@(posedge clk) disable iff (!vif.rst_n || !live)
      $changed(vif.bus[0]) |-> 1'b0)
    else begin sva_fail++; $error("SVA control: fired as intended"); end
`endif
  // XSim 2023.1 does not run the action block of a cover property: counted here.
  always @(posedge clk) if (vif.rst_n && live && $changed(vif.bus[0])) cover_edges++;

  // ------------------------------------------------------------------ environment
  spi_host         spi;
  host_agent       host;
  line_monitor     mon;
  line_driver_uart drv;
  uart_cov         cov;
  scoreboard       sb;
  int              errors = 0;

  function automatic void check(bit ok, string msg);
    if (!ok) begin
      errors++;
      $error("%s", msg);
    end
  endfunction

  task automatic boot();
    bq_t prog;
    byte unsigned h1 = FW_HART1;
    vif.ena     = 1'b1;
    vif.ui_in   = 8'b0000_0010;  // CS_N high
    vif.ext_oe  = 8'h00;
    vif.ext_out = 8'h00;
    vif.rst_n   = 1'b0;
    repeat (5) @(posedge clk);
    #1 vif.rst_n = 1'b1;
    repeat (5) @(posedge clk);
    #1;
    drv = new(vif);                 // P1 idle high from here
    spi.cmd('{CTRL, 8'h00});
    prog = '{8'h10, 8'h00};
    for (int i = 0; i < FW_WORDS; i++) begin
      prog.push_back(fw[i][15:8]);
      prog.push_back(fw[i][7:0]);
    end
    spi.cmd(prog);
    spi.cmd('{8'h02, h1});
    spi.cmd('{CTRL, 8'h04});        // soft reset
    spi.cmd('{CTRL, 8'h03});        // both harts
    repeat (400) @(posedge clk);    // TX goes high, RX waits for idle
    #1 live = 1'b1;
  endtask

  function automatic byte unsigned pick(int i);
    byte unsigned corner[4] = '{8'h00, 8'hFF, 8'h55, 8'hAA};
    if (i < 4) return corner[i];
    return byte'(rnd());
  endfunction

  // ------------------------------------------------------------------ tests
  // Host -> chip -> P0: n bytes through the FIFO, decoded on the pin.
  task automatic t_tx(int n);
    byte unsigned want[$];
    fork
      host.run();
    join_none
    for (int i = 0; i < n; i++) begin
      byte unsigned v = pick(i);
      want.push_back(v);
      host.to_send.push_back(v);
    end
    wait (mon.got.size() >= n || $realtime > 4ms);
    #(4 * BIT_NS);
    host.stop = 1;
    #50us;
    sb.compare("TX", want, mon.got);
    foreach (want[i]) cov.sample(TX, want[i], 0, 1'b1);
    check(mon.framing_errors == 0, $sformatf("TX: %0d framing errors", mon.framing_errors));
    check(mon.worst_edge_err_ns < 1.0, $sformatf("TX: edge interval %0.1f ns off whole bits", mon.worst_edge_err_ns));
    $display("  TX %0d bytes: %0d decoded on P0, edge intervals within %0.1f ns of whole bits",
             n, mon.got.size(), mon.worst_edge_err_ns);
  endtask

  // P1 -> chip -> host: n bytes per rate offset, back to back or with a gap.
  task automatic t_rx(int n);
    byte unsigned want[$];
    int rates[7] = '{-3, -2, -1, 0, 1, 2, 3};
    host.stop = 0;
    fork
      host.run();
    join_none
    foreach (rates[r]) begin
      for (int i = 0; i < n; i++) begin
        byte unsigned v = pick(i);
        bit b2b = (i % 2 == 0);
        want.push_back(v);
        drv.send(v, rates[r] / 100.0, b2b ? 0 : 2);
        cov.sample(RX, v, rates[r], b2b);
      end
      #(20 * BIT_NS);
    end
    #200us;
    host.stop = 1;
    #50us;
    sb.compare("RX", want, host.got);
    $display("  RX %0d bytes at -3..+3 %%: %0d read from the host FIFO", want.size(), host.got.size());
  endtask

  // Both directions at once.
  task automatic t_duplex(int n);
    byte unsigned want_tx[$], want_rx[$];
    host.stop = 0;
    fork
      host.run();
    join_none
    for (int i = 0; i < n; i++) begin
      byte unsigned v = byte'(rnd());
      want_tx.push_back(v);
      host.to_send.push_back(v);
    end
    for (int i = 0; i < n; i++) begin
      byte unsigned v = byte'(rnd());
      want_rx.push_back(v);
      drv.send(v, 0.0, 1);
      cov.sample(RX, v, 0, 1'b0);
    end
    wait ((mon.got.size() >= n && host.got.size() >= n) || $realtime > 8ms);
    #(4 * BIT_NS);
    host.stop = 1;
    #50us;
    foreach (want_tx[i]) cov.sample(TX, want_tx[i], 0, 1'b1);
    sb.compare("duplex TX", want_tx, mon.got);
    sb.compare("duplex RX", want_rx, host.got);
    $display("  duplex %0d + %0d bytes: %0d on P0, %0d at the host", n, n, mon.got.size(), host.got.size());
  endtask

  // ------------------------------------------------------------------ runner
  string only;
  int    n_pass = 0, n_fail = 0;

  task automatic run(string name);
    int err0, mm0;
    string verdict;
    if (only != "all" && only != name) return;
    err0 = errors;
    mm0 = sb.mismatched + sb.missing;
    boot();
    host = new(spi);
    mon = new(vif);
    fork
      mon.run();
    join_none
    case (name)
      "tx_bytes":      t_tx(64);
      "rx_rates":      t_rx(12);
      "full_duplex":   t_duplex(32);
      default: check(0, {"unknown test ", name});
    endcase
    disable fork;
    live = 1'b0;
    if (errors == err0 && sb.mismatched + sb.missing == mm0) begin
      verdict = "PASS";
      n_pass++;
    end else begin
      verdict = "FAIL";
      n_fail++;
    end
    $display("TEST %s %s  (t=%0t)", name, verdict, $realtime);
  endtask

  initial begin
    int    seed;
    string verdict;
    real   c;
    if (!$value$plusargs("SEED=%d", seed)) seed = 2026;
    if (!$value$plusargs("TEST=%s", only)) only = "all";
    rng_seed(seed);
    spi = new(vif);
    cov = new();
    sb  = new();
    run("tx_bytes");
    run("rx_rates");
    run("full_duplex");
    c = cov.cg.get_coverage();
    $display("TESTS=%0d PASS=%0d FAIL=%0d  SVA fails=%0d  P0 edges=%0d  scoreboard matched=%0d mismatched=%0d missing=%0d  coverage %0.1f %%  seed=%0d",
             n_pass + n_fail, n_pass, n_fail, sva_fail, cover_edges, sb.matched, sb.mismatched,
             sb.missing, c, seed);
    if (n_fail == 0 && n_pass > 0 && sva_fail == 0 && cover_edges > 0 && sb.matched > 0 &&
        (only != "all" || c >= 99.9))
      verdict = "SV_ALL PASS";
    else verdict = "SV_ALL FAIL";
    $display("%s", verdict);
    $finish;
  end

  initial begin
    #200ms;
    $display("SV_ALL FAIL (watchdog)");
    $finish;
  end
endmodule
