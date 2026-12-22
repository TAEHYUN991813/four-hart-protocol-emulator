// 핀 변화 시점만 기록해 긴 구간을 담는 이벤트 기반 로직 분석기
`default_nettype none

// Event capture: stores {pins, dt} only when a watched pin changes, so each entry can
// span far more time than a sample-per-clock buffer. dt counts prescaled ticks since the
// previous entry; a saturated dt writes a filler entry with dt=255. The prescaler
// restarts at arm, so the same pin pattern after an arm always gives the same dt values.
//
// Both modes record into the 512-word SRAM on the mem_* port, outside this module
// (branch int5; before it the default mode wrote the frame buffer below). `deep`, taken
// at arm, picks the size:
// - Default: entries 0 to 31 at SRAM words 0 to 31 (base stays 0). While ext_busy (the
//   transmitter reads the frame) the capture pauses, so pin changes in that window are
//   not recorded, as when it shared the frame buffer.
// - Deep: ext_busy does not pause it. Write number w (counted from arm) goes to SRAM word
//   w mod 512, and draddr reads the entries in time order: entry 0 is the oldest one
//   kept, at SRAM word base.
// The port is the capture's while it records; a read in that time may see a write.
//
// The frame buffer of the line frames (SU line mode) lives in the core's shared SRAM (pe_shm); fb_ok tells the
// top level when it may be written (idle, and no transmitter reading it). capview keeps
// CAP_R as it was when the default capture wrote the frame buffer itself: bit w is set
// when a default capture writes entry w, cleared when frame buffer word w is written in
// the shared SRAM (fbw), and all bits are cleared when a deep capture is armed. view
// tells the host whether word vaddr of CAP_R is to be read from the capture SRAM (entry)
// or the frame buffer.
//
// Trigger: ARMED waits for the first clock where (pins & tmask) == (tval & tmask) and,
// with an edge selected (tedge[4:3]), pin tedge[2:0] makes that edge; with no edge
// selected, a watched pin must change in that clock instead. tmask = 0 with no edge is
// the first watched change. That clock writes the trigger entry and starts RUN, which
// records until the memory holds 32 (default) or 512 (deep) entries.
// Pre-trigger (deep only, pre != 0): ARMED already records changes and fillers and keeps
// the last pre x 64 of them; tpos is the index of the trigger entry.
module pe_capture (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        clear,
    input  wire [7:0]  pins,
    input  wire [7:0]  mask,
    input  wire [3:0]  prescale,
    input  wire        deep,      // use the SRAM; taken at arm
    input  wire [2:0]  pre,       // deep only: entries kept before the trigger, x 64; taken at arm
    input  wire [7:0]  tmask,     // trigger pattern: pins that must equal tval
    input  wire [7:0]  tval,
    input  wire [4:0]  tedge,     // [4] falling, [3] rising edge of pin [2:0]; both 0 = no edge
    input  wire        arm,
    input  wire        stop,
    input  wire        ext_busy,  // a transmitter reads the frame buffer
    output wire        fb_ok,     // the frame buffer may be written: idle and not ext_busy
    input  wire        fbw,       // frame buffer word fbw_word is written at this edge
    input  wire [5:0]  fbw_word,
    input  wire [8:0]  draddr,    // entry to read (0 = oldest kept)
    input  wire [5:0]  vaddr,     // CAP_R word whose capview bit is asked for
    output wire        view,      // that word holds a default-mode entry (read the SRAM)
    output wire        mem_we,    // SRAM port (its read data goes to the host directly)
    output wire [8:0]  mem_addr,
    output wire [15:0] mem_wdata,
    output reg  [9:0]  count,
    output reg  [1:0]  state,
    output reg         deep_on,   // the memory of the current or last capture
    output reg         trig,      // the trigger entry is written
    output reg  [8:0]  tpos       // its index
);

  localparam S_IDLE = 2'd0, S_ARMED = 2'd1, S_RUN = 2'd2;

  reg  [7:0]  last;
  reg  [7:0]  dt;
  reg  [14:0] div;
  reg  [8:0]  base;
  reg  [2:0]  pre_q;

  wire [14:0] div_mask = (15'd1 << prescale) - 15'd1;
  wire        tick     = ((div & div_mask) == div_mask);
  wire        changed  = |((pins ^ last) & mask);
  wire        overflow = tick && (dt == 8'd255);

  wire        epin     = pins[tedge[2:0]];
  wire        elast    = last[tedge[2:0]];
  wire        edge_hit = (tedge[3] && epin && !elast) || (tedge[4] && !epin && elast);
  wire        trig_hit = (((pins ^ tval) & tmask) == 8'd0) &&
                         ((tedge[4:3] != 2'd0) ? edge_hit : changed);

  // rec: dt counts, and changes and fillers are written. Without pre-trigger, ARMED
  // records nothing and dt stays 0, so the trigger entry has dt = 0.
  wire        pre_on   = deep_on && (pre_q != 3'd0);
  wire        rec      = (state == S_RUN) || (state == S_ARMED && pre_on);
  wire        wr_trig  = (state == S_ARMED) && trig_hit;
  wire        pause    = ext_busy && !deep_on;
  wire        wr       = (wr_trig || (rec && (changed || overflow))) && !pause;
  // Before the trigger the ring keeps pre x 64 entries: a new one then drops the oldest.
  wire        drop     = (state == S_ARMED) && !wr_trig && (count[8:0] == {pre_q, 6'd0});
  wire        last_ent = (count[8:0] == (deep_on ? 9'd511 : 9'd31));
  assign      fb_ok    = (state == S_IDLE) && !ext_busy;

  assign mem_we    = wr;
  assign mem_addr  = base + (mem_we ? count[8:0] : draddr);
  assign mem_wdata = {pins, dt};

  // A default capture writes entry count[4:0] in every clock wr is set, also in an arm,
  // stop or clear clock (as it wrote the frame buffer word before); a frame buffer write
  // and wr never meet (writes need fb_ok, idle, against armed or running).
  reg  [31:0] capview;
  assign view = !vaddr[5] && capview[vaddr[4:0]];
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      capview <= 32'd0;
    end else begin
      if (fbw && !fbw_word[5]) capview[fbw_word[4:0]] <= 1'b0;
      if (wr && !deep_on) capview[count[4:0]] <= 1'b1;
      if (arm && deep && !clear) capview <= 32'd0;
    end
  end

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      last    <= 8'd0;
      dt      <= 8'd0;
      div     <= 15'd0;
      count   <= 10'd0;
      state   <= S_IDLE;
      base    <= 9'd0;
      pre_q   <= 3'd0;
      deep_on <= 1'b0;
      trig    <= 1'b0;
      tpos    <= 9'd0;
    end else if (clear) begin
      dt    <= 8'd0;
      count <= 10'd0;
      state <= S_IDLE;
      base  <= 9'd0;
      trig  <= 1'b0;
      tpos  <= 9'd0;
    end else begin
      last <= pins;
      div  <= div + 15'd1;

      if (arm) begin
        // Restart the prescaler so the tick grid is aligned to the arm, not to reset.
        div     <= 15'd0;
        dt      <= 8'd0;
        count   <= 10'd0;
        state   <= S_ARMED;
        base    <= 9'd0;
        pre_q   <= pre;
        deep_on <= deep;
        trig    <= 1'b0;
        tpos    <= 9'd0;
      end else if (stop) begin
        state <= S_IDLE;
      end else begin
        if (wr) begin
          dt <= 8'd0;
          if (drop) base <= base + 9'd1;
          else count <= count + 10'd1;
          if (wr_trig) begin
            trig <= 1'b1;
            tpos <= count[8:0];
          end
          if (wr_trig || state == S_RUN) state <= last_ent ? S_IDLE : S_RUN;
        end else if (rec && tick && !pause) begin
          dt <= dt + 8'd1;
        end
      end
    end
  end

endmodule
