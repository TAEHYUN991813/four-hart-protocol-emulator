// g474_uart_cause_unit.c 를 이 PC 에서 그대로 돌리는 흉내 장치: line_scope3 의 것에 S3 의 전압(DAC, 풀업, 풀다운), F446 입력의 히스테리시스, 옆 선의 잡음, SPI1, nTRST low 에서의 JTAG/SWD 전환을 더함
// Built by test_emu.sh after a common.h whose REG(a) is the proxy below. Not a timing model: every register access takes 8 core
// clocks, plain memory none. What it checks: the event logic of the program (which events, the kept window, U_SCOPE / U_EV lines),
// the PC script and the classifier on them.
// Chip model: every character the G474 sends (S1) is echoed on S0 LAT_BITS bit times after its stop bit, one after another.
// Voltages (VREF_MV, default 3300): S1 = G474 push-pull 0.02 / 3.28 V, edges exp(-t / 10 ns); S0 = chip pad with the 1.5 k pull-up,
// low 0.05 V, high 3.25 V, rising edge exp(-t / TAU_NS, default 60 ns), idle high.
// FAULTS=<kind>:<from_us>:<len_us>,... (emulated time since the emulator started); the kind acts on the echoes that start in it:
//   weak  S0 high only 1.35 V (pull-up lost): the USART reads 0 bits, FE      gnd   S0 and S1 low +0.8 V, high -0.7 V; one bit read wrong
//   hi    S0 stuck at 3.25 V, no echo (strand open)                          low   S0 stuck at 0.05 V: 0x00 with FE (break)
//   pin   the first echo: wire right, the USART gets bit 4 flipped            chip  the first echo: the chip sends bit 2 flipped
//   glitch the first echo: a 300 ns low pulse in the middle of its first '1' data bit; the USART gets that bit as 0
//   wdrop0 / wdrop1 / wdropb (watch mode): the pull-up of S0 / S1 / both opens: the line falls to 0 V through the G474 pull-down
//         and the line capacitance (tau WTAU_NS, default 1600 ns) and comes back at once when it closes; the rest level is 3.18 V
//   wsag0 / wsagb (uwet): S0 falls to 1.35 V (the FPGA's weak '1' alone) for the span / and S1 (nobody drives it in the idle part)
//         sags to 0.5 V with tau 30 us; the USART gets one 0x00 with FE one character after the start
//   wpull0 (uwet, line_scope2): S0 pulled to 0.6 V for the span (the F446's PA13 through R30 220 Ohm against the 1.5 k pull-up),
//         only while PA4 does not hold S3 low; the USART gets one 0x00 with FE one character after the start
// S3 model: FPGA pull-up 30 k to 3.3 V against the F446 pull-down 40 k (1.89 V open), the PA4 pull-up / pull-down 40 k; 0 V when PA4 drives low.
// S2: 3.0 V.
// F446 SWJ-DP model (SWD_TARGET=1, default; 0: no target on the wire, the line stays at its pull-up): starts in JTAG; a run of 50 or
// more ones followed by 0xE79E (LSB first) puts it in SWD, by 0xE73C back in JTAG. In SWD, after a line reset (50 ones) and a 0, a
// request 0xA5 (DPIDR read) is answered on the next rising edges: ACK 001, 0x2BA01477, parity, then it lets go. Other requests: no answer.
// SWCLK = PA4 (rising edge = the target samples), SWDIO = PA7 or PA9 (both on S0).
// SWITCH_S=<s> with CHIP_BRR=<a>,<b>: the chip's bit time alternates every s seconds; an echo at another bit time than the G474's
// arrives as 0xF0 with FE.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <map>
#include <string>
#include <vector>
#include <pty.h>
#include <termios.h>
#include <unistd.h>
#include <sys/select.h>
static uint32_t bus_read(uint32_t a); static void bus_write(uint32_t a, uint32_t v);
static uint16_t emu_vrefint_cal() { return (uint16_t)(1.212 / 3.0 * 4096 + 0.5); }
struct Reg {
    uint32_t a;
    operator uint32_t() const { return bus_read(a); }
    uint32_t operator=(uint32_t v) const { bus_write(a, v); return v; }
    void operator|=(uint32_t v) const { bus_write(a, bus_read(a) | v); }
    void operator&=(uint32_t v) const { bus_write(a, bus_read(a) & v); }
};
#define main fw_main
#include "g474_uart_cause_unit.c"
#undef main
extern const void *const vectors[16] = {0};

static uint64_t now;
static uint32_t mem[256];
/* every other register: its own word (a map, so that two registers never share one) */
static std::map<uint32_t, uint32_t> regs;
static uint32_t &slot(uint32_t a) { return regs[a]; }
static int fd = -1, lp_idle;
static long env(const char *k, long d) { const char *s = getenv(k); return s ? strtol(s, 0, 0) : d; }
static const double US = 144.0;
static bool watch_on;
static uint32_t &slot(uint32_t a);
static bool s3_held() { return ((slot(GPIOA) >> 8) & 3) == 1; }
/* cause kit: S3 = FPGA pull-up 88 k, F446 pull-down 40 k, DAC1_OUT1 behind 11.7 k, the PA4 pulls 40 k; PA4 or PB3 (SPI1 SCK, resting low) push-pull */
static bool f_drv_low(); static double VREF;
static double s3_volt() {
    uint32_t ma = (slot(GPIOA) >> 8) & 3, mb = (slot(GPIOB) >> 6) & 3;
    if (ma == 1) return (slot(GPIOA + 0x14) >> 4) & 1 ? 3.28 : 0.0;
    if (mb == 2) return 0.0;
    double g = 1 / 88.0 + 1 / 40.0, i = 3.3 / 88.0; uint32_t pu = (slot(GPIOA + 0x0C) >> 8) & 3;
    if (pu == 1) { g += 1 / 40.0; i += 3.3 / 40.0; } if (pu == 2) g += 1 / 40.0;
    if (slot(0x50000800u) & 1) { g += 1 / 11.7; i += slot(0x50000808u) / 4096.0 * 3.3 / 11.7; }
    return i / g;
}

struct Fault { std::string k; double a, b; bool used; };
static std::vector<Fault> faults;
static Fault *fault_at(uint64_t t, const char *k) {
    for (auto &f : faults) if (f.k == k && t >= f.a * US && t < (f.a + f.b) * US) return &f;
    return 0;
}
static Fault *fault_once(uint64_t t, const char *k) {
    for (auto &f : faults) if (f.k == k && !f.used && t >= f.a * US) { f.used = true; return &f; }
    return 0;
}

// a character on a wire: start time, bit time (cycles), the 10 or 11 levels, the electrical kind
struct Ch { uint64_t t; double bt; int nb; int bits[12]; int kind; double gpos; };
static std::deque<Ch> s1w, s0w; static std::deque<std::pair<uint64_t, int>> s1n;   // s1n: edges of S1 that have not moved S3 yet
static void frame(Ch &c, uint8_t v, int par, double bt) {
    int n = 0, ones = 0; c.bits[n++] = 0; for (int b = 0; b < 8; b++) { c.bits[n++] = (v >> b) & 1; ones += (v >> b) & 1; }
    if (par) c.bits[n++] = (par == 1) ? !(ones & 1) : (ones & 1);
    c.bits[n++] = 1; c.nb = n; c.bt = bt; c.kind = 0; c.gpos = -1;
}
// ---- USART1 (G474) and the chip
static uint32_t cr1, cr2, brr, icr_pending; static std::deque<uint64_t> txq_t; static std::deque<uint8_t> txq_v;
static uint64_t tx_end, chip_end;
struct Rx { uint64_t t; uint8_t v; uint32_t fl; };
static std::deque<Rx> sched, rxf; static bool ore;
static long LAT; static double SWITCH; static long CBRR[2];
static int par_of() { return (cr1 & (1u << 10)) ? ((cr1 & (1u << 9)) ? 1 : 2) : 0; }
#include <ctime>
static time_t t_wall; static bool f_drv_low();
static bool chip_runs() { return time(0) - t_wall >= env("CHIP_RUN_S", 0); }
static void chip_echo(uint64_t t_stop, uint8_t v, double bt) {
    if (!chip_runs()) return;
    int par = par_of(); uint64_t st = t_stop + (uint64_t)(LAT * bt); if (st < chip_end) st = chip_end;
    Ch c; uint32_t fl = 0; uint8_t got = v;
    if (SWITCH > 0) { long cb = CBRR[((long)(st / (SWITCH * 1e6 * US))) & 1]; if (cb != (long)brr) { got = 0xF0; fl = 2; } }
    if (fault_at(st, "hi")) return;
    if (Fault *f = fault_once(st, "chip")) { (void)f; v ^= 0x04; got ^= 0x04; }
    frame(c, v, par, bt); c.t = st;
    if (fault_at(st, "weak")) { c.kind = 1; got = 0; fl |= 2; }
    if (fault_at(st, "gnd")) { c.kind = 2; got ^= 0x40; }
    if (fault_at(st, "low")) { c.kind = 3; got = 0; fl |= 2; }
    if (fault_once(st, "pin")) got ^= 0x10;
    if (fault_once(st, "glitch")) { int b = 1; while (b < 9 && !c.bits[b]) b++; if (b < 9) { c.gpos = b + 0.5; got &= (uint8_t)~(1u << (b - 1)); } }
    s0w.push_back(c); chip_end = st + (uint64_t)(c.nb * bt);
    sched.push_back({chip_end - (uint64_t)(bt / 2), got, fl});
}
static void usart() {
    double bt = brr; int par = par_of();
    while (!txq_v.empty() && (cr1 & 9) == 9) {
        uint64_t st = txq_t.front() > tx_end ? txq_t.front() : tx_end; if (st > now) break;
        Ch c; frame(c, txq_v.front(), par, bt); c.t = st;
        if (fault_at(st, "gnd")) c.kind = 2;
        s1w.push_back(c); { int pv = 1; for (int b = 0; b < c.nb; b++) if (c.bits[b] != pv) { s1n.push_back({st + (uint64_t)(b * bt), c.bits[b]}); pv = c.bits[b]; } } tx_end = st + (uint64_t)(c.nb * bt);
        chip_echo(tx_end, txq_v.front(), bt); txq_v.pop_front(); txq_t.pop_front();
    }
    for (auto &f : faults) if ((f.k == "wsag0" || f.k == "wsagb" || (f.k == "wpull0" && !s3_held())) && !f.used && now >= f.a * US) {
        f.used = true; sched.push_back({(uint64_t)(f.a * US + 10 * bt), 0, 2});
    }
    while (!sched.empty() && sched.front().t <= now) {
        if (f_drv_low()) { sched.front().v = 0; sched.front().fl = 2; }
        if ((cr1 & 5) == 5) { if (rxf.size() < 8) rxf.push_back(sched.front()); else ore = true; }
        sched.pop_front();
    }
    while (s1w.size() > 64) s1w.pop_front();
    while (s0w.size() > 64) s0w.pop_front();
}
static double level(const std::deque<Ch> &w, uint64_t t, bool s0) {
    double tau = s0 ? env("TAU_NS", 60) * 0.144 : 1.44;
    for (auto it = w.rbegin(); it != w.rend(); ++it) {
        const Ch &c = *it; if (t < c.t) continue;
        double d = (double)(t - c.t); if (d >= c.nb * c.bt + 6 * tau) break;
        double lo = 0.05, hi = s0 ? 3.25 : 3.28;
        if (c.kind == 1) hi = 1.35; if (c.kind == 2) { lo += 0.8; hi -= 0.7; }
        if (c.kind == 3) return 0.05;
        int b = (int)(d / c.bt); if (b >= c.nb) b = c.nb - 1;
        double in = d - b * c.bt; int cur = c.bits[b], prev = b ? c.bits[b - 1] : 1;
        if (c.gpos >= 0 && fabs(d / c.bt - c.gpos) * c.bt < 0.15 * US) return lo;
        if (!cur) return lo;
        if (prev) return hi;
        return lo + (hi - lo) * (1 - exp(-in / tau));
    }
    if (s0 && fault_at(t, "low")) return 0.05;
    double rest = s0 ? 3.25 : 3.28;
    if (watch_on && (slot(GPIOA + 0x0C) >> 18 & 3) != 2) {
        for (auto &f : faults) if (t >= f.a * US && t < (f.a + f.b) * US) {
            if (f.k == "wsagb" && !s0) return 0.5 + (rest - 0.5) * exp(-(t - f.a * US) / (30 * US));
            if ((f.k == "wsag0" || f.k == "wsagb") && s0) return 1.35;
            if (f.k == "wpull0" && s0 && !s3_held()) return 0.6;
        }
    } else if (watch_on) {
        rest = 3.18;
        for (auto &f : faults) if ((f.k == "wdropb" || f.k == (s0 ? "wdrop0" : "wdrop1")) && t >= f.a * US && t < (f.a + f.b) * US)
            return rest * exp(-(t - f.a * US) / (env("WTAU_NS", 1600) * 0.144));
    }
    return rest;
}
// ---- ADC2 + DMA2 ring
static bool awd, awd2; static uint32_t tr1;
static bool adc_run; static uint64_t adc_t0, adc_done, adc_stop_n; static uint32_t a1cr, a2cr;
static void adc_fill() {
    if (!adc_run) return;
    uint64_t sp = slot(ADC2B + 0x14) ? 60 : 44, n = (now - adc_t0) / sp; uint32_t sq = slot(ADC2B + 0x30); bool two = (sq & 15) == 1, quad = (sq & 15) == 3 && ((sq >> 24) & 31) == 17;
    watch_on = two || quad;
    for (; adc_done < n; adc_done++) {
        uint64_t t = adc_t0 + adc_done * sp; bool s1 = two ? (adc_done % 2 == 1) : quad ? (adc_done % 4 == 1) : (adc_done % 4 == 3);
        bool s3 = quad && adc_done % 4 == 3;
        double v = s3 ? s3_volt() : s1 ? level(s1w, t, false) : level(s0w, t, true); if (!s3 && !s1 && f_drv_low()) v = v > 1.4 ? (chip_runs() ? 0.85 : 0.48) : 0.25;
        int c = (int)(v / VREF * 256); if (c > 255) c = 255; if (c < 0) c = 0;
        abuf[adc_done % ABUF] = (uint8_t)c;
        if ((slot(ADC2B + 0x0C) >> 23 & 1) && (uint32_t)c < ((tr1 & 0xFFF) >> 4)) awd = true;
        if (quad && !s3 && slot(ADC2B + 0xA0) && (uint32_t)c < (slot(ADC2B + 0x24) & 0xFF)) awd2 = true;
    }
}
static uint32_t isr() {
    uint32_t v = (1u << 21) | (1u << 22);
    if (!rxf.empty()) v |= (1u << 5) | (rxf.front().fl & 7);
    if (ore) v |= 1u << 3;
    if (txq_v.size() < 8) v |= 1u << 7;
    if (txq_v.empty() && tx_end <= now) v |= 1u << 6;
    return v;
}
// ---- the F446's SWJ-DP. nTRST is low, so the TAP is always in Test-Logic-Reset: the JTAG-to-SWD sequence is taken wherever it comes
// (IHI 0031G B5.2.1); J2S_ONES=1: only after 50 ones (the other possible reading). SWD-to-JTAG only right after 50 ones.
static int swd_mode, swd_ones, swd_ok, swd_req = -1, swd_drv, swd_out; static uint32_t swd_sh, sh16; static std::deque<int> swd_q; static bool pre50[17];
static long n_edges, n_noise;
static bool f_drv_low() { return swd_drv && !swd_out; }
static void swd_edge(int bit) {
    n_edges++;
    if (swd_drv) { if (!swd_q.empty()) { swd_out = swd_q.front(); swd_q.pop_front(); } else swd_drv = 0; return; }
    for (int i = 16; i > 0; i--) pre50[i] = pre50[i - 1];
    if (bit) swd_ones++; else swd_ones = 0;
    pre50[0] = swd_ones >= 50; sh16 = ((sh16 << 1) | (uint32_t)bit) & 0xFFFF;
    if (!swd_mode && sh16 == 0x79E7 && (pre50[16] || !env("J2S_ONES", 0))) { swd_mode = 1; swd_ok = 1; swd_req = -1; return; }
    if (swd_mode && sh16 == 0x3CE7 && pre50[16]) { swd_mode = 0; swd_ok = 0; swd_req = -1; return; }
    if (swd_ones >= 50) { swd_req = -1; if (swd_mode) swd_ok = 1; return; }
    if (!swd_mode || !swd_ok || swd_ones == 49) return;
    if (swd_req < 0) { static int prev; if (bit && !prev) { swd_req = 1; swd_sh = 1; } prev = bit; return; }
    swd_sh |= (uint32_t)bit << swd_req;
    if (++swd_req == 8) {
        swd_req = -1;
        if ((swd_sh & 0xFF) == 0xA5 && env("SWD_TARGET", 1)) {
            uint32_t v = 0x2BA01477u, p = 0; for (int i = 0; i < 32; i++) p ^= (v >> i) & 1;
            swd_q.clear(); swd_q.push_back(1); swd_q.push_back(0); swd_q.push_back(0);
            for (int i = 0; i < 32; i++) swd_q.push_back((v >> i) & 1);
            swd_q.push_back((int)p);
            swd_drv = 1; swd_out = 1;
        } else swd_ok = 0;                               // a protocol error: silent until the next line reset
    }
}
static int mosi = -1;
static int swdio_line() {
    uint32_t mo = slot(GPIOA), od = slot(GPIOA + 0x14);
    if (((mo >> 14) & 3) == 1) return (od >> 7) & 1;
    if (((mo >> 18) & 3) == 1) return (od >> 9) & 1;
    if (mosi >= 0) return mosi;
    if (swd_drv) return swd_out;
    return level(s0w, now, true) > 1.4;
}
/* the Schmitt trigger of PA14: VTP_MV, VTM_MV; noise: every edge of S1 moves S3 by NOISE_MV for a moment, and IDLE_HZ: such a pair of
   moves comes by itself so often a second */
static int s3_state; static double VTP, VTM, NOISE; static long IDLE_HZ; static uint64_t next_idle; 
static void schmitt(double v) { if (!s3_state && v > VTP) { s3_state = 1; swd_edge(swdio_line()); } else if (s3_state && v < VTM) s3_state = 0; }
static bool dirty = true; static double vs; static bool driven;
static void s3_step() {
    if (dirty) { dirty = false; vs = s3_volt(); schmitt(vs); driven = ((slot(GPIOA) >> 8) & 3) == 1 || ((slot(GPIOB) >> 6) & 3) == 2; }
    if (driven) { next_idle = 0; s1n.clear(); return; }
    while (!s1n.empty() && s1n.front().first <= now) {
        int was = s3_state; schmitt(vs + (s1n.front().second ? NOISE : -NOISE)); if (s3_state && !was) n_noise++;
        s1n.pop_front();
    }
    if (IDLE_HZ > 0) { if (!next_idle) next_idle = now + (uint64_t)(144e6 / IDLE_HZ);
        while (next_idle <= now) { next_idle += (uint64_t)(144e6 / IDLE_HZ); int was = s3_state; schmitt(vs - NOISE); schmitt(vs + NOISE); if (s3_state && !was) n_noise++; } }
}
static uint32_t bus_read(uint32_t a) {
    now += 8; usart(); s3_step(); adc_fill();
    switch (a) {
    case USART1: return cr1;
    case USART1 + 4: return cr2;
    case USART1 + 0x0C: return brr;
    case USART1 + 0x1C: return isr();
    case USART1 + 0x24: { uint32_t v = rxf.empty() ? 0 : rxf.front().v; if (!rxf.empty()) rxf.pop_front(); return v; }
    case 0x40020400u + 0x0C: return adc_run ? ABUF - (uint32_t)(((now - adc_t0) / (slot(ADC2B + 0x14) ? 60 : 44)) % ABUF) : ABUF - (uint32_t)(adc_stop_n % ABUF);
    case ADC2B + 0x00: return 1u | 4u | (awd ? 1u << 7 : 0) | (awd2 ? 1u << 8 : 0);
    case ADC2B + 0x40: { uint32_t ch = (slot(ADC2B + 0x30) >> 6) & 31; double v = ch == 4 ? (f_drv_low() ? (chip_runs() ? 0.85 : 0.48) : level(s0w, now, true)) : ch == 3 ? level(s1w, now, false) : ch == 13 ? 3.0 : ch == 17 ? s3_volt() : 0;
        int c = (int)(v / VREF * 4096); return (uint32_t)(c > 4095 ? 4095 : c < 0 ? 0 : c); }
    case ADC2B + 0x08: return a2cr;
    case ADC1B + 0x00: return 5u;
    case ADC1B + 0x08: return a1cr;
    case ADC1B + 0x40: return (uint32_t)(1.212 / VREF * 4096 + 0.5);
    case 0xE0001004u: return (uint32_t)now;
    case GPIOA + 0x10: { int l = swdio_line(); return ((uint32_t)l << 7) | ((uint32_t)l << 9); }
    case LPUART1 + 0x1C: { int n; fd_set r; timeval z = {0, 0}; FD_ZERO(&r); FD_SET(fd, &r);
        n = select(fd + 1, &r, 0, 0, &z); if (n > 0) lp_idle = 0; else if (++lp_idle > 100) usleep(500); return (n > 0 ? 1u << 5 : 0) | 1u << 7; }
    case LPUART1 + 0x24: { char c = 0; if (read(fd, &c, 1) != 1) usleep(1000); return (uint8_t)c; }
    case 0x40013008u: return 2u;
    case RCC + 0x00: return (slot(a) & ~0x02020000u) | (slot(a) & 0x01010000u) << 1;
    case RCC + 0x08: return (slot(a) & ~0xCu) | (slot(a) & 3u) << 2;
    default: return slot(a);
    }
}
static void bus_write(uint32_t a, uint32_t v) {
    now += 8; usart(); adc_fill();
    struct After { ~After() { dirty = true; s3_step(); } } after;
    switch (a) {
    case 0x4001300Cu: for (int k = 7; k >= 0; k--) { mosi = (int)((v >> k) & 1); s3_state = 0; schmitt(3.28); s3_state = 0; now += 128; } mosi = -1; break;
    case USART1: cr1 = v; if (!(v & 1)) { rxf.clear(); txq_v.clear(); txq_t.clear(); } break;
    case USART1 + 4: cr2 = v; break;
    case USART1 + 0x0C: brr = v; break;
    case USART1 + 0x18: if (v & 8) rxf.clear(); break;
    case USART1 + 0x20: if (v & 8) ore = false; if (!rxf.empty()) rxf.front().fl &= ~(v & 7); break;
    case USART1 + 0x28: if (txq_v.size() < 8) { txq_v.push_back((uint8_t)v); txq_t.push_back(now); } break;
    case RCC + 0x40: if (v >> 14 & 1) { cr1 = cr2 = 0; rxf.clear(); txq_v.clear(); txq_t.clear(); } slot(a) = v; break;
    case ADC2B + 0x08:
        if ((v & 4) && !adc_run) { adc_run = true; adc_t0 = now; adc_done = 0; }
        if ((v & 16) && adc_run) { adc_fill(); adc_run = false; adc_stop_n = (now - adc_t0) / (slot(ADC2B + 0x14) ? 60 : 44); }
        a2cr = v & ~((1u << 31) | (1u << 4) | (1u << 2)); break;
    case ADC2B + 0x00: if (v & (1u << 7)) awd = false; if (v & (1u << 8)) awd2 = false; break;
    case ADC2B + 0x20: tr1 = v; break;
    case ADC1B + 0x08: a1cr = v & ~((1u << 31) | (1u << 2) | (1u << 1)); if (v & 2) a1cr &= ~1u; break;
    case RCC + 0x2C: if (v >> 13 & 1) { adc_run = false; adc_stop_n = 0; a1cr = a2cr = 0; } slot(a) = v; break;
    case GPIOA + 0x18: {
        uint32_t od = slot(GPIOA + 0x14), was = (od >> 4) & 1;
        od = (od | (v & 0xFFFF)) & ~(v >> 16); slot(GPIOA + 0x14) = od;
        (void)was;
        break; }
    case LPUART1 + 0x28: { char c = (char)v; lp_idle = 0; if (write(fd, &c, 1) != 1) exit(0); break; }
    default: slot(a) = v;
    }
}
int main() {
    VTP = env("VTP_MV", 1450) / 1000.0; VTM = env("VTM_MV", 1150) / 1000.0; NOISE = env("NOISE_MV", 200) / 1000.0; IDLE_HZ = env("IDLE_HZ", 0); swd_mode = (int)env("START_SWD", 0); time(&t_wall);
    VREF = env("VREF_MV", 3300) / 1000.0; LAT = env("LAT_BITS", 2); SWITCH = env("SWITCH_S", 0);
    if (const char *c = getenv("CHIP_BRR")) { CBRR[0] = atol(c); const char *k = strchr(c, ','); CBRR[1] = k ? atol(k + 1) : CBRR[0]; }
    if (const char *f = getenv("FAULTS")) {
        std::string s = f; size_t p = 0;
        while (p < s.size()) { size_t q = s.find(',', p); if (q == std::string::npos) q = s.size(); std::string e = s.substr(p, q - p);
            Fault x; x.used = false; size_t c1 = e.find(':'), c2 = e.find(':', c1 + 1);
            x.k = e.substr(0, c1); x.a = atof(e.substr(c1 + 1).c_str()); x.b = c2 == std::string::npos ? 1e12 : atof(e.substr(c2 + 1).c_str());
            faults.push_back(x); p = q + 1; }
    }
    int sl; char name[64]; termios t; if (openpty(&fd, &sl, name, 0, 0)) return 1;
    tcgetattr(sl, &t); cfmakeraw(&t); tcsetattr(sl, TCSANOW, &t);
    printf("%s\n", name); fflush(stdout); alarm((unsigned)env("EMU_SECONDS", 120)); return fw_main();
}
