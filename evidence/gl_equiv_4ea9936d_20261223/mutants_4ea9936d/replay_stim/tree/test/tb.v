`default_nettype none
`timescale 1ns / 1ps

/* This testbench just instantiates the module and makes some convenient wires
   that can be driven / tested by the cocotb test.py.
*/
module tb ();

  // Dump the signals to a FST file. You can view it with gtkwave or surfer.
  // -DNODUMP leaves it out (the long SDF gate-level runs).
`ifndef NODUMP
  initial begin
    $dumpfile("tb.fst");
    // (replay stimulus copy, sub2 12-23) only the miter inputs: pins and the five SRAM macro outputs
    $dumpvars(0, tb.clk, tb.rst_n, tb.ena, tb.ui_in, tb.uio_in);
    $dumpvars(0, tb.user_project.u_prog.u_sram.A_DOUT, tb.user_project.u_prog1.u_sram.A_DOUT, tb.user_project.u_capmem.u_sram.A_DOUT);
    $dumpvars(0, tb.user_project.u_shm.u_sram.u_sram.A_DOUT, tb.user_project.u_shm1.u_sram.u_sram.A_DOUT);
    #1;
  end
`endif

  // Wire up the inputs and outputs:
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  wire [7:0] uio_in;
  reg [7:0] ext_oe;
  reg [7:0] ext_out;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;

  // Protocol bus: the chip drives enabled pins, the test drives ext_*, and released
  // lines float high through the external pull-ups.
`ifdef ETH_PB
  // 4c (test/eth_pb_mode.py): the 10BASE-T tests run unchanged on the Protocol Block. The
  // receive line the tests drive on ui_in[7] goes to P6 as the bench's own drive.
  wire [7:0] ext_oe_m  = ext_oe | 8'h40;
  wire [7:0] ext_out_m = (ext_out & ~8'h40) | {1'b0, ui_in[7], 6'd0};
`else
  wire [7:0] ext_oe_m  = ext_oe;
  wire [7:0] ext_out_m = ext_out;
`endif
`ifdef WAND_BUS
  // v2 C2 (test/test_v2_c2.py): wired-AND line, as on the board's pad model: a line is low
  // when either side drives it low, so a chip 1 against a test 0 shows on the line.
  wire [7:0] bus = (~uio_oe | uio_out) & (~ext_oe_m | ext_out_m);
`else
  wire [7:0] bus = (uio_out & uio_oe) | (ext_out_m & ext_oe_m & ~uio_oe) | (~uio_oe & ~ext_oe_m);
`endif
`ifdef WAND_BUS
  // the line reaches the chip input WAND_DLY ns late (pad, board and TT mux delay; one clock
  // is 20 ns), so a drive change shows on the synchronizers a clock later than in zero delay
  assign #(`WAND_DLY) uio_in = bus;
`else
  assign uio_in = bus;
`endif

  // Single-bit names so cocotb can wait on an edge of each line.
  wire p0 = bus[0];
  wire p1 = bus[1];
  wire p2 = bus[2];
  wire p3 = bus[3];
  wire p4 = bus[4];
  wire p5 = bus[5];
  wire p6 = bus[6];
  wire p7 = bus[7];

  // Ethernet pins (uo[6]=TD+, uo[7]=TD- while Ethernet is enabled).
`ifdef ETH_PB
  // TD+/TD- on the Protocol Block's P4/P5, as the board reads them: a released pin is 0 (the
  // board's pull-down, director decision D1 of 2026-11-30; docs/bringup.md, RP2 pull-down).
  wire td_p = uio_out[4] & uio_oe[4];
  wire td_n = uio_out[5] & uio_oe[5];
`else
  wire td_p = uo_out[6];
  wire td_n = uo_out[7];
`endif

  // Replace tt_um_example with your module name:
  tt_um_taehyun9999_protocol_emulator user_project (
      .ui_in  (ui_in),    // Dedicated inputs
      .uo_out (uo_out),   // Dedicated outputs
      .uio_in (uio_in),   // IOs: Input path
      .uio_out(uio_out),  // IOs: Output path
      .uio_oe (uio_oe),   // IOs: Enable path (active high: 0=input, 1=output)
      .ena    (ena),      // enable - goes high when design is selected
      .clk    (clk),      // clock
      .rst_n  (rst_n)     // not reset
  );

`ifndef GL_TEST
  // PINS bits 7 (rel_idle) and 3 (lead1) of the Protocol Block were unused before 2026-11-24:
  // a firmware write with one of them set is printed (PE_SU_ABSORB_PLAN 19.10). RTL runs
  // only: the gate-level netlist has no u_pblock hierarchy.
  always @(posedge clk)
    if (rst_n && user_project.u_pblock.wr && !user_project.u_pblock.stall && user_project.u_pblock.sel == 5'd1 &&
        (user_project.u_pblock.wdata & 8'h88) != 8'd0)
      $display("PE_SU_PINS_B73 tb.user_project.u_pblock t=%0t PINS=%02x", $time, user_project.u_pblock.wdata);
  // W01 or W11 = 0 in table mode with a unit of at least two clocks (half-clock units: four):
  // one-segment bits since 2026-11-24, 256 units before.
  // Sampled where a bit starts (t_bit), with the settings that bit uses: a table-mode bit whose
  // W[b][1] is 0 with a unit of at least two clocks (half-clock units in force: four). Every
  // such bit is counted (w0_long_n, read by test_su's positive control); one line is printed
  // per frame. Hermes G4 review: the frame-start sample missed DIVI or W changed in a frame.
  integer w0_long_n = 0;
  reg     w0_said = 1'b0;
  wire    w0_long = user_project.u_pblock.t_bit && user_project.u_pblock.tbl && user_project.u_pblock.nb_kind != 2'd3 &&
                    ((user_project.u_pblock.nb_cur[0] ? user_project.u_pblock.w11 : user_project.u_pblock.w01) == 8'd0) &&
                    (user_project.u_pblock.hme ? (user_project.u_pblock.divi == 8'd0 || user_project.u_pblock.divi >= 8'd4) : (user_project.u_pblock.divi != 8'd1));
  always @(posedge clk) begin
    if (!user_project.u_pblock.act && !user_project.u_pblock.t_bit) w0_said <= 1'b0;
    if (rst_n && w0_long) begin
      w0_long_n = w0_long_n + 1;
      if (!w0_said)
        $display("PE_SU_W0_LONG tb.user_project.u_pblock t=%0t W01=%02x W11=%02x DIVI=%02x hm=%0d", $time,
                 user_project.u_pblock.w01, user_project.u_pblock.w11, user_project.u_pblock.divi, user_project.u_pblock.hme);
      w0_said <= 1'b1;
    end
  end
`endif

`ifdef SDF_FILE
  // Gate-level timing: back-annotate the delays of one STA corner onto the netlist.
  // Off by default; `make GATES=yes SDF=<file.sdf>` defines SDF_FILE (see Makefile).
  initial $sdf_annotate(`SDF_FILE, user_project);
`endif

endmodule
