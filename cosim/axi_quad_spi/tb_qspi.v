// 수정하지 않은 Xilinx AXI Quad SPI(VHDL, KD240 generic)가 host 가 되어 linux-xlnx spi-xilinx 순서로 칩 spi_device / spi_device_pel 과 쓰기·읽기 거래를 하고 N 별 합격을 판정하는 V2 공동 시뮬레이션 시험대
`timescale 1ns/1ps
`default_nettype none
module tb_qspi;
  // Plusargs: +MODE=2 (spi_device) | 3 (spi_device_pel)
  //           +PHASE_PS=<ps> chip clock start offset, +PPM=<ppm> chip clock offset
  //           +N=<0..31> GPI skew value, +REPS=<k> write+read pairs
  //           +AXI_GAP=<ns> CPU gap after every AXI access (default 150)
  //           +IRQ_LAT=<ns> IRQ to ISR first access (default 2000)
  //           +CS_SETUP=<ns> extra delay between SSR write and the first CR read of transfer_one (default 3000)
  //           +XFER_GAP=<ns> user-space gap between two ioctls (default 30000)
  //           +MISO_FLOAT=<0|1> pad level when the chip releases MISO (default 0)
  //           +READONLY=1 skip the writes (read-only repetition, board "spiread" shape)
  //           +UNPREP=<0|1> clear SPE after each message like spi core unprepare (default 1)
  //           +INJ_TX_AT=<rep> +INJ_TX_N=<n> write n bytes to DTR while the driver is idle (board drvfix_test injection)
  //           +FIX=<0..3> proposed spi-xilinx fix at the start of each transfer, plus IISR clear: 1 drain RX by DRR reads,
  //                       2 TX+RX FIFO reset (drops the first DTR byte with Async_Clk), 3 RX FIFO reset only
  integer sck_dly_ps, miso_dly_ps, late_at, late_ns, late_pend, stale_at, stale_n, msg_idx, phase_ps, ppm, n_val, reps, mode_i, axi_gap, irq_lat, cs_setup, xfer_gap, miso_float, readonly, unprep, trace, fix, inj_at, inj_n;
  real    half_ns;

  reg aclk = 0;
  always #5 aclk = ~aclk;                       // pl_clk0 100 MHz
  reg sclk = 0;
  always #(160.0 / 3.0) sclk = ~sclk;           // ext_spi_clk 9.375 MHz (MMCM 1200 MHz / 128)

  reg cclk = 0;
  initial begin
    if (!$value$plusargs("PHASE_PS=%d", phase_ps)) phase_ps = 0;
    if (!$value$plusargs("PPM=%d", ppm)) ppm = 0;
    if (!$value$plusargs("N=%d", n_val)) n_val = 0;
    if (!$value$plusargs("REPS=%d", reps)) reps = 1;
    if (!$value$plusargs("MODE=%d", mode_i)) mode_i = 2;
    if (!$value$plusargs("AXI_GAP=%d", axi_gap)) axi_gap = 150;
    if (!$value$plusargs("IRQ_LAT=%d", irq_lat)) irq_lat = 2000;
    if (!$value$plusargs("CS_SETUP=%d", cs_setup)) cs_setup = 3000;
    if (!$value$plusargs("XFER_GAP=%d", xfer_gap)) xfer_gap = 30000;
    if (!$value$plusargs("MISO_FLOAT=%d", miso_float)) miso_float = 0;
    if (!$value$plusargs("READONLY=%d", readonly)) readonly = 0;
    if (!$value$plusargs("UNPREP=%d", unprep)) unprep = 1;
    if (!$value$plusargs("TRACE=%d", trace)) trace = 0;
    if (!$value$plusargs("STALE_AT=%d", stale_at)) stale_at = -1;  // fault injection: message index whose ISR leaves bytes in the RX FIFO
    if (!$value$plusargs("STALE_N=%d", stale_n)) stale_n = 5;       // bytes left behind (5 = whole message, as after a timeout)
    if (!$value$plusargs("LATE_AT=%d", late_at)) late_at = -1;      // fault injection: message whose IRQ is not serviced before the spi core timeout
    if (!$value$plusargs("LATE_NS=%d", late_ns)) late_ns = 3000;     // the stale ISR then runs this long after the next message enables DGIER
    late_pend = 0;
    if (!$value$plusargs("FIX=%d", fix)) fix = 0;
    if (!$value$plusargs("INJ_TX_AT=%d", inj_at)) inj_at = -1;      // board-style injection: before rep k, CPU writes DTR while the driver is idle (SPE = 0)
    if (!$value$plusargs("INJ_TX_N=%d", inj_n)) inj_n = 1;          // bytes written (the 11-05 board run queued 3)                  // proposed driver fix variant (see header)
    if (!$value$plusargs("SCK_DLY_PS=%d", sck_dly_ps)) sck_dly_ps = 0;    // host pads (SCK, MOSI, CS) to chip input pins
    if (!$value$plusargs("MISO_DLY_PS=%d", miso_dly_ps)) miso_dly_ps = 0;  // chip MISO pin to the host IO1_I_REG data input, net of its clock arrival
    msg_idx = 0;
    half_ns = 10.0 * (1.0 + ppm / 1000000.0);
    #(phase_ps / 1000.0);
    forever #(half_ns) cclk = ~cclk;
  end

  reg rstn = 0;

  // ---------------------------------------------------------------- AXI Quad SPI (KD240 generics via the Vivado sim wrapper)
  reg  [6:0]  awaddr = 0; reg awvalid = 0; wire awready;
  reg  [31:0] wdata = 0;  reg wvalid = 0;  wire wready;
  wire [1:0]  bresp; wire bvalid; reg bready = 0;
  reg  [6:0]  araddr = 0; reg arvalid = 0; wire arready;
  wire [31:0] rdata; wire [1:0] rresp; wire rvalid; reg rready = 0;
  wire io0_o, io0_t, io1_o, io1_t, sck_o, sck_t, ss_t, irq;
  wire [0:0] ss_o;
  wire miso_pad;

  kd240_host_bd_axi_quad_spi_0_0 u_qspi (
      .ext_spi_clk(sclk), .s_axi_aclk(aclk), .s_axi_aresetn(rstn),
      .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
      .s_axi_wdata(wdata), .s_axi_wstrb(4'hf), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
      .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
      .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
      .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
      .io0_i(1'b0), .io0_o(io0_o), .io0_t(io0_t),
      .io1_i(miso_host), .io1_o(io1_o), .io1_t(io1_t),
      .sck_i(1'b0), .sck_o(sck_o), .sck_t(sck_t),
      .ss_i(1'b1), .ss_o(ss_o), .ss_t(ss_t),
      .ip2intc_irpt(irq));

  // Pads exactly as kd240_host_top.v: tristated outputs are driven to their idle level.
  wire sck_pad  = sck_t ? 1'b0 : sck_o;
  wire mosi_pad = io0_t ? 1'b0 : io0_o;
  wire cs_pad   = ss_t  ? 1'b1 : ss_o[0];
  // Optional board IO delays (transport): chip sees the host pads late, host sees MISO late.
  reg sck_chip = 0, mosi_chip = 0, cs_chip = 1, miso_host = 0;
  always @(sck_pad)  sck_chip  <= #(sck_dly_ps / 1000.0) sck_pad;
  always @(mosi_pad) mosi_chip <= #(sck_dly_ps / 1000.0) mosi_pad;
  always @(cs_pad)   cs_chip   <= #(sck_dly_ps / 1000.0) cs_pad;
  always @(miso_pad) miso_host <= #(miso_dly_ps / 1000.0) miso_pad;

  // ---------------------------------------------------------------- chip + FPGA host sequencer (firmware load)
  wire hsck, hcs_n, hmosi;
  wire [31:0] pass, fail;
  wire [7:0]  section, last_rx, fs, fg, fw;
  wire [7:0]  uo, chip_o, chip_oe;
  reg  [1:0]  mode_r;
  initial mode_r = 2'd2;
  pe_fpga_host u_host (.clk(cclk), .rst_n(rstn), .mode(mode_r), .sck(hsck), .cs_n(hcs_n), .mosi(hmosi), .miso(uo[0]),
      .pass_count(pass), .fail_count(fail), .section(section), .last_rx(last_rx),
      .fail_section(fs), .fail_got(fg), .fail_want(fw));

  assign miso_pad = chip_oe[4] ? chip_o[4] : (miso_float != 0);
  tt_um_taehyun9999_protocol_emulator u_chip (.ui_in({n_val[4:0], hmosi, hcs_n, hsck}), .uo_out(uo),
      .uio_in({2'b11, cs_chip, miso_pad, mosi_chip, sck_chip, 2'b11}), .uio_out(chip_o), .uio_oe(chip_oe),
      .ena(1'b1), .clk(cclk), .rst_n(rstn));

  // ---------------------------------------------------------------- AXI-Lite BFM (one CPU access at a time, posted gap after each)
  localparam [6:0] A_DGIER = 7'h1C, A_IISR = 7'h20, A_IIER = 7'h28, A_SRR = 7'h40,
                   A_CR = 7'h60, A_SR = 7'h64, A_DTR = 7'h68, A_DRR = 7'h6C, A_SSR = 7'h70, A_TXO = 7'h74, A_RXO = 7'h78;

  task axi_wr(input [6:0] a, input [31:0] d);
    reg aw_ok, w_ok;
    begin
      @(posedge aclk); #1; awaddr = a; wdata = d; awvalid = 1; wvalid = 1; bready = 1;
      aw_ok = 0; w_ok = 0;
      while (!(aw_ok && w_ok)) begin
        @(negedge aclk);
        if (awvalid && awready) aw_ok = 1;
        if (wvalid && wready) w_ok = 1;
        @(posedge aclk); #1;
        if (aw_ok) awvalid = 0;
        if (w_ok) wvalid = 0;
      end
      while (!bvalid) @(negedge aclk);
      @(posedge aclk); #1; bready = 0;
      if (trace) $display("%0t AXIW %02x <= %08x", $time, a, d);
      #(axi_gap);
    end
  endtask

  task axi_rd(input [6:0] a, output [31:0] d);
    reg ar_ok;
    begin
      @(posedge aclk); #1; araddr = a; arvalid = 1; rready = 1; ar_ok = 0;
      while (!ar_ok) begin
        @(negedge aclk); if (arvalid && arready) ar_ok = 1;
        @(posedge aclk); #1; if (ar_ok) arvalid = 0;
      end
      while (!rvalid) @(negedge aclk);
      d = rdata;
      @(posedge aclk); #1; rready = 0;
      if (trace) $display("%0t AXIR %02x => %08x", $time, a, d);
      #(axi_gap);
    end
  endtask

  // IRQ: edge rising at the GIC (dts interrupts = <0 90 1>). Count rising edges of ip2intc_irpt.
  integer irq_edges = 0;
  always @(posedge irq) irq_edges = irq_edges + 1;

  // ---------------------------------------------------------------- linux-xlnx spi-xilinx.c (xlnx_rebase_v5.15_LTS) model
  reg [31:0] cr, v;
  task drv_probe;   // probe(): endian check, xspi_init_hw(); spidev open -> xspi_setup()
    begin
      axi_wr(A_CR, 32'h01);                      // XSPI_CR_LOOP endian probe
      axi_rd(A_CR, v);
      axi_wr(A_SRR, 32'h0A);                     // XIPIF_V123B_RESET_MASK
      axi_wr(A_IIER, 32'h04);                    // XSPI_INTR_TX_EMPTY
      axi_wr(A_DGIER, 32'h0);
      axi_wr(A_SSR, 32'hFFFF);
      axi_wr(A_CR, 32'h80 | 32'h04 | 32'h02 | 32'h20 | 32'h40);
      axi_rd(A_CR, cr); axi_wr(A_CR, cr & ~32'h18);   // xspi_setup -> xilinx_spi_setup_transfer (mode 0)
      if (unprep) begin axi_rd(A_CR, cr); axi_wr(A_CR, cr & ~32'h02); end
    end
  endtask

  reg [7:0] txb [0:15];
  reg [7:0] rxb [0:15];
  integer   nb, k, e0, t_irq, tmo_xfer;
  reg [31:0] isr;
  real t_csfall, t_rise1, t_lastfall, t_csrise;
  task drv_message;  // spi_sync one transfer: prepare, set_cs(active), transfer_one, irq, set_cs(inactive), unprepare
    begin
      tmo_xfer = 0;
      if (unprep) begin axi_rd(A_CR, cr); axi_wr(A_CR, cr | 32'h02); end   // xspi_prepare_transfer_hardware
      axi_wr(A_SSR, 32'hFFFFFFFE);                                         // xspi_chipselect(is_high = 0)
      #(cs_setup);
      axi_rd(A_CR, cr); axi_wr(A_CR, cr & ~32'h18);                        // xilinx_spi_setup_transfer
      if (fix == 1) begin                                                  // FIX=1: drain stale RX bytes by reading DRR until RX_EMPTY
        axi_rd(A_SR, v);
        while (!v[0]) begin axi_rd(A_DRR, v); axi_rd(A_SR, v); end
      end else if (fix == 2) begin                                         // FIX=2: TX and RX FIFO reset (first proposal)
        axi_rd(A_CR, cr); axi_wr(A_CR, cr | 32'h60);
      end else if (fix == 3) begin                                         // FIX=3: RX FIFO reset only
        axi_rd(A_CR, cr); axi_wr(A_CR, cr | 32'h40);
      end
      if (fix) begin axi_rd(A_IISR, isr); axi_wr(A_IISR, isr); end        // clear a stale TX_EMPTY before DGIER is set again
      axi_rd(A_CR, cr); axi_wr(A_CR, cr | 32'h100);                        // inhibit
      for (k = 0; k < nb; k = k + 1) axi_wr(A_DTR, {24'h0, txb[k]});      // xspi_fill_tx_fifo_8
      e0 = irq_edges;
      axi_wr(A_CR, cr & ~32'h100);                                         // release inhibit
      axi_wr(A_DGIER, 32'h80000000);
      t_irq = 0;
      if (late_pend) begin
        // the previous message's ISR was pending at the GIC and runs now, inside this message
        #(late_ns);
        late_pend = 0;
        $display("%0t INJECT late ISR of message %0d runs in message %0d (irq line=%b)", $time, msg_idx - 1, msg_idx, irq);
      end else if (msg_idx == late_at) begin
        // IRQ not serviced: spi_transfer_wait times out (200 ms on Linux, 300 us here: the wire transfer is long over)
        #300000;
        tmo_xfer = 1; late_pend = 1;
        $display("%0t INJECT message %0d: ETIMEDOUT, ISR left pending (irq line=%b)", $time, msg_idx, irq);
      end else
        while (irq_edges == e0 && t_irq < 2000) begin #1000; t_irq = t_irq + 1; end
      if (tmo_xfer) begin
      end else if (irq_edges == e0 && t_irq >= 2000) begin
        tmo_xfer = 1;
        $display("%0t XFER_TIMEOUT no TX_EMPTY irq (irq=%b)", $time, irq);
      end else begin
        #(irq_lat);
        axi_rd(A_IISR, isr); axi_wr(A_IISR, isr);                          // xilinx_spi_irq
        if (fix && !isr[2]) begin                                          // FIX: a late ISR finds no TX_EMPTY, returns IRQ_NONE, transfer_one keeps waiting
          $display("%0t FIX ISR without TX_EMPTY (isr=%08x): wait for this transfer's irq", $time, isr);
          t_irq = 0; while (irq_edges == e0 && t_irq < 2000) begin #1000; t_irq = t_irq + 1; end
          #(irq_lat);
          axi_rd(A_IISR, isr); axi_wr(A_IISR, isr);
        end
        if (isr[2] && msg_idx == stale_at) begin
          $display("%0t INJECT message %0d: ISR drains only %0d of %0d RX bytes", $time, msg_idx, nb - stale_n, nb);
          for (k = 0; k < nb - stale_n; k = k + 1) begin axi_rd(A_DRR, v); rxb[k] = v[7:0]; end
        end else if (isr[2]) for (k = 0; k < nb; k = k + 1) begin axi_rd(A_DRR, v); rxb[k] = v[7:0]; end
        else $display("%0t ISR without TX_EMPTY isr=%08x", $time, isr);
        axi_wr(A_DGIER, 32'h0);
      end
      axi_wr(A_SSR, 32'hFFFFFFFF);                                         // xspi_chipselect(is_high = 1)
      if (unprep) begin axi_rd(A_CR, cr); axi_wr(A_CR, cr & ~32'h02); end // xspi_unprepare_transfer_hardware
      msg_idx = msg_idx + 1;
      axi_rd(A_SR, v);
      if (trace || !v[0]) $display("%0t after message SR=%08x (RX_EMPTY=%b)", $time, v, v[0]);
    end
  endtask

  // ---------------------------------------------------------------- pad edge timing log
  real t_now, last_sck_fall = 0, last_cs_rise = 0, last_cs_fall = 0, last_sck_rise = 0;
  integer n_rise_in_cs = 0;
  real gap_max = 0;
  always @(negedge cs_pad) begin
    t_now = $realtime; last_cs_fall = t_now; n_rise_in_cs = 0; gap_max = 0;
    $display("%0t EDGE CS_fall cs_high_width=%0.1f ns pc0=%0d", $time, t_now - last_cs_rise, u_chip.pc0);
  end
  always @(posedge cs_pad) begin
    t_now = $realtime; last_cs_rise = t_now;
    $display("%0t EDGE CS_rise last_sck_fall_to_cs_rise=%0.1f ns rises=%0d max_rise_gap=%0.1f pc0=%0d",
             $time, t_now - last_sck_fall, n_rise_in_cs, gap_max, u_chip.pc0);
  end
  always @(posedge sck_pad) begin
    t_now = $realtime;
    if (n_rise_in_cs == 0) $display("%0t EDGE first_SCK_rise cs_fall_to_rise=%0.1f ns", $time, t_now - last_cs_fall);
    else if (t_now - last_sck_rise > gap_max) gap_max = t_now - last_sck_rise;
    last_sck_rise = t_now; n_rise_in_cs = n_rise_in_cs + 1;
  end
  always @(negedge sck_pad) last_sck_fall = $realtime;
  always @(irq) if (trace) $display("%0t IRQ=%b last_sck_fall_ago=%0.1f cs=%b", $time, irq, $realtime - last_sck_fall, cs_pad);
  // MISO change relative to SCK edges (data bits only, after the command byte)
  always @(miso_pad) if (trace >= 2) $display("%0t MISO=%b oe=%b after_fall=%0.1f pc0=%0d pel_locked=%b err=%b per=%04x",
      $time, miso_pad, chip_oe[4], $realtime - last_sck_fall, u_chip.pc0, u_chip.u_pel.locked, u_chip.u_pel.err, u_chip.u_pel.period_q);

  // ---------------------------------------------------------------- test
  reg [7:0] want [0:3];
  integer rep, npass, ok, j;
  initial begin
    $timeformat(-9, 0, " ns", 10);
    mode_r = mode_i[1:0];
    #203 rstn = 1;
    wait (pass == 1 || fail != 0);
    if (fail != 0) begin
      $display("LOAD_FAIL fail=%0d section=%02x got=%02x want=%02x", fail, fs, fg, fw);
      $finish;
    end
    $display("%0t LOAD_OK mode=%0d run=%b pc0=%0d (N=%0d PHASE_PS=%0d PPM=%0d)", $time, mode_i, u_chip.run, u_chip.pc0, n_val, phase_ps, ppm);
    #20000;
    drv_probe();
    #(xfer_gap);
    npass = 0;
    for (rep = 0; rep < reps; rep = rep + 1) begin
      want[0] = 8'h5A ^ n_val[7:0] ^ (rep * 8'h31); want[1] = 8'hA5 ^ (rep * 8'h17);
      want[2] = 8'h0F ^ n_val[7:0] ^ (rep * 8'h53); want[3] = 8'hF0 ^ (rep * 8'h71);
      if (readonly) begin want[0] = 8'hA5; want[1] = 8'h5A; want[2] = 8'hC3; want[3] = 8'h3C; end
      if (rep == inj_at) begin
        for (j = 0; j < inj_n; j = j + 1) axi_wr(A_DTR, 32'h80);
        axi_rd(A_SR, v); $display("%0t INJECT %0d DTR byte(s) before rep %0d, SR=%08x", $time, inj_n, rep, v);
      end
      if (!readonly) begin
        nb = 5; txb[0] = 8'h00; for (j = 0; j < 4; j = j + 1) txb[j + 1] = want[j];
        drv_message();
        #(xfer_gap);
      end
      nb = 5; txb[0] = 8'h80; for (j = 1; j < 5; j = j + 1) txb[j] = 8'h00;
      for (j = 0; j < 5; j = j + 1) rxb[j] = 8'hxx;
      drv_message();
      ok = !tmo_xfer && rxb[1] === want[0] && rxb[2] === want[1] && rxb[3] === want[2] && rxb[4] === want[3];
      if (ok) npass = npass + 1;
      $display("RESULT MODE=%0d N=%0d PHASE_PS=%0d PPM=%0d rep=%0d ok=%0d tmo=%0d want=%02x%02x%02x%02x got=%02x%02x%02x%02x cmd_rx=%02x pel_locked=%b pel_err=%b pel_per=%04x pc0=%0d",
               mode_i, n_val, phase_ps, ppm, rep, ok, tmo_xfer, want[0], want[1], want[2], want[3],
               rxb[1], rxb[2], rxb[3], rxb[4], rxb[0], u_chip.u_pel.locked, u_chip.u_pel.err, u_chip.u_pel.period_q, u_chip.pc0);
      #(xfer_gap);
    end
    $display("DONE MODE=%0d N=%0d PHASE_PS=%0d PPM=%0d pass=%0d/%0d t=%0t", mode_i, n_val, phase_ps, ppm, npass, reps, $time);
    $finish;
  end

  initial #400000000 begin
    $display("TIMEOUT N=%0d PHASE_PS=%0d pass=%0d/%0d", n_val, phase_ps, npass, reps);
    $finish;
  end
endmodule
`default_nettype wire
