// 하트 0 의 읽는 순간 찾기(P0~P3)와 하트 1~3 의 UART·I2C·DShot(P4~P7)을 한 칩 RTL 에서 함께 돌려 여덟 핀의 모든 edge 와 각 상대가 받은 것을 찍는 시험대
// Copy of evidence/sim_without_launcher_20261225/bench/nl_main.cpp (the SPI host of the search, unchanged),
// with core 1 loaded and run, a second host on the host port that follows a fixed time table,
// a C++ copy of I2cTarget of test/test_four_protocols.py on P5/P6 (i2ctgt=0 leaves the bus without a target),
// the record of every pin edge, and the UART / DShot decoders of that test applied to the record.
// usage: sb_main fw0=<hex> h1=<n> fw1=<hex> h3=<n> run0=<bits> run1=<bits> search=<0|1> tape=<0|1> i2ctgt=<0|1>
//                T=<ticks> S=<ticks> jit=<seed> win=<us> edges=<file or empty> tag=<text>
#include "Vnl_top.h"
#include "verilated.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fstream>
#include <map>
#include <string>
#include <vector>
typedef uint64_t u64; typedef int64_t i64;
static const double TICK_PS = 1e12 / 144e6;
static const u64 HALF = 10000;
static const i64 CLK = 20000;
enum { MOSI = 0, MISO = 1, SCK = 2, CS = 3, UTX = 4, SCL = 5, SDA = 6, DP = 7 };
static const u64 MOSI_PS = 45000, LEAD_PS = 3000000, TRAIL_PS = 1500000;
static VerilatedContext* ctx; static Vnl_top* top;
static u64 now_ps = 0, next_edge = 0; static int clk = 0;
static uint8_t ui = 2, oe = 0, out = 0;
static int miso_last = 1; struct Ev { u64 t; int lvl; }; static std::vector<Ev> medges;
static u64 rng = 1;
static double rnd() { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; return (rng >> 11) * (1.0 / 9007199254740992.0); }

// record of the eight pins: (pin, ps after the run command, level), inside the window only
struct PinEv { int pin; i64 t; int lvl; };
static std::vector<PinEv> rec; static bool recording = false; static u64 t0 = 0, t_end = 0; static int bus_last = -1;

// I2C target (I2cTarget of test_four_protocols.py): 7-bit address, ACKs its address and every byte
static const int I2C_ADDR = 0x50;
struct I2cT { bool active = false, acking = false, first = true, on = false; int n = 0, cur = 0, prev_scl = 1, prev_sda = 1; std::vector<int> bytes; } tgt;
static int lvl(int p) { return (top->bus >> p) & 1; }
static void ext_od(int p, int drive_low) {
  if (drive_low) { oe |= 1 << p; out &= ~(1 << p); } else { oe &= ~(1 << p); }
  top->ext_oe = oe; top->ext_out = out; top->eval();
}
static bool tgt_step() {
  int scl = lvl(SCL), sda = lvl(SDA); bool drove = false;
  if (scl == tgt.prev_scl && sda == tgt.prev_sda) return false;
  if (scl == 1 && tgt.prev_scl == 1 && sda != tgt.prev_sda) {
    if (sda == 0) { tgt.active = true; tgt.acking = false; tgt.n = 0; tgt.cur = 0; tgt.first = true; }
    else tgt.active = false;
  } else if (tgt.active && scl != tgt.prev_scl) {
    if (scl == 1 && tgt.n < 8) { tgt.cur = (tgt.cur << 1) | sda; tgt.n++; }
    else if (scl == 0 && tgt.n == 8 && !tgt.acking) {
      if (tgt.first && (tgt.cur >> 1) != I2C_ADDR) tgt.active = false;
      else { tgt.bytes.push_back(tgt.cur); tgt.first = false; ext_od(SDA, 1); drove = true; tgt.acking = true; }
    } else if (scl == 0 && tgt.acking && tgt.n == 9) { ext_od(SDA, 0); drove = true; tgt.acking = false; tgt.n = 0; tgt.cur = 0; }
    else if (scl == 1 && tgt.acking) tgt.n = 9;
  }
  tgt.prev_scl = scl; tgt.prev_sda = lvl(SDA);
  return drove;
}

static void after_eval() {
  for (int guard = 0; guard < 8; ++guard) {
    int b = top->bus;
    if (b != bus_last) {
      if (recording && now_ps >= t0 && now_ps < t_end)
        for (int p = 0; p < 8; ++p) if (((b ^ bus_last) >> p) & 1) rec.push_back({p, (i64)(now_ps - t0), (b >> p) & 1});
      bus_last = b;
    }
    int m = (b >> MISO) & 1;
    if (m != miso_last) { medges.push_back({now_ps, m}); miso_last = m; }
    if (!(tgt.on && tgt_step())) return;
  }
}

// second host on the host port, stepped just after rising edges: transfers at fixed times from the run command
struct Op { int wait; int kind; int v; };             // wait rising edges first; kind 0 set ui to v, 1 sample uo_out[0], 2 end
struct TapeX { u64 at; std::vector<int> bytes; int id; };
static std::deque<TapeX> tape; static std::vector<Op> ops; static size_t op_i = 0; static int op_wait = 0, cur_id = -1;
static std::vector<int> samp; static std::map<int, std::vector<int>> tape_rx; static bool tape_busy = false;
static void set_pins();
static void tape_build(const std::vector<int>& d) {   // the steps of Bench.xfer / hx
  ops.clear(); int u = ui;
  u &= ~2; ops.push_back({0, 0, u});
  for (int b : d) for (int k = 7; k >= 0; --k) {
    u = (u & ~4) | (((b >> k) & 1) << 2); ops.push_back({5, 0, u});
    ops.push_back({5, 1, 0});
    u |= 1; ops.push_back({0, 0, u});
    u &= ~1; ops.push_back({5, 0, u}); }
  u |= 2; ops.push_back({5, 0, u}); ops.push_back({5, 2, 0});
  op_i = 0; op_wait = 0; samp.clear();
}
static void tape_rise() {
  if (!recording) return;                             // the table runs inside the window only
  if (!tape_busy) {
    if (tape.empty() || now_ps < t0 + tape.front().at) return;
    tape_build(tape.front().bytes); cur_id = tape.front().id; tape.pop_front(); tape_busy = true;
  } else if (op_wait > 0 && --op_wait > 0) return;
  while (op_i < ops.size()) {
    Op& o = ops[op_i];
    if (o.wait > 0) { op_wait = o.wait; o.wait = 0; return; }
    if (o.kind == 0) { ui = o.v; set_pins(); }
    else if (o.kind == 1) samp.push_back(top->uo_out & 1);
    else { std::vector<int> r; for (size_t j = 0; j + 8 <= samp.size(); j += 8) { int v = 0; for (int k = 0; k < 8; ++k) v = v << 1 | samp[j + k]; r.push_back(v); }
           tape_rx[cur_id] = r; tape_busy = false; }
    ++op_i;
  }
}

static void clock_edge() {
  now_ps = next_edge; clk ^= 1;
  top->clk = clk; top->eval(); after_eval(); next_edge += HALF;
  if (clk) tape_rise();
}
static void run_to(u64 t, bool incl) { while (incl ? next_edge <= t : next_edge < t) clock_edge(); now_ps = t; }
static void rises(int n) { while (n) { clock_edge(); if (clk) --n; } }
static void set_pins() { top->ext_oe = oe; top->ext_out = out; top->ui_in = ui; top->eval(); after_eval(); }
static void drive(int p, int v) { oe |= 1 << p; out = (out & ~(1 << p)) | (v << p); set_pins(); }

static std::vector<int> hx(const std::vector<int>& d) {                     // Bench.xfer
  ui &= ~2; set_pins(); rises(5); std::vector<int> rx;
  for (int b : d) { int v = 0;
    for (int k = 7; k >= 0; --k) { ui = (ui & ~4) | (((b >> k) & 1) << 2); set_pins(); rises(5); v = v << 1 | (top->uo_out & 1);
      ui |= 1; set_pins(); rises(5); ui &= ~1; set_pins(); rises(5); }
    rx.push_back(v); }
  ui |= 2; set_pins(); rises(5); return rx;
}
struct Host { double T, S, scale; };
static u64 t_first;
static std::vector<int> xfer(const std::vector<int>& data, const Host& h) {   // nl_main.cpp, unchanged
  int n = data.size() * 8; std::vector<int> bits(n), got(n);
  for (int i = 0; i < n; ++i) bits[i] = (data[i / 8] >> (7 - i % 8)) & 1;
  struct E { i64 t; int pr, i; }; std::vector<E> ev; double k = TICK_PS * h.scale;
  double R = (h.T == std::floor(h.T)) ? std::floor(h.T / 2) : h.T / 2;
  for (int i = 0; i < n; ++i) {
    ev.push_back({(i64)llrint((i * h.T + R) * k), 1, i}); ev.push_back({(i64)llrint((i * h.T + h.S) * k), 0, i});
    ev.push_back({(i64)llrint((i + 1) * h.T * k), 2, i}); if (i) ev.push_back({(i64)llrint(i * h.T * k) + (i64)MOSI_PS, 3, i}); }
  std::sort(ev.begin(), ev.end(), [](const E& a, const E& b) { return a.t != b.t ? a.t < b.t : a.pr != b.pr ? a.pr < b.pr : a.i < b.i; });
  drive(MOSI, bits[0]); drive(CS, 0);
  u64 base = now_ps + LEAD_PS; t_first = base; medges.clear();
  for (auto& e : ev) { u64 t = base + e.t;
    if (e.pr == 0) { run_to(t, false); got[e.i] = (top->bus >> MISO) & 1; }
    else { run_to(t, true); drive(e.pr == 3 ? MOSI : SCK, e.pr == 3 ? bits[e.i] : e.pr == 1); } }
  run_to(now_ps + TRAIL_PS, true); drive(CS, 1);
  std::vector<int> r; for (int j = 0; j < n / 8; ++j) { int v = 0; for (int b = 0; b < 8; ++b) v = v << 1 | got[8 * j + b]; r.push_back(v); }
  return r;
}
static int s8(int v) { return v > 127 ? v - 256 : v; }
static void gap(double us, bool jit) { run_to(now_ps + (u64)llrint(us * 1e6) + (jit ? (u64)(rnd() * 40000) : 0), true); }

static std::vector<int> words_of(const std::string& f) {
  std::vector<int> w; std::ifstream s(f); std::string x; while (s >> x) w.push_back(strtol(x.c_str(), nullptr, 16)); return w; }
static std::vector<PinEv> pins_of(std::initializer_list<int> ps) {
  std::vector<PinEv> r; for (auto& e : rec) for (int p : ps) if (e.pin == p) r.push_back(e); return r; }
static u64 fnv(const std::vector<PinEv>& v) {
  u64 h = 1469598103934665603ull; auto add = [&](u64 x) { for (int i = 0; i < 8; ++i) { h ^= (x >> (8 * i)) & 255; h *= 1099511628211ull; } };
  for (auto& e : v) { add(e.pin); add((u64)e.t); add(e.lvl); } return h; }
static int level_at(const std::vector<PinEv>& v, i64 t, int init) {
  int l = init; for (auto& e : v) { if (e.t > t) break; l = e.lvl; } return l; }

int main(int argc, char** argv) {
  std::map<std::string, std::string> a{{"h1", "0"}, {"h3", "0"}, {"run0", "1"}, {"run1", "0"}, {"search", "1"}, {"tape", "0"}, {"i2ctgt", "1"}, {"T", "192"}, {"S", "96"},
    {"jit", "1"}, {"win", "13000"}, {"edges", ""}, {"tag", "-"}, {"gap", "40"}, {"pause", "200"}, {"restart", "600"}};
  for (int i = 1; i < argc; ++i) { std::string s = argv[i]; size_t e = s.find('='); if (e == std::string::npos) { fprintf(stderr, "bad arg %s\n", argv[i]); return 2; } a[s.substr(0, e)] = s.substr(e + 1); }
  auto D = [&](const char* k) { return atof(a[k].c_str()); }; auto I = [&](const char* k) { return atoi(a[k].c_str()); };
  std::vector<int> w0 = words_of(a["fw0"]), w1 = words_of(a["fw1"]);
  if (w0.empty() || w1.empty()) { fprintf(stderr, "no program\n"); return 2; }
  ctx = new VerilatedContext; ctx->randReset(0); top = new Vnl_top(ctx);
  double GAP = D("gap"), PAUSE = D("pause"), RESTART = D("restart"); bool jit = I("jit") != 0;
  rng = 0x9E3779B97F4A7C15ull ^ (u64)I("jit") * 0x1234567ull; for (int i = 0; i < 9; ++i) rnd();
  top->rst_n = 0; top->clk = 0; set_pins(); rises(5); top->rst_n = 1; top->eval(); rises(5);
  drive(CS, 1); drive(SCK, 0); drive(MOSI, 0);
  // setup: the same commands in every run (both cores loaded; core 1 data as test_four_protocols.py)
  hx({1, 0}); hx({1, 0});
  { std::vector<int> d{0x10, 0}; for (int w : w0) { d.push_back(w >> 8); d.push_back(w & 255); } hx(d); }
  int h1 = I("h1"), h3 = I("h3");
  hx(h1 > 255 ? std::vector<int>{2, h1 >> 8, h1 & 255} : std::vector<int>{2, h1});
  { std::vector<int> d{0x14, 0}; for (int w : w1) { d.push_back(w >> 8); d.push_back(w & 255); } hx(d); }
  hx(h3 > 255 ? std::vector<int>{4, h3 >> 8, h3 & 255} : std::vector<int>{4, h3});
  const int DSHOT_V = (1046 << 1) | 0; hx({0x16, 0x10, DSHOT_V >> 8, DSHOT_V & 255});
  tgt.on = I("i2ctgt") != 0; tgt.prev_scl = lvl(SCL); tgt.prev_sda = lvl(SDA);
  // time table of the second host, from the run command
  u64 W = (u64)llrint(D("win") * 1e6); std::vector<int> sent_uart; std::vector<std::vector<int>> sent_i2c; int n_reads = 0;
  if (I("tape")) for (int n = 0; 50e6 + n * 100e6 + 100e6 <= (double)W - 200e6; ++n) {
    u64 b = (u64)(50e6 + n * 100e6); int d0 = n & 255, d1 = (0x5A ^ n) & 255;
    tape.push_back({b, {0x22, I2C_ADDR << 1, 2, d0, d1}, 4 * n}); sent_i2c.push_back({I2C_ADDR << 1, d0, d1});
    // one burst of four UART bytes: a byte is 10 bits of 100 clocks (50 ticks of 2 clocks), 80 us of the 100 us period
    std::vector<int> u1{0x20}; for (int i = 0; i < 4; ++i) u1.push_back((4 * n + i) & 255);
    tape.push_back({b + (u64)15e6, u1, 4 * n + 1});
    for (int i = 1; i < 5; ++i) sent_uart.push_back(u1[i]);
    tape.push_back({b + (u64)85e6, {0x23, 0}, 4 * n + 3}); ++n_reads; }
  size_t tape_total = tape.size();
  hx({1, 4});
  { // the run command; t0 = right after its last host bit, the start of the window
    ui &= ~2; set_pins(); rises(5);
    int b = I("run0") | (I("run1") << 3); std::vector<int> d{1, b};
    for (int x : d) for (int k = 7; k >= 0; --k) { ui = (ui & ~4) | (((x >> k) & 1) << 2); set_pins(); rises(5); ui |= 1; set_pins(); rises(5); ui &= ~1; set_pins(); rises(5); }
    ui |= 2; set_pins(); t0 = now_ps; t_end = t0 + W; recording = true; bus_last = top->bus; rises(5);
  }
  const std::vector<int> READ{0x80, 0, 0, 0, 0}, RES{0x80, 0, 0, 0, 0, 0, 0, 0, 0, 0}, REGS{0xA5, 0x5A, 0xC3, 0x3C};
  double T = D("T"), S = D("S"); Host h{T, S, 1.0};
  u64 chip = 0, host = 0; std::vector<int> res(10, 0); u64 search_end = 0;
  if (I("search")) {
    rises(100); gap(RESTART, jit); xfer(READ, h); gap(PAUSE, jit);
    for (int k = 0; k < 48; ++k) {
      auto got = xfer(READ, h);
      bool ok = std::equal(REGS.begin(), REGS.end(), got.begin() + 1); host |= (u64)ok << k;
      gap(GAP, jit); std::vector<int> wr{0}; wr.insert(wr.end(), got.begin() + 1, got.end()); xfer(wr, h); gap(GAP, jit);
    }
    res = xfer(RES, h); for (int i = 0; i < 6; ++i) chip |= (u64)res[1 + i] << (8 * i);
    search_end = now_ps - t0;
  }
  if (now_ps < t_end) run_to(t_end, true);
  bool in_win = search_end < W, tape_done = tape.empty() && !tape_busy;
  recording = false;
  auto st0 = hx({3, 0, 0, 0, 0, 0, 0, 0, 0}), st1 = hx({5, 0, 0, 0, 0, 0, 0, 0, 0});
  int late0 = st0[4] & 0x88, late1 = st1[4] & 0x88;
  // UART decoder (uart_recv of test.py) on the record of P4
  auto pu = pins_of({UTX}); std::vector<int> uart_got; bool uart_stop_ok = true;
  { const i64 BITPS = 100 * CLK;            // uart_recv(b, UTX, 100 * CLK_PS) of test_four_protocols.py
    size_t i = 0; int prev = 1;
    while (i < pu.size()) {
      if (!(pu[i].lvl == 0 && prev == 1)) { prev = pu[i].lvl; ++i; continue; }
      i64 tf = pu[i].t; int v = 0;
      for (int b = 0; b < 8; ++b) v |= level_at(pu, tf + BITPS * 3 / 2 + b * BITPS, 1) << b;
      i64 tn = tf + BITPS * 3 / 2 + 8 * BITPS;
      if (level_at(pu, tn, 1) != 1) uart_stop_ok = false;
      uart_got.push_back(v);
      while (i < pu.size() && pu[i].t <= tn) { prev = pu[i].lvl; ++i; } } }
  // DShot decoder (DshotRx of test_four_protocols.py) on the record of P7
  auto pd = pins_of({DP}); int dsh_frames = 0, dsh_bad = 0;
  { std::vector<std::pair<i64, i64>> pulses; i64 r = -1;
    for (auto& e : pd) { if (e.lvl) r = e.t; else if (r >= 0) { pulses.push_back({r, e.t}); r = -1; } }
    int want = (DSHOT_V << 4) | ((DSHOT_V ^ (DSHOT_V >> 4) ^ (DSHOT_V >> 8)) & 0xF);
    for (size_t f = 0; f + 16 <= pulses.size(); f += 16) { int v = 0; bool okw = true, okg = true;
      for (int b = 0; b < 16; ++b) {
        i64 wd = llround((double)(pulses[f + b].second - pulses[f + b].first) / CLK); v = v << 1 | (wd > 47); if (wd != 32 && wd != 62) okw = false;
        if (b) { i64 g = llround((double)(pulses[f + b].first - pulses[f + b - 1].first) / CLK); if (g != 84) okg = false; } }
      ++dsh_frames; if (v != want || !okw || !okg) ++dsh_bad; } }
  std::vector<int> i2c_want; for (auto& x : sent_i2c) i2c_want.insert(i2c_want.end(), x.begin(), x.end());
  int replies_a0 = 0, replies_ee = 0, replies = 0;
  for (auto& kv : tape_rx) if (kv.first % 4 == 3) { ++replies; if (kv.second.size() == 2 && kv.second[1] == 0xA0) ++replies_a0; if (kv.second.size() == 2 && kv.second[1] == 0xEE) ++replies_ee; }
  bool uart_ok = uart_got == sent_uart && uart_stop_ok, i2c_ok = tgt.bytes == i2c_want && replies == n_reads && replies_a0 == replies, dsh_ok = dsh_frames >= 2 && dsh_bad == 0;
  auto p1 = pins_of({MISO}), p47 = pins_of({UTX, SCL, SDA, DP});
  printf("SB %s T %g S %g jit %d run %d/%d search %d tape %d i2ctgt %d | chip %012llx host %012llx lo %d hi %d off %d n_diff %d | p1 n %zu h %016llx | p4_7 n %zu h %016llx | p4 %zu p5 %zu p6 %zu p7 %zu |"
         " uart %s %zu/%zu i2c %s %zu/%zu replies a0 %d ee %d of %d dshot %s %d frames %d bad | late0 %02x late1 %02x | search_end_us %.1f in_win %d tape %zu/%zu done %d\n",
    a["tag"].c_str(), T, S, I("jit"), I("run0"), I("run1"), I("search"), I("tape"), I("i2ctgt"), (unsigned long long)chip, (unsigned long long)host, s8(res[7]), s8(res[8]), s8(res[9]), __builtin_popcountll(chip ^ host),
    p1.size(), (unsigned long long)fnv(p1), p47.size(), (unsigned long long)fnv(p47), pins_of({UTX}).size(), pins_of({SCL}).size(), pins_of({SDA}).size(), pd.size(),
    uart_ok ? "ok" : "BAD", uart_got.size(), sent_uart.size(), i2c_ok ? "ok" : "BAD", tgt.bytes.size(), i2c_want.size(), replies_a0, replies_ee, n_reads, dsh_ok ? "ok" : "BAD", dsh_frames, dsh_bad,
    late0, late1, search_end / 1e6, (int)in_win, tape_total - tape.size(), tape_total, (int)tape_done);
  if (!a["edges"].empty()) { FILE* f = fopen(a["edges"].c_str(), "w"); for (auto& e : rec) fprintf(f, "%d %lld %d\n", e.pin, (long long)e.t, e.lvl); fclose(f); }
  top->final(); return 0;
}
