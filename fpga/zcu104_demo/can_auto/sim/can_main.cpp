// CAN ACK 탐색 펌웨어를 칩 RTL(Verilator)에서 돌리고, Bosch CAN 2.0 규격으로 쓴 송신 제어기 모형과 이어 찾은 값을 참값과 견주는 빠른 시험대
// usage: can_sim fw=<hex words> sets="brp,ts1,ts2,sjw;..." [xb=5] [n=1] [dlc=8] [seed=1] [sync=2] [txsync=1] [ppm=0] [phase=0.777] [probes=0]
//   brp, ts1, ts2, sjw   numbers of time quanta (register value + 1) of a controller clocked with 46.875 MHz; the chip is told the bit time only
//   xb      what is taken off the bit time for the wait to an ordinary acknowledge (data byte 9)       n     searches for each set
//   phase   ns from a clock edge of the chip to the controller's first quantum; n=0 only looks at the ordinary acknowledges
//   sync    clocks of the controller from the bus to its bit timing logic (two flip-flops)             ppm   error of the controller's clock
//   txsync  1: a transmitter that sends a recessive bit resynchronizes on a late edge too (ISO 11898-1); 0: it does not (Bosch CAN 2.0, section 8, rule 5)
// The model works on time quanta: sync segment 1, ts1, ts2; the bus is read at the end of ts1; a recessive to dominant edge after a recessive
// reading moves the bit by at most sjw quanta. It sends data frames back to back, wants a dominant acknowledge and a recessive delimiter, and
// answers an error with six dominant bits, eight recessive ones, three bits of intermission and the same frame again.
#include "Vnl_top.h"
#include "verilated.h"
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <string>
#include <vector>
typedef uint64_t u64;
static const u64 HALF = 10000;                       // 50 MHz
static const double REF_PS = 1e12 / 46.875e6;
static VerilatedContext* ctx; static Vnl_top* top;
static u64 now_ps = 0, next_edge = 0; static int clk = 0; static uint8_t ui = 2;
static int p0 = 1, node_tx = 1, lvl = 1; static bool late_seen = false;
struct Ev { double t; int l; }; static std::vector<Ev> hist, txd;           // the bus; the chip's TXD
static u64 rng = 1; static uint32_t rnd() { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; return (uint32_t)(rng >> 16); }

static void bus(double t) {
  int v = (top->bus & 1) & node_tx;
  if ((top->bus & 1) != p0) { p0 = top->bus & 1; txd.push_back({t, p0}); }
  if (v != lvl) { lvl = v; hist.push_back({t, v}); if (hist.size() > 8192) hist.erase(hist.begin(), hist.begin() + 4096); top->ext_out = lvl << 1; top->eval(); }
}
static int level_at(double t) { for (size_t i = hist.size(); i-- > 0;) if (hist[i].t <= t) return hist[i].l; return 1; }

struct Node {
  int brp, ts1, ts2, sjw, dlcmax; double tq, sync; bool txsync;
  double next; int q = 0, ext = 0, cut = 0; bool synced = false; int prev = 1, last = 1;
  enum { IDLE, FRAME, FLAG, DELIM, INTER } st = IDLE; int n = 14, i = 0, err = 0; std::vector<int> bits;
  long sent = 0, eack = 0, ebit = 0; int tec = 0, tecmax = 0; std::vector<double> slots;
  int seqbit(int k) { return k < (int)bits.size() ? bits[k] : 1; }           // then delimiter, acknowledge, delimiter, 7 end of frame, 3 intermission
  void make() {
    std::vector<int> f; auto put = [&](uint32_t v, int w) { for (int k = w - 1; k >= 0; --k) f.push_back((v >> k) & 1); };
    bool ide = rnd() & 1; int d = rnd() % (dlcmax + 1);
    put(0, 1); put(rnd() & 0x7FF, 11);
    if (ide) { put(3, 2); put(rnd() & 0x3FFFF, 18); put(0, 3); } else put(0, 3);
    put(d, 4); for (int k = 0; k < d; ++k) put(rnd() & 255, 8);
    uint32_t c = 0; for (int b : f) { int x = b ^ ((c >> 14) & 1); c = (c << 1) & 0x7FFF; if (x) c ^= 0x4599; }
    put(c, 15); bits.clear(); int run = 0, lastb = -1;
    for (int b : f) { bits.push_back(b); run = b == lastb ? run + 1 : 1; lastb = b; if (run == 5) { bits.push_back(!b); lastb = !b; run = 1; } }
  }
  void error(int kind) { if (!err) err = kind; }
  void newbit(double t) {
    q = 0; ext = cut = 0; synced = false;
    if (st == IDLE && --n <= 0) { make(); i = 0; st = FRAME; }
    if (st == FRAME) {
      if (err) { st = FLAG; n = 6; err == 1 ? ++eack : ++ebit; tec += 8; if (tec > tecmax) tecmax = tec; err = 0; }
      else if (i == (int)bits.size() + 13) { ++sent; if (tec) --tec; make(); i = 0; }
    }
    if (st == FRAME) { if (i == (int)bits.size() + 1) slots.push_back(t); node_tx = seqbit(i); }
    if (st == FLAG) { if (n) { node_tx = 0; --n; } else { st = DELIM; n = 8; } }
    if (st == DELIM) node_tx = 1;
    if (st == INTER) { node_tx = 1; if (n) --n; else { st = FRAME; i = 0; node_tx = bits[0]; } }
  }
  void sample(int rx) {
    last = rx;
    if (st == FRAME) { int nb = bits.size();
      if (i == nb + 1) { if (rx) error(1); } else if (i < nb + 10 && rx != seqbit(i)) error(2);
      ++i; }
    else if (st == DELIM && rx && --n == 0) { st = INTER; n = 3; }
  }
  void step() {                                       // the end of quantum q at time `next`
    double t = next; next += tq; int rx = level_at(t - sync); int nq = 1 + ts1 + ts2; bool jump = false;
    if (prev == 1 && rx == 0 && last == 1 && !synced && q > 0) {
      if (q <= ts1 + ext) { if (node_tx == 1 && txsync) { ext += std::min(q, sjw); synced = true; } }
      else { int left = nq + ext - q; synced = true; if (left <= sjw) jump = true; else cut = sjw; } }
    prev = rx;
    if (q == ts1 + ext) sample(rx);
    ++q;
    if (jump) { newbit(t); synced = true; }
    else if (q >= nq + ext - cut) newbit(t);
    top->eval(); bus(t);
  }
};
static Node* node = nullptr;
static void clock_edge() {
  while (node && node->next < (double)next_edge) node->step();
  now_ps = next_edge; clk ^= 1; top->clk = clk; top->eval(); bus((double)now_ps); if (top->tg_late0) late_seen = true; next_edge += HALF;
}
static void rises(long n) { while (n) { clock_edge(); if (clk) --n; } }
static void pins() { top->ui_in = ui; top->eval(); }
static std::vector<int> hx(const std::vector<int>& d) {                     // the chip's command port, as Bench.xfer of test/test.py
  ui &= ~2; pins(); rises(5); std::vector<int> rx;
  for (int b : d) { int v = 0;
    for (int k = 7; k >= 0; --k) { ui = (ui & ~4) | (((b >> k) & 1) << 2); pins(); rises(5); v = v << 1 | (top->uo_out & 1); ui |= 1; pins(); rises(5); ui &= ~1; pins(); rises(5); }
    rx.push_back(v); }
  ui |= 2; pins(); rises(5); return rx;
}
int main(int argc, char** argv) {
  std::map<std::string, std::string> a{{"sets", "15,6,3,2"}, {"xb", "5"}, {"n", "1"}, {"dlc", "8"}, {"seed", "1"}, {"sync", "2"}, {"txsync", "1"}, {"ppm", "0"}, {"phase", "0.777"}, {"probes", "0"}};
  for (int i = 1; i < argc; ++i) { std::string s = argv[i]; size_t e = s.find('='); if (e == std::string::npos) return 2; a[s.substr(0, e)] = s.substr(e + 1); }
  auto I = [&](const char* k) { return atoi(a[k].c_str()); };
  std::vector<int> words; { std::ifstream f(a["fw"]); std::string w; while (f >> w) words.push_back(strtol(w.c_str(), nullptr, 16)); }
  if (words.empty()) { fprintf(stderr, "no program\n"); return 2; }
  ctx = new VerilatedContext; ctx->randReset(0); top = new Vnl_top(ctx); rng = 0x9E3779B97F4A7C15ull ^ (u64)I("seed") * 0x1234567ull; for (int i = 0; i < 9; ++i) rnd();
  top->rst_n = 0; top->clk = 0; top->ext_oe = 2; top->ext_out = 2; pins(); rises(5); top->rst_n = 1; top->eval(); rises(200);
  const char* p = a["sets"].c_str(); int bad = 0;
  while (*p) {
    int s[4]; for (int k = 0; k < 4; ++k) { s[k] = strtol(p, (char**)&p, 10); if (*p) ++p; }
    int nq = 1 + s[1] + s[2], num = 16 * nq * s[0], N = num / 15, K = num % 15, T = (int)std::lround(num / 30.0);
    std::vector<int> img{0x12, 0, N >> 8, N & 255, 0, K, 0, 15, T, T - 3, T / 2 - 10, T - I("xb")}; for (int k = 0; k < 22; ++k) img.push_back(0);
    node = nullptr; node_tx = 1; bus((double)now_ps);
    hx({1, 0}); { std::vector<int> d{0x10, 0}; for (int w : words) { d.push_back(w >> 8); d.push_back(w & 255); } hx(d); }
    hx({1, 4}); hx(img); hist.clear(); txd.clear(); late_seen = false;
    Node nd; nd.brp = s[0]; nd.ts1 = s[1]; nd.ts2 = s[2]; nd.sjw = s[3]; nd.dlcmax = I("dlc"); double r = REF_PS / (1 + atof(a["ppm"].c_str()) * 1e-6);
    nd.tq = s[0] * r; nd.sync = I("sync") * r; nd.txsync = I("txsync"); nd.next = now_ps + atof(a["phase"].c_str()) * 1000; node = &nd;
    hx({1, 1}); double bit = nq * nd.tq; rises((long)(60 * bit / 20000));
    // where an ordinary acknowledge lies: start against the start of the slot, end against its end
    rises((long)(1500 * bit / 20000)); double s0 = 1e18, s1 = -1e18, e0 = 1e18, e1 = -1e18; int nack = 0;
    for (double sl : nd.slots) for (size_t k = 0; k + 1 < txd.size(); ++k) if (txd[k].l == 0 && std::fabs(txd[k].t - sl) < bit / 2) { double x = txd[k].t - sl, y = txd[k + 1].t - sl - bit; s0 = std::min(s0, x); s1 = std::max(s1, x); e0 = std::min(e0, y); e1 = std::max(e1, y); ++nack; }
    double tk = 40000.0, tq = nd.tq / tk, sp = (1 + s[1]) * tq - nd.sync / tk;           // in ticks: the instant the bus is read, in the time of the controller's own output
    printf("SET %d,%d,%d,%d T %d (%.3f ticks, %.1f kbit/s) quantum %.2f read point %.2f ticks | ordinary ACK %d: start %.0f..%.0f end %.0f..%.0f ns\n", s[0], s[1], s[2], s[3], T, nq * tq, 1e9 / bit, tq, sp, nack, s0 / 1e3, s1 / 1e3, e0 / 1e3, e1 / 1e3);
    for (int k = 0; k < I("n"); ++k) {
      double t0 = now_ps; long f0 = nd.sent, x0 = nd.eack + nd.ebit; hx({0x20, 1}); std::vector<int> d;
      for (;;) { rises((long)(100 * bit / 20000)); d = hx({0x13, 0x10, 0, 0, 0, 0, 0, 0, 0, 0, 0}); if (d[2] == ((k + 1) & 255)) break; if (now_ps - t0 > 3e12) { printf("NO END done %d\n", d[2]); ++bad; break; } }
      int LO = d[3], HI = d[4], SL = d[5], JW = d[6], TQ = d[7];
      printf("FOUND %d,%d,%d,%d #%d LO %d (%+.2f) HI %d (%+.2f) SL %d (%+.2f) JW %d (sjw %.2f ticks) TQ %d (%+.2f) | error flags %d after ordinary %d bad frames %d | frames %ld errors %ld tec max %d late %d %.1f ms\n",
             s[0], s[1], s[2], s[3], k, LO, LO - sp, HI, HI - sp, SL, SL - sp, JW, s[3] * tq, TQ, TQ - tq, d[8], d[9], d[10], nd.sent - f0, nd.eack + nd.ebit - x0, nd.tecmax, (int)late_seen, (now_ps - t0) / 1e9);
      if (I("probes")) { std::vector<int> c{0x13, 0xA0}; for (int j = 0; j < 96; ++j) c.push_back(0); auto g = hx(c); printf("PROBES"); for (int j = 2; j + 1 < 98; j += 2) if (g[j] || g[j + 1]) printf(" %d.%d%c", g[j + 1] >> 1, g[j], g[j + 1] & 1 ? '+' : '-'); printf("\n"); }
    }
    { auto g = hx({0x13, 0x1E, 0, 0}); int fr = g[2] + 256 * g[3]; printf("FRAMES %d,%d,%d,%d sent %ld, counted by the chip %d\n", s[0], s[1], s[2], s[3], nd.sent, fr); if (fr != nd.sent && fr != nd.sent + 1) ++bad; }
    nd.slots.clear(); fflush(stdout);
  }
  printf("CAN_SIM_END bad %d\n", bad); return bad != 0;
}
