// 자기 조정 SPI device 의 빠른 시험대: 제출 RTL(Verilator)에 SPI 호스트(clock phase 0 또는 1)와 배선 지연을 붙여, 탐색 뒤 무작위 쓰기와 읽기를 하고 틀린 읽기와 비트를 셈
// Copy of selftune_director_20261226/sim/st_main.cpp. New: the host's clock phase (RM0440 Rev 9, 42.5.6 and Figure 612, clock idle low):
//   phase 0 (CPHA = 0): the first bit is on MOSI before the clock starts, each rise reads a bit, MOSI changes at the fall
//   phase 1 (CPHA = 1): MOSI changes at the rise, each fall reads a bit. The clock itself looks the same in both phases: 40 rises and 40 falls
// Taken from nl_main.cpp (evidence/sim_without_launcher_20261225/bench). Changed: the host reads EARLY ns before its own rising edge, a falling and a
// rising reply edge have a delay of their own, any clock, the command set of fw/spi_device_selftune.pe, pairs of random writes and reads, the release of MISO.
// usage: st_sim key=value ...
//   fw=<hex words>          the program (hart 0), one word per line
//   mhz="a,b,c"             clocks to run, one after the other (each from a reset of the chip)
//   mf= mr=                 a fall, a rise of the reply reaches the host this many ns after the chip's pin (32, 103)
//   early=                  the host reads this many ns before its own reading edge: the rise in phase 0, the fall in phase 1 (24)
//   phase=                  0 or 1 (0); in cmds= the third number of "speed"
//   mosi=                   MOSI changes this many ns after the clock edge at which the host changes it (5)
//   mode=tune|plain|old     tune: search, record, pairs; plain: pairs only; old: the search of spi_device_pel_auto2.pe / spi_device_pel_fast.pe (no pairs)
//   pairs=                  pairs of a write of four random bytes and a read (2000)
//   seed=                   of the data and of the gaps
//   gap= sgap=              CS high between transfers, us: in the pairs, in the search. 0 to 40 ns at random are added to every gap
//   lead= trail=            CS low before the first and after the last clock edge, us
//   flip=<round>            the host sends one wrong bit back in this round of the search (-1: never)
//   pause=<ms>              one long pause with CS high in the middle of the pairs (0: none)
//   duty=                   high part of the host's clock (0.5)
//   ppm=                    error of the chip's clock against the host's
//   cmds="speed 72 5 1;search;pairs 2000 7;record" log=<file>  play the program of the G474 (g474/main_phase.c) with these commands on one chip and write the
//                           lines that it prints (the durations len1 and len5 in them are made up; everything else is what the simulated chip did)
//   v=1                     one line per round of the search      trace=<n>: print the pins of the n-th transfer, clock by clock
#include "Vst_top.h"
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
enum { MOSI = 0, MISO = 1, SCK = 2, CS = 3 };
static VerilatedContext* ctx; static Vst_top* top;
static double half_ps = 10000, edge_f = 0;           // 50 MHz
static i64 now_ps = 0, next_edge = 0; static int clk = 0;
static uint8_t ui = 2, oe = 0, out = 0;
static i64 MF = 32000, MR = 103000, EARLY = 24000, LEAD = 1000000, TRAIL = 500000, MOSID = 5000; static int PHASE = 0;
static double DUTY = 0.5;
static bool tracing = false; static i64 trace0 = 0;
static u64 rng = 1;
static u64 rnd64() { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; return rng; }
static double rnd() { return (rnd64() >> 11) * (1.0 / 9007199254740992.0); }

struct Ev { i64 t; int lvl; };
static std::deque<Ev> arrive;                         // reply edges on their way to the host, by arrival
static int host_lvl = 1; static i64 host_last = -1;   // level at the host and the time of its last change
static int miso_last = 1; static std::vector<Ev> medges;       // reply edges at the chip's pin in this transfer
static i64 cs_rise = 0; static bool cs_high = true; static double rel_max = 0;

static void after_eval() {
  int m = (top->bus >> MISO) & 1;
  if (m != miso_last) {
    miso_last = m; medges.push_back({now_ps, m});
    i64 ta = now_ps + (m ? MR : MF);
    while (!arrive.empty() && arrive.back().t >= ta) arrive.pop_back();      // a fast edge overtakes a slow one: the pulse is gone
    arrive.push_back({ta, m});
  }
  if (cs_high && ((top->oe >> MISO) & 1)) rel_max = std::max(rel_max, (now_ps - cs_rise) / 1000.0);
}
static void clock_edge() {
  now_ps = next_edge; clk ^= 1;
  if (clk && tracing) printf("TR %8.2f slot%d pc0 %4d sck %d cs %d mosi %d miso %d oe %d lock %d per %.2f\n", (now_ps - trace0) / 20000.0, top->slot, top->pc0,
                             (top->bus >> SCK) & 1, (top->bus >> CS) & 1, (top->bus >> MOSI) & 1, (top->bus >> MISO) & 1, (top->oe >> MISO) & 1, top->locked, top->per / 256.0);
  top->clk = clk; top->eval(); after_eval(); edge_f += half_ps; next_edge = llrint(edge_f);
}
static void run_to(i64 t) { while (next_edge <= t) clock_edge(); now_ps = std::max(now_ps, t); }
static void rises(int n) { while (n) { clock_edge(); if (clk) --n; } }
static void set_pins() { top->ext_oe = oe; top->ext_out = out; top->ui_in = ui; top->eval(); after_eval(); }
static void drive(int p, int v) {
  if (p == CS) { if (v && !cs_high) cs_rise = now_ps; cs_high = v; }
  oe |= 1 << p; out = (out & ~(1 << p)) | (v << p); set_pins();
}
static std::vector<int> hx(const std::vector<int>& d) {                       // the chip's own host port: loads the program
  ui &= ~2; set_pins(); rises(5); std::vector<int> rx;
  for (int b : d) { int v = 0;
    for (int k = 7; k >= 0; --k) { ui = (ui & ~4) | (((b >> k) & 1) << 2); set_pins(); rises(5); v = v << 1 | (top->uo_out & 1);
      ui |= 1; set_pins(); rises(5); ui &= ~1; set_pins(); rises(5); }
    rx.push_back(v); }
  ui |= 2; set_pins(); rises(5); return rx;
}
static int host_level(i64 t, i64& last) { while (!arrive.empty() && arrive.front().t <= t) { host_lvl = arrive.front().lvl; host_last = arrive.front().t; arrive.pop_front(); } last = host_last; return host_lvl; }

static double Tps;                                    // bit length, ps
static i64 t_first; static double set_min = 1e9, hold_min = 1e9; static bool measure = false;
static std::vector<i64> smp;                          // reading moments of the transfer
static std::vector<int> xfer(const std::vector<int>& data, bool select = true) {
  int n = data.size() * 8; std::vector<int> got(n); medges.clear(); smp.clear();
  auto bit = [&](int i) { return (data[i / 8] >> (7 - i % 8)) & 1; };
  // Rise i is at base + (i + 1 - DUTY) T and fall i at base + (i + 1) T in both phases. In phase 1 the clock starts LEAD after CS too, so base lies earlier.
  if (!PHASE) drive(MOSI, bit(0)); if (select) drive(CS, 0); i64 base = now_ps + LEAD - (PHASE ? llrint((1 - DUTY) * Tps) : 0); t_first = base; i64 prev = 0; bool have = false;
  for (int i = 0; i < n; ++i) {
    i64 rise = base + llrint((i + 1 - DUTY) * Tps), fall = base + llrint((i + 1) * Tps), rd = (PHASE ? fall : rise) - EARLY, last;
    if (PHASE) { run_to(rise); drive(SCK, 1); if (rise + MOSID >= rd) { fprintf(stderr, "mosi= is too long for this clock\n"); exit(2); } run_to(rise + MOSID); drive(MOSI, bit(i)); }
    else if (i) { run_to(base + llrint(i * Tps) + MOSID); drive(MOSI, bit(i)); }
    run_to(rd); got[i] = host_level(rd, last); smp.push_back(rd);
    if (measure && i >= 8) { set_min = std::min(set_min, (rd - last) / 1000.0); if (have && last > prev) hold_min = std::min(hold_min, (last - prev) / 1000.0); }
    prev = rd; have = i >= 8;
    if (!PHASE) { run_to(rise); drive(SCK, 1); } run_to(fall); drive(SCK, 0);
  }
  run_to(now_ps + TRAIL); if (select) drive(CS, 1);
  std::vector<int> r; for (int j = 0; j < n / 8; ++j) { int v = 0; for (int b = 0; b < 8; ++b) v = v << 1 | got[8 * j + b]; r.push_back(v); }
  return r;
}
static int s8(int v) { return v > 127 ? v - 256 : v; }
static void gap(double us) { run_to(now_ps + llrint(us * 1e6) + (i64)(rnd() * 40000)); }

static uint32_t xs32(uint32_t& x) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; return x; }
static uint32_t crc32w(uint32_t c, uint32_t v) { for (int k = 24; k >= 0; k -= 8) { c ^= (v >> k) & 255; for (int i = 0; i < 8; ++i) c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1))); } return c; }
// The commands of g474/main_tune.c, played on the simulated chip; the same lines in the log
static void session(const std::string& cmds, FILE* f) {
  uint32_t bitc = 0, sys = 0; auto cmd5 = [&](int c, int q) { return xfer({c, q, 0, 0, 0}); };
  auto record = [&]() { std::vector<std::vector<int>> part; for (int q = 1; q <= 3; ++q) { cmd5(0x20, q); gap(100); part.push_back(cmd5(0x80, 0)); gap(100); }
    for (int q = 0; q < 3; ++q) fprintf(f, "TUNE RECORD %d %02x %02x %02x %02x\n", q + 1, part[q][1], part[q][2], part[q][3], part[q][4]); };
  size_t pos = 0; while (pos < cmds.size()) { size_t e = cmds.find(';', pos); if (e == std::string::npos) e = cmds.size(); std::string c = cmds.substr(pos, e - pos); pos = e + 1;
    uint32_t a = 0, b = 0; fprintf(f, "# send %s\n", c.c_str());
    uint32_t ph = 0; if (sscanf(c.c_str(), "speed %u %u %u", &a, &b, &ph) >= 2 && ph <= 1) {
      sys = 2 * a; bitc = 2u << b; Tps = bitc * 1e6 / sys; PHASE = ph; drive(SCK, 1); gap(300); drive(SCK, 0); gap(100); for (int i = 0; i < 201; ++i) { xfer({0}, false); gap(1); }
      fprintf(f, "TUNE SPEED sys_mhz=%u br=%u khz=%u bit=%u phase=%d len1=%u..%u\n", sys, b, sys * 1000 / bitc, bitc, PHASE, 8 * bitc + 41, 8 * bitc + 47);
    } else if (c.rfind("search", 0) == 0) {
      int k0 = c.size() > 7 ? atoi(c.c_str() + 7) : -1; std::vector<std::vector<int>> R, W; cmd5(0x40, 0); gap(100);
      for (int k = 0; k < 48; ++k) { auto r = cmd5(0x80, 0); gap(100); std::vector<int> w{0, r[1], r[2], r[3], r[4]}; if (k == k0) w[1] ^= 1; xfer(w); gap(100); R.push_back(r); W.push_back(w); }
      for (int k = 0; k < 48; ++k) { fprintf(f, "TUNE K %d R", k); for (int v : R[k]) fprintf(f, " %02x", v); fprintf(f, " W"); for (int v : W[k]) fprintf(f, " %02x", v); fprintf(f, "\n"); }
      record(); fprintf(f, "TUNE SEARCH flip=%s len5=%u..%u\n", k0 < 0 ? "none" : std::to_string(k0).c_str(), 40 * bitc + 41, 40 * bitc + 47);
    } else if (c == "record") record();
    else if (sscanf(c.c_str(), "pairs %u %u", &a, &b) == 2) {
      uint32_t data = b, g = b ^ 0x9E3779B9u, wrong = 0, bits = 0, late = 0, cmd = 0, cw = ~0u, cr = ~0u; std::string raw; char L[64];
      for (uint32_t i = 0; i < a; ++i) { uint32_t w = xs32(data); xfer({0, (int)(w >> 24), (int)(w >> 16 & 255), (int)(w >> 8 & 255), (int)(w & 255)}); gap(20 + (xs32(g) & 63) / (double)sys);
        auto q = cmd5(0x80, 0); uint32_t r = (uint32_t)q[1] << 24 | q[2] << 16 | q[3] << 8 | q[4], d = r ^ w; cmd += q[0] != 0; wrong += d != 0; late += d && r == w >> 1; bits += __builtin_popcount(d);
        cw = crc32w(cw, w); cr = crc32w(cr, r); if (a <= 2000) { snprintf(L, sizeof L, "TUNE D %u %08x %08x\n", i, w, r); raw += L; } gap(20 + (xs32(g) & 63) / (double)sys); }
      fprintf(f, "%sTUNE PAIRS n=%u seed=%u wrong=%u bits=%u late1=%u cmd=%u crcw=%08x crcr=%08x len5=%u..%u\n", raw.c_str(), a, b, wrong, bits, late, cmd, ~cw, ~cr, 40 * bitc + 41, 40 * bitc + 47);
    } else { fprintf(f, "TUNE ERR %s\n", c.c_str()); continue; }
    fprintf(f, "TUNE OK %s\n", c.c_str()); fflush(f); }
}

int main(int argc, char** argv) {
  std::map<std::string, std::string> a{{"mhz", "1.125"}, {"mf", "32"}, {"mr", "103"}, {"early", "24"}, {"mode", "tune"}, {"pairs", "2000"}, {"seed", "1"}, {"gap", "10"}, {"sgap", "40"}, {"lead", "1"}, {"trail", "0.5"},
    {"flip", "-1"}, {"pause", "0"}, {"duty", "0.5"}, {"ppm", "0"}, {"v", "0"}, {"trace", "-1"}, {"tag", ""}, {"phase", "0"}, {"mosi", "5"}, {"fw", ""}, {"cmds", ""}, {"log", ""}};
  for (int i = 1; i < argc; ++i) { std::string s = argv[i]; size_t e = s.find('='); if (e == std::string::npos || !a.count(s.substr(0, e))) { fprintf(stderr, "bad arg %s\n", argv[i]); return 2; } a[s.substr(0, e)] = s.substr(e + 1); }
  auto D = [&](const char* k) { return atof(a[k].c_str()); }; auto I = [&](const char* k) { return atoi(a[k].c_str()); };
  std::vector<int> words; { std::ifstream f(a["fw"]); std::string w; while (f >> w) words.push_back(strtol(w.c_str(), nullptr, 16)); }
  if (words.empty()) { fprintf(stderr, "no program %s\n", a["fw"].c_str()); return 2; }
  MF = llrint(D("mf") * 1000); MR = llrint(D("mr") * 1000); EARLY = llrint(D("early") * 1000); LEAD = llrint(D("lead") * 1e6); TRAIL = llrint(D("trail") * 1e6); DUTY = D("duty"); PHASE = I("phase"); MOSID = llrint(D("mosi") * 1000);
  half_ps = 10000 / (1 + D("ppm") * 1e-6); bool old = a["mode"] == "old", tune = a["mode"] == "tune"; double GAP = D("gap"), SGAP = D("sgap"); int flip = I("flip"), trace = I("trace"), ntr = 0;
  const std::vector<int> READ{0x80, 0, 0, 0, 0}, PAT{0xA5, 0x5A, 0xC3, 0x3C};
  const char* p = a["mhz"].c_str();
  while (*p) {
    double mhz = strtod(p, (char**)&p); if (*p == ',') ++p; Tps = 1e6 / mhz; double Tclk = Tps / 20000.0; ntr = 0;
    ctx = new VerilatedContext; ctx->randReset(0); top = new Vst_top(ctx);
    rng = 0x9E3779B97F4A7C15ull ^ (u64)I("seed") * 0x1234567ull ^ (u64)llrint(mhz * 1e4) * 0x9E37ull; for (int i = 0; i < 9; ++i) rnd();
    now_ps = 0; next_edge = 0; edge_f = 0; clk = 0; ui = 2; oe = out = 0; arrive.clear(); host_lvl = miso_last = 1; host_last = -1; cs_high = true; cs_rise = 0; rel_max = 0; set_min = hold_min = 1e9; measure = false;
    auto X = [&](const std::vector<int>& d) { if (ntr++ == trace) { tracing = true; trace0 = now_ps + LEAD; } auto r = xfer(d); tracing = false; return r; };
    top->rst_n = 0; top->clk = 0; set_pins(); rises(5); top->rst_n = 1; top->eval(); rises(5);
    drive(CS, 1); drive(SCK, 0); drive(MOSI, 0); hx({1, 0}); hx({1, 0});
    { std::vector<int> d{0x10, 0}; for (int w : words) { d.push_back(w >> 8); d.push_back(w & 255); } hx(d); }
    hx({1, 4}); hx({1, 1}); rises(400); rel_max = 0;
    if (!a["cmds"].empty()) { FILE* f = fopen(a["log"].c_str(), "w"); if (!f) return 2; session(a["cmds"], f); fclose(f); printf("SESSION %s clocks %.0f release %.0f ns %s\n", a["log"].c_str(), now_ps / 20000.0, rel_max, a["tag"].c_str()); return 0; }
    printf("ST %s mhz %.4f phase %d clk %.3f mf %g mr %g", a["mode"].c_str(), mhz, PHASE, Tclk, D("mf"), D("mr"));
    u64 host = 0, chip = 0; int lo = 0, hi = 0, off = 0, st0 = 0;
    if (old) { gap(600); X(READ); gap(200); }
    if (tune) { drive(SCK, 1); gap(5); drive(SCK, 0); gap(5); X({0x40, 0, 0, 0, 0}); gap(SGAP); }       // one stray clock edge first, as the host's unit gives when it is switched on
    if (old || tune) {
      std::vector<std::vector<int>> gots; std::vector<std::vector<Ev>> eds; std::vector<i64> bases;
      for (int k = 0; k < 48; ++k) {
        auto g = X(READ); gots.push_back(g); eds.push_back(medges); bases.push_back(t_first); host |= (u64)std::equal(PAT.begin(), PAT.end(), g.begin() + 1) << k; gap(SGAP);
        std::vector<int> w{0, g[1], g[2], g[3], g[4]}; if (k == flip) w[1] ^= 1; X(w); gap(SGAP);
      }
      std::vector<int> rec;
      if (old) { auto r = X({0x80, 0, 0, 0, 0, 0, 0, 0, 0, 0}); rec.assign(r.begin() + 1, r.end()); }
      else for (int pg = 1; pg <= 3; ++pg) { X({0x20, pg, 0, 0, 0}); gap(SGAP); auto r = X(READ); rec.insert(rec.end(), r.begin() + 1, r.end()); gap(SGAP); }
      for (int i = 0; i < 6; ++i) chip |= (u64)rec[i] << (8 * i); lo = s8(rec[6]); hi = s8(rec[7]); off = s8(rec[8]); if (!old) st0 = rec[9];
      printf(" | lo %d hi %d off %d chip %012llx host %012llx differ %d", lo, hi, off, (unsigned long long)chip, (unsigned long long)host, __builtin_popcountll(chip ^ host));
      if (!old) printf(" T %.2f state %d", rec[10] + rec[11] / 256.0, rec[9]);
      {                                                   // where the reply edges of every round really were, against the place asked for (the coarse grid gives the fine ones)
        int step = old || Tclk >= 32 ? 4 : 2, best = 0, cur = 0, bs = 16, cst = 0, lost = 0; double worst = 0; bool v = I("v");
        for (int k = 0; k < 32; ++k) if (chip >> k & 1) { if (!cur) cst = k; if (++cur > best) best = cur, bs = cst; } else cur = 0;
        int lk = bs, hk = best ? bs + best - 1 : bs; std::vector<int> lv{0}; for (int b : PAT) for (int q = 7; q >= 0; --q) lv.push_back(b >> q & 1);
        std::string text;
        for (int k = 0; k < 48; ++k) { int o = k < 32 ? (k - 16) * step : k < 40 ? (lk - 16) * step - 4 + k - 32 : (hk - 16) * step - 3 + k - 40;
          std::vector<double> want; for (int i = 1; i <= 32; ++i) if (lv[i] != lv[i - 1]) want.push_back((7 + i) * Tps + o * 20000.0);
          std::vector<Ev> e = eds[k]; while (!e.empty() && e[0].t < bases[k]) e.erase(e.begin()); while (e.size() > want.size()) e.pop_back();
          double mn = 1e9, mx = -1e9; bool fit = e.size() == want.size(); for (size_t q = 0; fit && q < want.size(); ++q) { double d = ((e[q].t - bases[k]) - want[q]) / 20000.0; mn = std::min(mn, d); mx = std::max(mx, d); }
          bool may = o < Tclk - 1 && o > -4 * Tclk + 1;                       // offsets that the program can reach: from four bits before the fall to one bit after it
          if (fit && std::max(-mn, mx) < 3) { if (may) worst = std::max(worst, std::max(-mn, mx)); } else if (may) ++lost;
          char L[200]; int m = snprintf(L, sizeof L, "RND %2d off %+3d got %02x %02x %02x %02x %02x %s", k, o, gots[k][0], gots[k][1], gots[k][2], gots[k][3], gots[k][4], host >> k & 1 ? "ok " : "BAD");
          if (fit) snprintf(L + m, sizeof L - m, " place %+.2f..%+.2f%s\n", mn, mx, may ? "" : " (out of reach)"); else snprintf(L + m, sizeof L - m, " place - (%zu edges, %zu wanted)%s\n", e.size(), want.size(), may ? "" : " (out of reach)");
          text += L; }
        printf(" | launches: largest miss %.2f clocks, rounds misplaced %d", worst, lost); if (v) printf("\n%s", text.c_str());
      }
    }
    if (!old) {
      int n = I("pairs"), bad = 0, bits = 0, cmd = 0; measure = true; std::map<int, int> where;
      for (int i = 0; i < n; ++i) {
        std::vector<int> w{0}; for (int q = 0; q < 4; ++q) w.push_back(rnd64() >> 33 & 255);
        X(w); gap(GAP); if (i == n / 2 && D("pause") > 0) run_to(now_ps + llrint(D("pause") * 1e9));
        auto r = X(READ); gap(GAP); int b = 0; for (int q = 1; q < 5; ++q) { int x = r[q] ^ w[q]; b += __builtin_popcount(x); for (int z = 0; z < 8; ++z) if (x >> (7 - z) & 1) ++where[(q - 1) * 8 + z]; }
        bad += b != 0; bits += b; cmd += r[0] != 0;
      }
      printf(" | pairs %d wrong_reads %d wrong_bits %d cmd_byte_not_0 %d | last change before a read %.1f ns, next one after it %.1f ns | release of MISO %.0f ns after CS", n, bad, bits, cmd, set_min, hold_min, rel_max);
      if (tune) { std::vector<int> rec; for (int pg = 1; pg <= 3; ++pg) { X({0x20, pg, 0, 0, 0}); gap(GAP); auto r = X(READ); rec.insert(rec.end(), r.begin() + 1, r.end()); gap(GAP); }
        u64 c2 = 0; for (int i = 0; i < 6; ++i) c2 |= (u64)rec[i] << (8 * i); printf(" | record after the pairs %s", c2 == chip && s8(rec[6]) == lo && s8(rec[7]) == hi && s8(rec[8]) == off && rec[9] == st0 ? "same" : "CHANGED"); }
      if (I("v") && bits) { printf("\nWHERE"); for (auto& kv : where) printf(" %d:%d", kv.first, kv.second); }
    }
    printf(" | clocks %.0f %s\n", now_ps / 20000.0, a["tag"].c_str()); fflush(stdout);
    top->final(); delete top; delete ctx;
  }
  return 0;
}
