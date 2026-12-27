// FT4232H 채널 D 의 모형(보내는 쪽은 프레임을 잇달아, 받는 쪽은 비트를 열 번 나누어 봄)과 AXI 접근을 파이프로 받는 Verilator 시험대
// The wrapper and the chip are the real Verilog (tb_uart.v). One command per line on stdin, one answer per line on stdout:
//   W <addr> <data>, R <addr>, T <clocks>, N     as in parts_i2c.cpp
//   P <baud> <bits> <par> <stop>    the port of the PC: real baud rate (a fraction is allowed), 7 or 8 bits, 0 none 1 odd 2 even, 1 or 2 stop bits
//   S <hex>                         bytes for the transmitter
//   G                               -> <received bytes hex|-> <parity errors> <framing errors> <breaks> <bytes not sent yet>   (errors since P)
//   Q                               end: summary lines go to the log file
#include "Vtb_uart.h"
#include "Vtb_uart__Dpi.h"
#include "verilated.h"
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <string>
double sc_time_stamp() { return 0; }
static Vtb_uart *d;
static int64_t cyc = 0;
static int acc = 300, qmax = 0;
static unsigned q_op = 0, q_addr = 0, q_data = 0, q_ans = 0;
static bool q_busy = false;
void host_poll(unsigned int *op, unsigned int *addr, unsigned int *data) { *op = q_op; *addr = q_addr; *data = q_data; q_op = 0; }
void host_done(unsigned int data) { q_ans = data; q_busy = false; }

static double T = 1e6;                         // bit time in ps
static int nb = 8, par = 0, nstop = 1;
static double ppm = 0;
// ---- transmitter of the FT4232H (TXD, FPGA pin A20)
static std::deque<int> txq; static int txl = 1, tx_i = -1, tx_v = 0; static double tx_next = 0; static int64_t nsent = 0;
static int parity(int v) { int p = __builtin_popcount(v & ((1 << nb) - 1)) & 1; return par == 1 ? !p : p; }
static int level(int v, int i) { return i == 0 ? 0 : i <= nb ? (v >> (i - 1)) & 1 : (par && i == nb + 1) ? parity(v) : 1; }
static void tx_step(double now) {
    int n = 1 + nb + (par ? 1 : 0) + nstop;
    while (true) {
        if (tx_i < 0) { if (txq.empty()) { tx_next = now; return; } tx_v = txq.front(); txq.pop_front(); tx_i = 0; txl = 0; tx_next += T; nsent++; }
        if (now < tx_next) return;
        if (++tx_i >= n) { tx_i = -1; txl = 1; if (txq.empty()) return; continue; }
        txl = level(tx_v, tx_i); tx_next += T;
    }
}
// ---- receiver (RXD, FPGA pin C19): ten looks a bit, the start seen at the first look at 0, each bit taken at its middle look
static std::string rxs; static int r_st = 0, r_k = 0, r_v = 0, r_bit = 0, npe = 0, nfe = 0, nbrk = 0, r_par = 0; static double r_next = 0; static int64_t nrx = 0;
static void rx_look(int l) {
    if (r_st == 0) { if (!l) { r_st = 1; r_k = 0; r_v = 0; r_bit = 0; r_par = 0; } return; }
    if (r_st == 2) { if (l) r_st = 0; return; }                     // after a framing error: wait for a 1
    r_k++;
    if (r_k == 5) { if (l) r_st = 0; return; }                      // no start bit after all
    if (r_k < 15 || (r_k - 5) % 10) return;
    int n = nb + (par ? 1 : 0);
    if (r_bit < nb) r_v |= l << r_bit; else if (r_bit < n) r_par = l;
    if (r_bit++ == n) {                                             // the first stop bit
        char h[4]; snprintf(h, sizeof h, "%02x", r_v);
        if (!l) { if (r_v == 0) nbrk++; else nfe++; r_st = 2; } else { if (par && r_par != parity(r_v)) npe++; r_st = 0; }
        rxs += h; nrx++;
    }
}
static void tick() {
    cyc++; double now = cyc * 20000.0;
    tx_step(now); d->rx = txl;
    int before = d->tx;
    d->clk = 0; d->eval();
    while (r_next < now) { rx_look(before); r_next += T / 10; }
    d->clk = 1; d->eval();
    if (d->queued > qmax) qmax = d->queued;
}
int main(int argc, char **argv) {
    std::string flog = "uart.log";
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i]; size_t e = a.find('=');
        if (a[0] != '+' || e == std::string::npos) continue;
        std::string k = a.substr(1, e - 1), v = a.substr(e + 1);
        if (k == "log") flog = v; else if (k == "acc") acc = atoi(v.c_str()); else if (k == "ppm") ppm = atof(v.c_str());
    }
    d = new Vtb_uart; d->clk = 0; d->rx = 1; d->eval();
    for (int i = 0; i < 200; i++) tick();
    static char line[1 << 17];
    while (fgets(line, sizeof line, stdin)) {
        char c = line[0];
        if (c == 'W' || c == 'R') {
            unsigned a = 0, v = 0; sscanf(line + 1, "%x %x", &a, &v);
            q_addr = a; q_data = v; q_busy = true; q_op = c == 'W' ? 1 : 2;
            while (q_busy) tick();
            for (int i = 0; i < acc; i++) tick();
            printf("%x\n", c == 'W' ? 0 : q_ans);
        } else if (c == 'T') { long long n = atoll(line + 1); while (n-- > 0) tick(); printf("0\n"); }
        else if (c == 'N') printf("%lld\n", (long long)cyc);
        else if (c == 'P') {
            double b; sscanf(line + 1, "%lf %d %d %d", &b, &nb, &par, &nstop); T = 1e12 / (b * (1 + ppm * 1e-6));
            r_next = cyc * 20000.0 + T * 0.037; r_st = 0; npe = nfe = nbrk = 0; rxs.clear(); printf("0\n");
        } else if (c == 'S') { for (char *p = line + 2; p[0] > ' ' && p[1] > ' '; p += 2) { unsigned x; sscanf(p, "%2x", &x); txq.push_back((int)x); } printf("0\n"); }
        else if (c == 'G') { printf("%s %d %d %d %zu\n", rxs.empty() ? "-" : rxs.c_str(), npe, nfe, nbrk, txq.size()); rxs.clear(); }
        else if (c == 'Q') break;
        else printf("BAD\n");
        fflush(stdout);
    }
    FILE *lg = fopen(flog.c_str(), "w");
    fprintf(lg, "END %lld sent %lld received %lld queue_max %d\n", (long long)cyc, (long long)nsent, (long long)nrx, qmax); fclose(lg); delete d; return 0;
}
