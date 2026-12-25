// 짧은 비트 보드 시험의 호스트(비트 길이 T, 읽는 순간 S)를 옮긴 빠른 시험대: 칩 RTL(Verilator)에서 자기 탐색을 돌리고 KA SIM 줄을 찍음. 배선 지연, 고르지 않은 클록, 탐색 도중에 바뀌는 비트 길이를 넣을 수 있음
// usage: nl_sim key=value ...
//   fw=<hex words> h1=<hart 1 start> harts=<1|3>   program (one word per line)
//   sets="T,S;T,S;..."     ticks of 1/144 MHz, as KA_SETS
//   rep=<n>                searches per setting        jit=<seed> (0: none) adds 0..40 ns to every gap, so the edges meet the harts at every phase
//   told=<ticks|same|0>    writes the bit length into data bytes 0x10 (fraction/256) and 0x11 (clocks) before the searches of a setting; off by toldadd=<clocks>
//   mf=<ns> mr=<ns>        delay of a falling and of a rising MISO edge on its way to the host (0: as the bench of board_nolauncher_20261225)
//   mosi=<ticks>           MOSI changes this long after the SCK fall
//   pj= fj= pz= pq=        uneven host clock, as in uneven_clock.patch of evidence/sim_without_launcher_20261225 (0: even)
//   t2=<ticks> s2=<ticks> at=<round>   from this round of the search on the host uses the bit length t2 and the reading moment s2, without a restart
//   use=<n>                n more reads of the result after the search, with t2 and s2 (at=48: the search itself is made with T and S); prints a USE line
//   gap=<us> pause=<us> restart=<us> ppm=<host clock error> v=1 (one line per round) trace=<round> (hart 0 step by step)
#include "Vnl_top.h"
#include "verilated.h"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <string>
#include <vector>
typedef uint64_t u64; typedef int64_t i64;
static const double TICK_PS = 1e12 / 144e6;
static const u64 HALF = 10000;                       // 50 MHz
enum { MOSI = 0, MISO = 1, SCK = 2, CS = 3 };
static u64 MOSI_PS = 45000, MF_PS = 0, MR_PS = 0; static const u64 LEAD_PS = 3000000, TRAIL_PS = 1500000;
static VerilatedContext* ctx; static Vnl_top* top;
static u64 now_ps = 0, next_edge = 0; static int clk = 0;
static uint8_t ui = 2, oe = 0, out = 0;
static int miso_last = 1; struct Ev { u64 t; int lvl; }; static std::vector<Ev> medges;
static bool tracing = false; static u64 trace0 = 0;
static u64 rng = 1;
static double rnd() { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; return (rng >> 11) * (1.0 / 9007199254740992.0); }

static void after_eval() {
  int m = (top->bus >> MISO) & 1;
  if (m != miso_last) { medges.push_back({now_ps, m}); miso_last = m; }
}
static void clock_edge() {                            // the edge at next_edge
  now_ps = next_edge; clk ^= 1;
  if (clk && tracing) printf("TR %8.2f slot%d pc0 %4d pc1 %4d pins %02x miso %d\n", (now_ps - trace0) / 20000.0, top->slot, top->pc0, top->pc1, top->bus, (top->bus >> MISO) & 1);
  top->clk = clk; top->eval(); after_eval(); next_edge += HALF;
}
static void run_to(u64 t, bool incl) { while (incl ? next_edge <= t : next_edge < t) clock_edge(); now_ps = t; }
static void rises(int n) { while (n) { clock_edge(); if (clk) --n; } }     // returns just after a rising edge, as ClockCycles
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
// the MISO level the host sees at time t: every edge of medges arrives MF_PS or MR_PS later; a fall overtakes a rise that has not arrived yet
static int lvl0 = 1;
static int seen_miso(u64 t) {
  if (!MF_PS && !MR_PS) return (top->bus >> MISO) & 1;
  int v = lvl0; u64 rise = 0; bool pend = false;
  for (auto& e : medges) {
    if (e.t > t) break;
    if (pend && rise <= e.t + (e.lvl ? 0 : MF_PS) && rise <= t) { v = 1; pend = false; }
    if (e.lvl) { rise = e.t + MR_PS; pend = true; } else { if (e.t + MF_PS <= t) { v = 0; pend = false; } }
  }
  if (pend && rise <= t) v = 1;
  return v;
}
struct Host { double T, S, scale, pj, fj, pz, pq; };  // pj, fj: random part of every bit length (adds up) and of every bit start (does not), +- ticks; pz, pq: the clock stays high pz ticks longer after a bit, with probability pq
static u64 t_first;                                   // start of the first bit of the last transfer
static std::vector<int> xfer(const std::vector<int>& data, const Host& h) {
  int n = data.size() * 8; std::vector<int> bits(n), got(n);
  for (int i = 0; i < n; ++i) bits[i] = (data[i / 8] >> (7 - i % 8)) & 1;
  struct E { i64 t; int pr, i; }; std::vector<E> ev; double k = TICK_PS * h.scale;
  std::vector<double> b(n + 1, 0); { double at = 0; for (int i = 0; i <= n; ++i) { b[i] = at + (h.fj && i ? h.fj * (2 * rnd() - 1) : 0); at += h.T + (h.pj ? h.pj * (2 * rnd() - 1) : 0) + (h.pz && rnd() < h.pq ? h.pz : 0); } }
  double R = (h.T == std::floor(h.T)) ? std::floor(h.T / 2) : h.T / 2;
  for (int i = 0; i < n; ++i) {
    ev.push_back({(i64)llrint((b[i] + R) * k), 1, i}); ev.push_back({(i64)llrint((b[i] + h.S) * k), 0, i});
    ev.push_back({(i64)llrint(b[i + 1] * k), 2, i}); if (i) ev.push_back({(i64)llrint(b[i] * k) + (i64)MOSI_PS, 3, i}); }
  std::sort(ev.begin(), ev.end(), [](const E& a, const E& b) { return a.t != b.t ? a.t < b.t : a.pr != b.pr ? a.pr < b.pr : a.i < b.i; });
  drive(MOSI, bits[0]); drive(CS, 0);
  u64 base = now_ps + LEAD_PS; t_first = base; lvl0 = (top->bus >> MISO) & 1; medges.clear();
  for (auto& e : ev) { u64 t = base + e.t;
    if (e.pr == 0) { run_to(t, false); got[e.i] = seen_miso(t); }
    else { run_to(t, true); drive(e.pr == 3 ? MOSI : SCK, e.pr == 3 ? bits[e.i] : e.pr == 1); } }
  run_to(now_ps + TRAIL_PS, true); drive(CS, 1);
  std::vector<int> r; for (int j = 0; j < n / 8; ++j) { int v = 0; for (int b = 0; b < 8; ++b) v = v << 1 | got[8 * j + b]; r.push_back(v); }
  return r;
}
static int s8(int v) { return v > 127 ? v - 256 : v; }
static void gap(double us, bool jit) { run_to(now_ps + (u64)llrint(us * 1e6) + (jit ? (u64)(rnd() * 40000) : 0), true); }

int main(int argc, char** argv) {
  std::map<std::string, std::string> a{{"h1", "0"}, {"harts", "1"}, {"rep", "1"}, {"jit", "0"}, {"told", "0"}, {"toldadd", "0"}, {"gap", "40"}, {"pause", "200"}, {"restart", "600"}, {"ppm", "0"}, {"v", "0"}, {"trace", "-1"}, {"tag", ""}, {"mf", "0"}, {"mr", "0"}, {"mosi", "0"}, {"pj", "0"}, {"fj", "0"}, {"pz", "0"}, {"pq", "0.125"}, {"t2", "0"}, {"s2", "0"}, {"at", "48"}, {"use", "0"}};
  for (int i = 1; i < argc; ++i) { std::string s = argv[i]; size_t e = s.find('='); if (e == std::string::npos) { fprintf(stderr, "bad arg %s\n", argv[i]); return 2; } a[s.substr(0, e)] = s.substr(e + 1); }
  auto D = [&](const char* k) { return atof(a[k].c_str()); }; auto I = [&](const char* k) { return atoi(a[k].c_str()); };
  std::vector<int> words; { std::ifstream f(a["fw"]); std::string w; while (f >> w) words.push_back(strtol(w.c_str(), nullptr, 16)); }
  if (words.empty()) { fprintf(stderr, "no program %s\n", a["fw"].c_str()); return 2; }
  MF_PS = (u64)llrint(D("mf") * 1000); MR_PS = (u64)llrint(D("mr") * 1000); if (D("mosi") > 0) MOSI_PS = (u64)llrint(D("mosi") * TICK_PS);
  ctx = new VerilatedContext; ctx->randReset(0); top = new Vnl_top(ctx);
  int harts = I("harts"), h1 = I("h1"); double GAP = D("gap"), PAUSE = D("pause"), RESTART = D("restart"); bool jit = I("jit") != 0; rng = 0x9E3779B97F4A7C15ull ^ (u64)I("jit") * 0x1234567ull; for (int i = 0; i < 9; ++i) rnd();
  top->rst_n = 0; top->clk = 0; set_pins(); rises(5); top->rst_n = 1; top->eval(); rises(5);
  drive(CS, 1); drive(SCK, 0); drive(MOSI, 0);
  hx({1, 0}); hx({1, 0});
  { std::vector<int> d{0x10, 0}; for (int w : words) { d.push_back(w >> 8); d.push_back(w & 255); } hx(d); }
  hx({3, 0, 0, 0, 0, 0, 0}); hx({5, 0, 0, 0, 0});
  hx(h1 > 255 ? std::vector<int>{2, h1 >> 8, h1 & 255} : std::vector<int>{2, h1}); hx({1, 4}); hx({1, harts}); rises(100);
  const std::vector<int> READ{0x80, 0, 0, 0, 0}, RES{0x80, 0, 0, 0, 0, 0, 0, 0, 0, 0}, REGS{0xA5, 0x5A, 0xC3, 0x3C};
  std::vector<int> dbits{0}; for (int b : REGS) for (int k = 7; k >= 0; --k) dbits.push_back((b >> k) & 1);     // dbits[0] = command byte level, dbits[i - 7] = bit i
  const char* p = a["sets"].c_str(); double told_now = -1; int trace_round = I("trace");
  while (*p) {
    double T = strtod(p, (char**)&p); ++p; double S = strtod(p, (char**)&p); if (*p == ';') ++p;
    Host ha{T, S, 1.0 + D("ppm") * 1e-6, D("pj"), D("fj"), D("pz"), D("pq")}, hb = ha; int at = 99;
    if (D("t2") > 0) { hb.T = D("t2"); hb.S = D("s2"); at = I("at"); }
    double told = a["told"] == "same" ? T : D("told");
    if (told > 0 && told != told_now) {
      int v = (int)llrint((told * 50.0 / 144.0 + D("toldadd")) * 256); hx({1, 0}); hx({0x12, 0x10, v & 255, v >> 8}); hx({1, 4}); hx({1, harts}); told_now = told; }
    for (int r = 0; r < I("rep"); ++r) {
      gap(RESTART, jit); xfer(READ, ha); gap(PAUSE, jit);
      u64 host = 0; double dmin = 1e9, dmax = -1e9, dsum = 0, mmin = 1e9, mmax = -1e9; int dn = 0, unm = 0; std::vector<std::vector<int>> gots;
      std::vector<std::vector<Ev>> eds; std::vector<u64> bases;
      for (int k = 0; k < 48; ++k) {
        if (k == trace_round && r == 0) { tracing = true; trace0 = now_ps + LEAD_PS; }
        const Host& h = k < at ? ha : hb; auto got = xfer(READ, h); tracing = false;
        eds.push_back(medges); bases.push_back(t_first); gots.push_back(got);
        bool ok = std::equal(REGS.begin(), REGS.end(), got.begin() + 1); host |= (u64)ok << k;
        gap(GAP, jit); std::vector<int> wr{0}; wr.insert(wr.end(), got.begin() + 1, got.end()); xfer(wr, h); gap(GAP, jit);
      }
      auto res = xfer(RES, at < 48 ? hb : ha); u64 chip = 0; for (int i = 0; i < 6; ++i) chip |= (u64)res[1 + i] << (8 * i);
      // where the change of each launched bit really was: time after the fall it belongs to, minus the offset of the round (from the coarse map, as the firmware derives it)
      int best = 0, cur = 0, bs = 0, cst = 0; for (int k = 0; k < 32; ++k) if (chip >> k & 1) { if (!cur) cst = k; if (++cur > best) best = cur, bs = cst; } else cur = 0;
      int lk = best ? bs : 16, hk = best ? bs + best - 1 : 16;
      double f0[2] = {1e9, 1e9}, f1[2] = {-1e9, -1e9};            // the same error in the fine rounds only: lower end, upper end
      for (int k = 0; k < 48; ++k) {
        int off = k < 32 ? (k - 16) * 4 : k < 40 ? (lk - 16) * 4 - 4 + k - 32 : (hk - 16) * 4 - 3 + k - 40;
        std::vector<double> want; std::vector<int> pos;
        for (int i = 8; i < 40; ++i) if (dbits[i - 7] != dbits[i - 8]) { pos.push_back(i); want.push_back(i * (k < at ? ha : hb).T * TICK_PS * ha.scale + (i % 8 ? off * 20000.0 : 0)); }
        std::vector<Ev> e = eds[k]; while (!e.empty() && e[0].t < bases[k]) e.erase(e.begin());
        bool fit = e.size() >= pos.size(); double a0 = 1e9, a1 = -1e9, as = 0, b0 = 1e9, b1 = -1e9; int an = 0;
        for (size_t q = 0; fit && q < pos.size(); ++q) { double d = ((double)(e[q].t - bases[k]) - want[q]) / 20000.0; if (std::fabs(d) > 12) fit = false;
          if (pos[q] % 8) { a0 = std::min(a0, d); a1 = std::max(a1, d); as += d; ++an; } else { b0 = std::min(b0, d); b1 = std::max(b1, d); } }
        if (fit) { dmin = std::min(dmin, a0); dmax = std::max(dmax, a1); dsum += as; dn += an; mmin = std::min(mmin, b0); mmax = std::max(mmax, b1); } else ++unm;
        if (fit && k >= 32) { int u = k >= 40; f0[u] = std::min(f0[u], a0); f1[u] = std::max(f1[u], a1); }
        if (I("v")) { printf("RND %2d off %+3d got %02x %02x %02x %02x %02x %s place %s", k, off, gots[k][0], gots[k][1], gots[k][2], gots[k][3], gots[k][4], host >> k & 1 ? "ok " : "BAD", fit ? "" : "-\n"); if (fit) printf("%+.2f..%+.2f msb %+.2f..%+.2f\n", a0, a1, b0, b1); }
      }
      printf("KA SIM T %g S %g lo %d hi %d off %d chip %012llx host %012llx n_diff %d rx0 %02x", T, S, s8(res[7]), s8(res[8]), s8(res[9]), (unsigned long long)chip, (unsigned long long)host, __builtin_popcountll(chip ^ host), res[0]);
      printf(" | place min %+.2f max %+.2f mean %+.2f n %d unmatched %d msb %+.2f..%+.2f late %d err %d %s low %+.2f..%+.2f up %+.2f..%+.2f\n", dmin, dmax, dn ? dsum / dn : 0.0, dn, unm, mmin, mmax, top->tg_late0, top->pel_err, a["tag"].c_str(), f0[0], f1[0], f0[1], f1[1]);
      if (I("use")) {                                              // the device in use at the offset it has found, after the host changed its clock
        std::string w; int good = 0; for (int q = 0; q < I("use"); ++q) { gap(GAP, jit); bool ok = xfer(RES, hb) == res; good += ok; w += ok ? '1' : '0'; }
        printf("USE T %g S %g off %d t2 %g s2 %g reads %d right %d %s\n", T, S, s8(res[9]), hb.T, hb.S, I("use"), good, w.c_str()); }
      fflush(stdout);
    }
  }
  printf("CLOCKS %.0f\n", now_ps / 20000.0);
  top->final(); return 0;
}
