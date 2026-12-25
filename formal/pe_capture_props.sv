// pe_capture를 독립 참조 모델과 비교해 상태, 개수, 트리거, 저장 내용, 깊은 메모리 포트를 증명하는 formal 래퍼
`default_nettype none

module pe_capture_props (
    input wire       clk,
    input wire       rst_n,
    input wire       clear,
    input wire [7:0] pins,
    input wire [7:0] mask,
    input wire [3:0] prescale,
    input wire       deep,
    input wire [2:0] pre,
    input wire [7:0] tmask,
    input wire [7:0] tval,
    input wire [4:0] tedge,
    input wire       arm,
    input wire       stop,
    input wire       fbw,
    input wire [5:0] fbw_word,
    input wire       ext_busy,
    input wire [5:0] sel,
    input wire [8:0] dsel
);

  wire [9:0]  count;
  wire [1:0]  state;
  wire        mem_we, deep_on, trig, view, fb_ok;
  wire [8:0]  mem_addr, tpos;
  wire [15:0] mem_wdata;

  // The capview query always looks at one symbolic word, sel, and the capture memory read
  // address is one symbolic entry, dsel; the solver chooses both and holds them. The
  // frame buffer itself is in the shared SRAM since branch int5 (B1): only its writes
  // (fbw, the word written at this edge) reach the capture, for capview.
  // The SRAM itself is not modelled: the claims are on its port (what is written where,
  // and which word a read addresses), and the SRAM is a plain memory.
  pe_capture dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .pins(pins), .mask(mask),
      .prescale(prescale), .deep(deep), .pre(pre), .tmask(tmask), .tval(tval),
      .tedge(tedge), .arm(arm), .stop(stop), .ext_busy(ext_busy), .fb_ok(fb_ok),
      .fbw(fbw), .fbw_word(fbw_word), .draddr(dsel), .vaddr(sel), .view(view),
      .mem_we(mem_we), .mem_addr(mem_addr),
      .mem_wdata(mem_wdata), .count(count), .state(state), .deep_on(deep_on),
      .trig(trig), .tpos(tpos)
  );

  // Start in reset; keep sel and dsel constant.
  reg init = 1'b1;
  reg [5:0] sel_q;
  reg [8:0] dsel_q;
  always @(posedge clk) begin
    init   <= 1'b0;
    sel_q  <= sel;
    dsel_q <= dsel;
  end
  always @(*) if (init) assume (!rst_n);
  always @(*) if (!init) assume (sel == sel_q && dsel == dsel_q);

  // Reference model, written from the spec in pe_capture's header comment and
  // docs/capture.md. Entries are counted by write number: m_w counts every write since
  // arm (mod 512), the kept entries are the last m_cnt of them, and m_base counts the
  // writes dropped from the front, so entry 0 is write number m_base.
  localparam IDLE = 2'd0, ARMED = 2'd1, RUN = 2'd2;
  reg [7:0]  m_prev;
  reg [7:0]  m_dt;
  reg [14:0] m_div;
  reg [9:0]  m_cnt;
  reg [8:0]  m_w;
  reg [8:0]  m_base;
  reg [1:0]  m_st;
  reg        m_deep;
  reg [2:0]  m_pre;
  reg        m_trig;
  reg [8:0]  m_tpos;
  reg        m_view;  // CAP_R word sel holds a default-mode entry (docs/capture.md)

  wire        m_tick  = &(m_div | ~((15'd1 << prescale) - 15'd1));
  wire        m_chg   = ((pins ^ m_prev) & mask) != 8'd0;
  wire        m_now   = pins[tedge[2:0]];
  wire        m_was   = m_prev[tedge[2:0]];
  wire        m_edge  = (tedge[3] && !m_was && m_now) || (tedge[4] && m_was && !m_now);
  wire        m_match = (pins & tmask) == (tval & tmask);
  wire        m_hit   = m_match && (tedge[4:3] == 2'd0 ? m_chg : m_edge);
  wire [9:0]  m_keepn = {1'b0, m_pre, 6'd0};               // entries kept before the trigger
  wire        m_early = m_deep && m_pre != 3'd0;           // records while armed
  wire [9:0]  m_full  = m_deep ? 10'd512 : 10'd32;
  wire        m_pause = ext_busy && !m_deep;
  wire        m_first = (m_st == ARMED) && m_hit;
  wire        m_rec   = (m_st == RUN) || (m_st == ARMED && m_early);
  wire        m_write = (m_first || (m_rec && (m_chg || (m_tick && m_dt == 8'hff)))) && !m_pause;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      m_prev <= 8'd0; m_dt <= 8'd0; m_div <= 15'd0; m_cnt <= 10'd0; m_w <= 9'd0;
      m_base <= 9'd0; m_st <= IDLE; m_deep <= 1'b0; m_pre <= 3'd0; m_trig <= 1'b0; m_tpos <= 9'd0;
      m_view <= 1'b0;
    end else begin
      // capview: a frame buffer write of word w ends the view of entry w, a default-mode
      // write of entry w (to SRAM word w, also in an arm, stop or clear clock, as it wrote
      // the frame buffer before) starts it, and arming a deep capture ends every view.
      if (fbw && fbw_word == sel) m_view <= 1'b0;
      if (m_write && !m_deep && {1'b0, m_cnt[4:0]} == sel) m_view <= 1'b1;
      if (arm && deep && !clear) m_view <= 1'b0;
      if (clear) begin
        m_dt <= 8'd0; m_cnt <= 10'd0; m_w <= 9'd0; m_base <= 9'd0; m_st <= IDLE;
        m_trig <= 1'b0; m_tpos <= 9'd0;
      end else begin
        m_prev <= pins;
        m_div  <= m_div + 15'd1;
        if (arm) begin
          m_div <= 15'd0; m_dt <= 8'd0; m_cnt <= 10'd0; m_w <= 9'd0; m_base <= 9'd0; m_st <= ARMED;
          m_deep <= deep; m_pre <= pre; m_trig <= 1'b0; m_tpos <= 9'd0;
        end else if (stop) begin
          m_st <= IDLE;
        end else if (m_write) begin
          m_dt <= 8'd0;
          m_w  <= m_w + 9'd1;
          if (m_first) begin
            m_trig <= 1'b1;
            m_tpos <= m_cnt[8:0];
          end
          // Before the trigger only the last m_keepn writes are kept.
          if (m_first || m_st == RUN || m_cnt != m_keepn) m_cnt <= m_cnt + 10'd1;
          else m_base <= m_base + 9'd1;
          if (m_first || m_st == RUN) m_st <= (m_cnt + 10'd1 == m_full) ? IDLE : RUN;
        end else if (m_rec && m_tick && !m_pause) begin
          m_dt <= m_dt + 8'd1;
        end
      end
    end
  end

  always @(*) begin
    if (rst_n && !init) begin
      assert (count == m_cnt);
      assert (state == m_st);
      assert (deep_on == m_deep);
      assert (trig == m_trig);
      assert (tpos == m_tpos);
      assert (state != 2'd3);
      assert (count <= m_full);
      if (state == ARMED) assert (!trig && count <= (m_early ? m_keepn : 10'd0));
      if (state == RUN) assert (trig && count >= 10'd1 && count < m_full);
      if (trig) assert (tpos < count);
      // The frame buffer may be written exactly while the capture is idle and no
      // transmitter reads it (the top level drops stores and FRAME_W otherwise).
      assert (fb_ok == (m_st == IDLE && !ext_busy));
      // SRAM port, both modes: write number m_w goes to SRAM word m_w, and a read of
      // entry dsel addresses the word of write number m_base + dsel (dropped + kept =
      // all writes).
      assert (m_base + m_cnt[8:0] == m_w);
      assert (mem_we == m_write);
      if (mem_we) assert (mem_addr == m_w && mem_wdata == {pins, m_dt});
      else assert (mem_addr == m_base + dsel);
      // CAP_R of a word that holds an entry reads SRAM word dsel itself (entry dsel).
      assert (view == (!sel[5] && m_view));
      if (view && !mem_we) assert (mem_addr == dsel);
    end
  end

  // Reachability checks: false on purpose, each must find a trace, or the proof above
  // may be vacuous. REACH: the 32-entry buffer fills. REACH_RING: a deep capture has
  // dropped old entries before the trigger and keeps 64 in front of it. REACH_FULL: a
  // deep capture fills all 512 entries.
`ifdef REACH
  always @(*) if (rst_n && !init) assert (count != 10'd32 || deep_on);
`endif
`ifdef REACH_RING
  always @(*) if (rst_n && !init) assert (!(trig && tpos == 9'd64 && m_w > 9'd66));
`endif
`ifdef REACH_FULL
  always @(*) if (rst_n && !init) assert (count != 10'd512);
`endif

endmodule
