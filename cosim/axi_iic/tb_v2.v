// 수정하지 않은 Xilinx AXI IIC(VHDL) 가 host 가 되어 칩의 i2c_target 펌웨어와 쓰기·읽기 거래를 하고 N 별 합격을 판정하는 V2 공동 시뮬레이션 시험대
`timescale 1ns/1ps
`default_nettype none
module tb_v2;
  // Plusargs: +PHASE_PS=<ps> first chip clock edge after the AXI clock edge,
  //           +PPM=<ppm> chip period = 20 ns x (1 + ppm/1e6) (48 MHz board clock = +41667),
  //           +N=<0..31> GPI skew value on ui_in[7:3], +REPS=<k> transactions per run.
  integer phase_ps, ppm, n_val, reps;
  real    half_ns;

  // AXI IIC clock: 100 MHz, as on the KD240 PL (pl_clk0).
  reg aclk = 0;
  always #5 aclk = ~aclk;

  // Chip clock: separate generator with phase and ppm offset.
  reg cclk = 0;
  initial begin
    if (!$value$plusargs("PHASE_PS=%d", phase_ps)) phase_ps = 0;
    if (!$value$plusargs("PPM=%d", ppm)) ppm = 0;
    if (!$value$plusargs("N=%d", n_val)) n_val = 0;
    if (!$value$plusargs("REPS=%d", reps)) reps = 1;
    half_ns = 10.0 * (1.0 + ppm / 1000000.0);
    #(phase_ps / 1000.0);
    forever #(half_ns) cclk = ~cclk;
  end

  reg rstn = 0;

  // Open-drain I2C bus with pull-ups: every driver pulls low or releases (z).
  tri1 scl, sda;
  wire scl_o, scl_t, sda_o, sda_t, iic2intc_irpt;
  assign scl = scl_t ? 1'bz : scl_o;
  assign sda = sda_t ? 1'bz : sda_o;
  wire [7:0] uo, chip_o, chip_oe;
  assign scl = chip_oe[6] ? chip_o[6] : 1'bz;  // chip P6 = SCL
  assign sda = chip_oe[7] ? chip_o[7] : 1'bz;  // chip P7 = SDA

  // AXI-Lite signals.
  reg  [8:0]  awaddr = 0; reg awvalid = 0; wire awready;
  reg  [31:0] wdata = 0;  reg wvalid = 0;  wire wready;
  wire [1:0]  bresp; wire bvalid; reg bready = 0;
  reg  [8:0]  araddr = 0; reg arvalid = 0; wire arready;
  wire [31:0] rdata; wire [1:0] rresp; wire rvalid; reg rready = 0;

  // Unmodified Xilinx AXI IIC, same parameters as the KD240 host (100 kHz, 100 MHz ACLK).
  axi_iic #(.C_S_AXI_ADDR_WIDTH(9), .C_S_AXI_DATA_WIDTH(32), .C_IIC_FREQ(100000),
            .C_TEN_BIT_ADR(0), .C_GPO_WIDTH(1), .C_S_AXI_ACLK_FREQ_HZ(100000000),
            .C_SCL_INERTIAL_DELAY(0), .C_SDA_INERTIAL_DELAY(0), .C_SDA_LEVEL(1),
            .C_SMBUS_PMBUS_HOST(0), .C_DEFAULT_VALUE(8'h00), .C_FAMILY("zynquplus"))
  u_iic (.s_axi_aclk(aclk), .s_axi_aresetn(rstn), .iic2intc_irpt(iic2intc_irpt),
         .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready),
         .s_axi_wdata(wdata), .s_axi_wstrb(4'hf), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
         .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
         .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready),
         .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
         .sda_i(sda), .sda_o(sda_o), .sda_t(sda_t), .scl_i(scl), .scl_o(scl_o), .scl_t(scl_t), .gpo());

  // FPGA host sequencer (mode 1): loads firmware/i2c_target.pe over host SPI, then HALT.
  wire sck, cs_n, mosi;
  wire [31:0] pass, fail;
  wire [7:0]  section, last_rx, fs, fg, fw;
  pe_fpga_host u_host (.clk(cclk), .rst_n(rstn), .mode(2'd1), .sck(sck), .cs_n(cs_n), .mosi(mosi), .miso(uo[0]),
      .pass_count(pass), .fail_count(fail), .section(section), .last_rx(last_rx),
      .fail_section(fs), .fail_got(fg), .fail_want(fw));

  tt_um_taehyun9999_protocol_emulator u_chip (.ui_in({n_val[4:0], mosi, cs_n, sck}), .uo_out(uo),
      .uio_in({sda, scl, 6'h3f}), .uio_out(chip_o), .uio_oe(chip_oe), .ena(1'b1), .clk(cclk), .rst_n(rstn));

  // ---------------------------------------------------------------- AXI-Lite BFM
  localparam [8:0] A_ISR = 9'h020, A_IER = 9'h028, A_SOFTR = 9'h040, A_CR = 9'h100, A_SR = 9'h104,
                   A_TXF = 9'h108, A_RXF = 9'h10C, A_RXOCY = 9'h118, A_PIRQ = 9'h120;
  localparam [31:0] F_START = 32'h100, F_STOP = 32'h200;

  task axi_wr(input [8:0] a, input [31:0] d);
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
    end
  endtask

  task axi_rd(input [8:0] a, output [31:0] d);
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
    end
  endtask

  task cr_wr(input [31:0] d);      begin axi_wr(A_CR, d); end endtask
  task txf_wr(input [31:0] d);     begin axi_wr(A_TXF, d); end endtask
  task sr_rd(output [31:0] d);     begin axi_rd(A_SR, d); end endtask
  task rxf_rd(output [31:0] d);    begin axi_rd(A_RXF, d); end endtask
  task isr_rd(output [31:0] d);    begin axi_rd(A_ISR, d); end endtask
  // ISR is toggle-on-write: writing back the read value clears every set bit.
  task isr_clr;
    reg [31:0] v;
    begin isr_rd(v); if (v != 0) axi_wr(A_ISR, v); end
  endtask

  // Reset the controller, flush the TX FIFO, allow 16 RX bytes before throttling, enable.
  task iic_init;
    begin
      axi_wr(A_SOFTR, 32'h0000000A);
      #500;
      axi_wr(A_PIRQ, 32'h0000000F);
      cr_wr(32'h00000002);
      cr_wr(32'h00000001);
      isr_clr();
    end
  endtask

  // Wait until the bus went busy and idle again (or a timeout). Returns timeout flag.
  task wait_idle(input integer tmo_us, output reg tmo);
    reg [31:0] s; integer t; reg seen_bb;
    begin
      tmo = 0; seen_bb = 0; t = 0;
      sr_rd(s);
      while (t < tmo_us) begin
        #1000; t = t + 1;
        sr_rd(s);
        if (s[2]) seen_bb = 1;
        if (seen_bb && !s[2]) t = tmo_us + 1;
      end
      if (t == tmo_us) tmo = 1;
    end
  endtask

  // ---------------------------------------------------------------- transactions
  // Board shape (fpga/board/pe_xfer.py): w5@0x42 [0x00 d0 d1 d2 d3], then w1@0x42 [0x00] + Sr + r4@0x42.
  reg [7:0]  want [0:3];
  reg [7:0]  got  [0:3];
  reg [31:0] isr, sr, ocy, v;
  reg        tmo, wnack, rnack, ok;
  integer    rep, k, nrx, npass;

  task do_write(output reg nack);
    begin
      isr_clr();
      txf_wr(F_START | 32'h84);
      txf_wr(32'h00);
      txf_wr(want[0]);
      txf_wr(want[1]);
      txf_wr(want[2]);
      txf_wr(F_STOP | want[3]);
      wait_idle(3000, tmo);
      isr_rd(isr); sr_rd(sr);
      nack = isr[1] | tmo | !sr[7];
      if (nack) begin
        $display("%0t ns   write: isr=%08x sr=%08x tmo=%0d (ISR[1]=Txer, SR[7]=TX_FIFO_Empty)", $time, isr, sr, tmo);
        cr_wr(32'h00000003); cr_wr(32'h00000001);  // flush what the NACK left in the TX FIFO
      end
    end
  endtask

  task do_read(output reg nack, output integer n);
    begin
      isr_clr();
      txf_wr(F_START | 32'h84);
      txf_wr(32'h00);
      txf_wr(F_START | 32'h85);
      txf_wr(F_STOP | 32'h04);
      wait_idle(3000, tmo);
      isr_rd(isr); sr_rd(sr);
      n = 0;
      if (!sr[6]) begin
        axi_rd(A_RXOCY, ocy);
        n = ocy[3:0] + 1;
        for (k = 0; k < n; k = k + 1) begin rxf_rd(v); if (k < 4) got[k] = v[7:0]; end
      end
      // ISR[1] (Txer) also records the master's own NACK on the last read byte, so an
      // address NACK shows as Txer with no byte received.
      nack = tmo | (isr[1] && n == 0);
      if (nack || n != 4)
        $display("%0t ns   read: isr=%08x sr=%08x tmo=%0d nrx=%0d", $time, isr, sr, tmo, n);
    end
  endtask

  // Bus activity counters for the log; +TRACE=1 prints every SCL/SDA change with the chip pc.
  integer starts = 0, stops = 0, scl_falls = 0, trace = 0;
  initial if (!$value$plusargs("TRACE=%d", trace)) trace = 0;
  always @(scl or sda) if (trace) $display("%0t TRACE scl=%b sda=%b oe=%b%b pc0=%0d", $time, scl, sda, chip_oe[6], chip_oe[7], u_chip.pc0);
  always @(negedge sda) if (scl === 1'b1) starts = starts + 1;
  always @(posedge sda) if (scl === 1'b1) stops = stops + 1;
  always @(negedge scl) scl_falls = scl_falls + 1;

  initial begin
    $timeformat(-9, 0, " ns", 10);
    #203 rstn = 1;
    // Firmware load: the sequencer counts one pass at HALT, or a failure on a bad chip ID.
    wait (pass == 1 || fail != 0);
    if (fail != 0) begin
      $display("LOAD_FAIL fail=%0d section=%02x got=%02x want=%02x", fail, fs, fg, fw);
      $finish;
    end
    $display("%0t ns LOAD_OK run=%b pc0=%0d (N=%0d PHASE_PS=%0d PPM=%0d)", $time, u_chip.run, u_chip.pc0, n_val, phase_ps, ppm);
    #20000;
    iic_init();
    npass = 0;
    for (rep = 0; rep < reps; rep = rep + 1) begin
      want[0] = 8'h5A ^ n_val[7:0] ^ (rep * 8'h31); want[1] = 8'hA5 ^ (rep * 8'h17);
      want[2] = 8'h0F ^ n_val[7:0] ^ (rep * 8'h53); want[3] = 8'hF0 ^ (rep * 8'h71);
      got[0] = 0; got[1] = 0; got[2] = 0; got[3] = 0;
      do_write(wnack);
      rnack = 1; nrx = 0;
      if (!wnack) do_read(rnack, nrx);
      ok = !wnack && !rnack && nrx == 4 && got[0] == want[0] && got[1] == want[1] && got[2] == want[2] && got[3] == want[3];
      if (ok) npass = npass + 1;
      $display("RESULT N=%0d PHASE_PS=%0d PPM=%0d rep=%0d ok=%0d wnack=%0d rnack=%0d nrx=%0d want=%02x%02x%02x%02x got=%02x%02x%02x%02x scl=%b sda=%b pc0=%0d",
               n_val, phase_ps, ppm, rep, ok, wnack, rnack, nrx, want[0], want[1], want[2], want[3], got[0], got[1], got[2], got[3], scl, sda, u_chip.pc0);
      if (!ok) begin
        // Recover for the next rep: SOFTR clears the bus-busy flag the controller keeps
        // after an aborted transfer (the Linux xiic driver also reinitialises on error).
        // The target resynchronises on the next START or STOP it sees (firmware rxbyte).
        iic_init();
        #500000;
      end
      #100000;
    end
    $display("DONE N=%0d PHASE_PS=%0d PPM=%0d pass=%0d/%0d starts=%0d stops=%0d scl_falls=%0d t=%0t",
             n_val, phase_ps, ppm, npass, reps, starts, stops, scl_falls, $time);
    $finish;
  end

  initial #200000000 begin
    $display("TIMEOUT N=%0d PHASE_PS=%0d pass=%0d/%0d starts=%0d stops=%0d scl_falls=%0d", n_val, phase_ps, npass, reps, starts, stops, scl_falls);
    $finish;
  end
endmodule
`default_nettype wire
