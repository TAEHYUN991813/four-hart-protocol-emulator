// NUCLEO-G474RE 를 PS/2 host 로 두고 칩 ps2_device.pe(키보드)가 내는 CLK 의 하강마다 TIM3 입력 capture 가 부르는 DMA 로 DAT 를 표본하고(장치→host), 명령 byte 의 비트를 DMA 로 DAT 에 내어(host→장치) 프레임·parity·ack·답을 VCP 로 답하는 플래시 실행 펌웨어
/*
 * Built by build.sh (g474_flash.ld). VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Lines (chip pins of ps2_device.pe unchanged: P0 = CLK, P1 = DAT, both open drain, both lines have the 1.5 kOhm pull-up):
 *   S0 = CLK: PA7 = TIM3_CH2 (AF2, DS12288 table 13), input only; PA9 = GPIO open drain, released except when this host
 *        inhibits the clock (request to send).
 *   S1 = DAT: PA6 = GPIO open drain, released except for the bits this host sends; its level is read in GPIOA_IDR bit 6.
 * Why not a shift register: the SCK pins of SPI1 (PA5, PB3) are on S2 and S3, which the chip cannot drive; the synchronous
 * slave mode of USART1 (CK on PA8) has frames of 7 to 9 clocks without start and stop bits (RM0440 40.5.10, Figure 579),
 * a PS/2 frame has 11 clocks. So the sampling is done by the timer: every falling edge of CLK is captured by TIM3 channel 2
 * (IC2 on TI2) and channel 1 (IC1 on TI2, the same edge, 30.4.7); CC2 asks DMA1 channel 2 to copy GPIOA_IDR, CC1 asks DMA1
 * channel 1 to copy the capture time CCR1 (prx) or to write the next word of a table into GPIOA_BSRR (ptx). DMAMUX1 requests
 * 61 = TIM3_CH1, 62 = TIM3_CH2 (13.3.2 table 91). The host reads DAT while CLK is low (frames from the device); the device
 * reads DAT while CLK is high, so a bit written right after a falling edge is in time (Chapweske, The PS/2 Mouse/Keyboard
 * Protocol, the source of docs/ps2.md).
 * Bytes of a seed: the low byte of each new xorshift32 value (x = seed at first).
 * Commands:
 *   ps                        pins and units on                                             -> P_CFG ok ccmr1= ccer= idr_clk= idr_dat=
 *   prx <ms> <n> <seed>       frames from the device for up to <ms> ms (at most 29000) or until n frames; 11 falling edges
 *                             make a frame, a pause above 110 us cuts an open one; each frame is checked: start 0, odd parity, stop
 *                             1, and its byte compared with the next byte of the seed
 *     -> P_RX frames= right= bad= first_bad= odd_len= start_err= par_err= stop_err= per_min= per_max= (us between falling edges
 *        inside a frame) gap_min= (us from the last edge of a frame to the first of the next) fnv=<FNV-1a 32 over the byte of every
 *        11-edge frame> us=
 *   ptx <n> <seed> <badpar_every> <gap_us>   n commands to the device. Command k: k % 50 == 10: EE (echo), == 20: FF (reset),
 *                             == 40: FE (resend), else the seed byte with bit 7 cleared if it is EE or above; when badpar_every
 *                             > 0 and k % badpar_every == badpar_every - 1 the parity bit is wrong. Each: inhibit (CLK low
 *                             120 us), DAT low, CLK released; the device clocks the bits in and acknowledges at the 11th clock;
 *                             then its answer frames are taken. Wanted answers (ps2_device.pe header, docs/ps2.md): wrong
 *                             parity FE; EE: EE; FF: FA then AA; FE: the last byte it sent that was not FE; else FA.
 *     -> P_TX cmds= acked= right= wrong= first_wrong= no_clock= ans_par_err= ans_frame_err= us= [W <k> <cmd> <answers>]
 *   pinh <n> <k> <seed>       n frames from the device, each inhibited at its k-th falling edge (1..10): the host holds CLK low
 *                             (PA9) between frames, arms both DMA channels, lets CLK go; at the k-th falling edge channel 1
 *                             writes PA9 low into BSRR (the device's own low phase, so no new edge), 150 us later this program
 *                             lets CLK go again. The device has to see the inhibit before its next falling edge, stop, and send
 *                             the same byte again whole (Chapweske: "if the host pulls the clock low before the 11th clock, the
 *                             device must abort and retransmit"). Each: the k samples must be the first k bits of the frame of
 *                             the next seed byte, the next 11 that frame, right
 *                             The first frame may come up to 10 s after the command (the board feeds the chip later)
 *     -> P_INH n= k= right= partial_bad= full_bad= no_edges= first_wrong= us=
 *   poff                      units off, pins analog                                        -> P_OFF ok
 * A command that fails answers "... fail <why>". Every wait has a limit.
 */
#include "common.h"

#define RCC_AHB1ENR REG(RCC + 0x48)
#define G_BSRR(p)   REG((p) + 0x18)
/* DMA1 channels 1 and 2 (RM0440 12.6.3 to 12.6.6), DMAMUX1 channels 0 and 1 (13.6.1) */
#define DMA1        0x40020000u
#define D_CCR(c)    REG(DMA1 + 0x08 + 20u * ((c) - 1u))
#define D_CNDTR(c)  REG(DMA1 + 0x0C + 20u * ((c) - 1u))
#define D_CPAR(c)   REG(DMA1 + 0x10 + 20u * ((c) - 1u))
#define D_CMAR(c)   REG(DMA1 + 0x14 + 20u * ((c) - 1u))
#define DMAMUX_C0CR REG(0x40020800u + 0x00)
#define DMAMUX_C1CR REG(0x40020800u + 0x04)
/* 12.6.3: EN 0, DIR 4 (1: memory to peripheral), CIRC 5, MINC 7, PSIZE 9:8, MSIZE 11:10 (01 16 bit, 10 32 bit), PL 13:12 */
#define CCR_EN      1u
#define CCR_DIR     (1u << 4)
#define CCR_CIRC    (1u << 5)
#define CCR_MINC    (1u << 7)
#define CCR_16      ((1u << 8) | (1u << 10))
#define CCR_32      ((2u << 8) | (2u << 10))
#define CCR_PLHI    (2u << 12)
/* TIM3 (30.5) */
#define TIM3        0x40000400u
#define T_CR1       REG(TIM3 + 0x00)
#define T_DIER      REG(TIM3 + 0x0C)
#define T_SR        REG(TIM3 + 0x10)
#define T_CCMR1     REG(TIM3 + 0x18)
#define T_CCER      REG(TIM3 + 0x20)
#define T_CNT       REG(TIM3 + 0x24)
#define T_PSC       REG(TIM3 + 0x28)
#define T_ARR       REG(TIM3 + 0x2C)
#define T_CCR1      REG(TIM3 + 0x34)
#define T_CCR2      REG(TIM3 + 0x38)
#define DAT_REL     (1u << 6)
#define DAT_LOW     (1u << 22)
#define NBUF        1024u

static int on;
static uint32_t gx;
static volatile uint16_t dbuf[NBUF], tbuf[NBUF];
static uint32_t tab[33];

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static uint32_t nextb(void) { gx ^= gx << 13; gx ^= gx >> 17; gx ^= gx << 5; return gx & 0xFFu; }
static uint32_t odd_parity(uint32_t v) { v ^= v >> 4; v ^= v >> 2; v ^= v >> 1; return (~v) & 1u; }

static void units_stop(void)
{
    T_DIER = 0;
    D_CCR(1) = 0; D_CCR(2) = 0;
}

static void all_off(void)
{
    units_stop();
    T_CR1 = 0; T_CCER = 0;
    bus_pins_detach();
    on = 0;
}

static int ps_cfg(void)
{
    all_off();
    /* DMA1EN bit 0, DMAMUX1EN bit 2 (7.4.14); TIM3EN bit 1 (7.4.17) */
    RCC_AHB1ENR |= (1u << 0) | (1u << 2); (void)RCC_AHB1ENR;
    RCC_APB1ENR1 |= 1u << 1; (void)RCC_APB1ENR1;
    DMAMUX_C0CR = 61u;
    DMAMUX_C1CR = 62u;
    /* TIM3 counts us (PSC 143 at 144 MHz). CCMR1 (30.5.7): CC1S = 10 (IC1 on TI2), IC1F = 0011; CC2S = 01 (IC2 on TI2), IC2F =
       0011 (8 samples of the kernel clock, 56 ns). CCER (30.5.11): CC1E, CC1P (falling); CC2E, CC2P (falling). */
    T_CR1 = 0; T_PSC = 143u; T_ARR = 0xFFFFu;
    T_CCMR1 = 2u | (3u << 4) | (1u << 8) | (3u << 12);
    T_CCER = 1u | (1u << 1) | (1u << 4) | (1u << 5);
    T_CR1 = 1u;
    /* PA9 and PA6: open drain outputs, released (9.4.1, 9.4.2, 9.4.7), no pull; PA7 AF2 input, no pull */
    G_BSRR(GPIOA) = (1u << 9) | (1u << 6);
    pin_pull(GPIOA, 9, 0); pin_od(GPIOA, 9, 1); pin_mode(GPIOA, 9, 1);
    pin_pull(GPIOA, 6, 0); pin_od(GPIOA, 6, 1); pin_mode(GPIOA, 6, 1);
    pin_pull(GPIOA, 7, 0); pin_af(GPIOA, 7, 2); pin_mode(GPIOA, 7, 2);
    uint32_t t = cyc(); while (cyc() - t < US_CYC(20)) { }
    on = 1;
    return 1;
}

/* channel c: n transfers between the peripheral register at par and memory at mar (12.6.3: CPAR, CMAR, CNDTR written with EN 0) */
static void dma_arm(uint32_t c, uint32_t par, uint32_t mar, uint32_t n, uint32_t ccr)
{
    D_CCR(c) = 0;
    D_CPAR(c) = par; D_CMAR(c) = mar; D_CNDTR(c) = n;
    D_CCR(c) = ccr | CCR_EN;
}

/* the requests of both channels on (30.5.4: CC1DE bit 9, CC2DE bit 10), captures left over read away first */
static void req_on(void)
{
    (void)T_CCR1; (void)T_CCR2; T_SR = 0;
    T_DIER = (1u << 9) | (1u << 10);
}

static void prx(uint32_t ms, uint32_t n, uint32_t seed)
{
    uint32_t frames = 0, right = 0, bad = 0, first_bad = 0xFFFFFFFFu, odd_len = 0, start_err = 0, par_err = 0, stop_err = 0;
    uint32_t per_min = 0xFFFFu, per_max = 0, gap_min = 0xFFFFu, i = 0, k = 0, bits = 0, t_prev = 0, have = 0;
    uint32_t t0 = cyc(), t_edge = cyc(), fnv = 2166136261u;
    gx = seed;
    units_stop();
    dma_arm(1, TIM3 + 0x34, (uint32_t)tbuf, NBUF, CCR_CIRC | CCR_MINC | CCR_16 | CCR_PLHI);
    dma_arm(2, GPIOA + 0x10, (uint32_t)dbuf, NBUF, CCR_CIRC | CCR_MINC | CCR_16 | CCR_PLHI);
    req_on();
    if (ms > 29000u) ms = 29000u;
    for (;;) {
        uint32_t w1 = NBUF - D_CNDTR(1), w2 = NBUF - D_CNDTR(2), w = w1 < w2 ? w1 : w2;
        if (i != w) {
            uint32_t t = tbuf[i], d = (dbuf[i] >> 6) & 1u, dt = (t - t_prev) & 0xFFFFu;
            i = (i + 1u) % NBUF;
            t_edge = cyc();
            /* inside a frame the edges are 80 us apart, between frames at least 140 us (ps2_device.pe: Q after the 11th edge,
               IDLE, Q): more than 110 us with a frame open means it was cut */
            if (have && k && dt > 110u) { odd_len++; frames++; k = 0; bits = 0; }
            if (have && k) { if (dt < per_min) per_min = dt; if (dt > per_max) per_max = dt; }
            if (have && !k && dt < gap_min) gap_min = dt;
            bits |= d << k;
            k++; t_prev = t; have = 1;
            if (k == 11) {
                uint32_t v = (bits >> 1) & 0xFFu, ok = 1;
                fnv = (fnv ^ v) * 16777619u;
                if (bits & 1u) { start_err++; ok = 0; }
                if (((bits >> 9) & 1u) != odd_parity(v)) { par_err++; ok = 0; }
                if (!((bits >> 10) & 1u)) { stop_err++; ok = 0; }
                if (ok && v == nextb()) right++; else { bad++; if (first_bad == 0xFFFFFFFFu) first_bad = frames; }
                frames++;
                k = 0; bits = 0;
            }
            continue;
        }
        /* no edge for 300 us with a frame open: it was cut; the next edge starts a frame whatever its time (16-bit us wrap) */
        if (cyc() - t_edge > US_CYC(300)) {
            if (k) { odd_len++; frames++; k = 0; bits = 0; }
            have = 0;
        }
        if (frames >= n || cyc() - t0 > US_CYC(ms * 1000u)) break;
    }
    units_stop();
    kv("P_RX frames=", frames); kv(" right=", right); kv(" bad=", bad); puts_(" first_bad="); if (first_bad == 0xFFFFFFFFu) puts_("-1"); else putu(first_bad);
    kv(" odd_len=", odd_len); kv(" start_err=", start_err); kv(" par_err=", par_err); kv(" stop_err=", stop_err);
    kv(" per_min=", per_min == 0xFFFFu ? 0 : per_min); kv(" per_max=", per_max); kv(" gap_min=", gap_min == 0xFFFFu ? 0 : gap_min);
    puts_(" fnv=0x"); puthex(fnv, 8); kv(" us=", (cyc() - t0) / (SYSCLK_HZ / 1000000u)); endl();
}

/* the byte of an answer frame (11 samples from s), or 0x100 | why when the frame is not right */
static uint32_t frame_at(const volatile uint16_t *s, uint32_t *perr, uint32_t *ferr)
{
    uint32_t b = 0;
    for (uint32_t j = 0; j < 11; j++) b |= ((s[j] >> 6) & 1u) << j;
    uint32_t v = (b >> 1) & 0xFFu;
    if ((b & 1u) || !((b >> 10) & 1u)) { (*ferr)++; return 0x100u | v; }
    if (((b >> 9) & 1u) != odd_parity(v)) { (*perr)++; return 0x200u | v; }
    return v;
}

static void ptx(uint32_t n, uint32_t seed, uint32_t badpar, uint32_t gap_us)
{
    uint32_t acked = 0, right = 0, wrong = 0, first_wrong = 0xFFFFFFFFu, no_clock = 0, perr = 0, ferr = 0, last = 0xAAu, nw = 0;
    uint32_t t0 = cyc(), k;
    uint32_t wk[4], wc[4], wa[4], wb[4];
    gx = seed;
    for (k = 0; k < n; k++) {
        uint32_t v = nextb();
        if (v >= 0xEEu) v &= 0x7Fu;
        if (k % 50u == 10u) v = 0xEEu; else if (k % 50u == 20u) v = 0xFFu; else if (k % 50u == 40u) v = 0xFEu;
        uint32_t p = odd_parity(v), bp = badpar && k % badpar == badpar - 1u;
        if (bp) p ^= 1u;
        /* wanted answers */
        uint32_t want1 = bp ? 0xFEu : v == 0xEEu ? 0xEEu : v == 0xFEu ? last : 0xFAu, want2 = (!bp && v == 0xFFu) ? 0xAAu : 0x100u;
        /* table: falling edges 1..8 data, 9 parity, 10 stop (released), then released for the ack edge and the answers */
        for (uint32_t j = 0; j < 33; j++) tab[j] = DAT_REL;
        for (uint32_t j = 0; j < 8; j++) tab[j] = ((v >> j) & 1u) ? DAT_REL : DAT_LOW;
        tab[8] = p ? DAT_REL : DAT_LOW;
        units_stop();
        dma_arm(1, GPIOA + 0x18, (uint32_t)tab, 33, CCR_DIR | CCR_MINC | CCR_32 | CCR_PLHI);
        dma_arm(2, GPIOA + 0x10, (uint32_t)dbuf, 33, CCR_MINC | CCR_16 | CCR_PLHI);
        /* request to send: CLK low 120 us, DAT low (start bit), CLK released */
        G_BSRR(GPIOA) = 1u << 25;
        uint32_t t = cyc(); while (cyc() - t < US_CYC(120)) { }
        G_BSRR(GPIOA) = DAT_LOW;
        t = cyc(); while (cyc() - t < US_CYC(10)) { }
        req_on();
        G_BSRR(GPIOA) = 1u << 9;
        uint32_t edges_want = want2 == 0x100u ? 22u : 33u;
        t = cyc();
        while (33u - D_CNDTR(2) < edges_want && cyc() - t < US_CYC(20000)) { }
        uint32_t e = 33u - D_CNDTR(2);
        units_stop();
        G_BSRR(GPIOA) = DAT_REL;
        uint32_t a1 = 0x400u, a2 = 0x100u;
        if (e < 11u) no_clock++;
        else {
            if (!((dbuf[10] >> 6) & 1u)) acked++;
            if (e >= 22u) a1 = frame_at(&dbuf[11], &perr, &ferr);
            if (e >= 33u) a2 = frame_at(&dbuf[22], &perr, &ferr);
        }
        int ok = e >= 11u && !((dbuf[10] >> 6) & 1u) && a1 == want1 && (want2 == 0x100u || a2 == want2);
        if (ok) right++;
        else {
            wrong++;
            if (first_wrong == 0xFFFFFFFFu) first_wrong = k;
            if (nw < 4) { wk[nw] = k; wc[nw] = v | (bp << 8); wa[nw] = a1; wb[nw] = a2; nw++; }
        }
        /* the device's last byte sent (not FE): its answers */
        if (a1 < 0x100u && a1 != 0xFEu) last = a1;
        if (want2 != 0x100u && a2 < 0x100u) last = a2;
        t = cyc(); while (cyc() - t < US_CYC(gap_us)) { }
    }
    kv("P_TX cmds=", n); kv(" acked=", acked); kv(" right=", right); kv(" wrong=", wrong);
    puts_(" first_wrong="); if (first_wrong == 0xFFFFFFFFu) puts_("-1"); else putu(first_wrong);
    kv(" no_clock=", no_clock); kv(" ans_par_err=", perr); kv(" ans_frame_err=", ferr); kv(" us=", (cyc() - t0) / (SYSCLK_HZ / 1000000u));
    for (uint32_t j = 0; j < nw; j++) { kv(" W ", wk[j]); puts_(" "); puthex(wc[j], 3); puts_(" "); puthex(wa[j], 3); puts_(" "); puthex(wb[j], 3); }
    endl();
}

static void pinh(uint32_t n, uint32_t k, uint32_t seed)
{
    uint32_t right = 0, partial_bad = 0, full_bad = 0, no_edges = 0, first_wrong = 0xFFFFFFFFu, t0 = cyc(), perr = 0, ferr = 0;
    gx = seed;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t v = nextb(), want = 0 | v << 1 | odd_parity(v) << 9 | 1u << 10;
        /* inhibit while the channels are set up: the device cannot start a frame */
        G_BSRR(GPIOA) = 1u << 25;
        units_stop();
        for (uint32_t j = 0; j < k + 11u; j++) tab[j] = 0;
        tab[k - 1u] = 1u << 25;
        dma_arm(1, GPIOA + 0x18, (uint32_t)tab, k + 11u, CCR_DIR | CCR_MINC | CCR_32 | CCR_PLHI);
        dma_arm(2, GPIOA + 0x10, (uint32_t)dbuf, k + 11u, CCR_MINC | CCR_16 | CCR_PLHI);
        uint32_t t = cyc(); while (cyc() - t < US_CYC(110)) { }
        req_on();
        G_BSRR(GPIOA) = 1u << 9;
        t = cyc();
        /* the first frame may wait for the board to feed the chip (up to 10 s), the others 30 ms */
        while (k + 11u - D_CNDTR(2) < k && cyc() - t < US_CYC(i ? 30000u : 10000000u)) { }
        int ok = k + 11u - D_CNDTR(2) >= k;
        t = cyc(); while (cyc() - t < US_CYC(150)) { }
        G_BSRR(GPIOA) = 1u << 9;
        t = cyc();
        while (ok && D_CNDTR(2) && cyc() - t < US_CYC(30000)) { }
        uint32_t e = k + 11u - D_CNDTR(2);
        units_stop();
        int good = 0;
        if (e != k + 11u) no_edges++;
        else {
            uint32_t p = 0;
            for (uint32_t j = 0; j < k; j++) p |= ((dbuf[j] >> 6) & 1u) << j;
            int pok = p == (want & ((1u << k) - 1u));
            uint32_t a = frame_at(&dbuf[k], &perr, &ferr);
            if (!pok) partial_bad++;
            if (a != v) full_bad++;
            good = pok && a == v;
        }
        if (good) right++; else if (first_wrong == 0xFFFFFFFFu) first_wrong = i;
    }
    kv("P_INH n=", n); kv(" k=", k); kv(" right=", right); kv(" partial_bad=", partial_bad); kv(" full_bad=", full_bad); kv(" no_edges=", no_edges);
    puts_(" first_wrong="); if (first_wrong == 0xFFFFFFFFu) puts_("-1"); else putu(first_wrong);
    kv(" us=", (cyc() - t0) / (SYSCLK_HZ / 1000000u)); endl();
}

int main(void)
{
    sys_init();
    all_off();
    puts_("P_INIT ok ps2 host: clk pa7 (tim3_ch2) and pa9, dat pa6, ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[4];
        if (word_is(l, "ps")) {
            int ok = ps_cfg();
            puts_(ok ? "P_CFG ok" : "P_CFG fail"); puts_(" ccmr1=0x"); puthex(T_CCMR1, 4); puts_(" ccer=0x"); puthex(T_CCER, 4);
            kv(" idr_clk=", (G_IDR(GPIOA) >> 7) & 1u); kv(" idr_dat=", (G_IDR(GPIOA) >> 6) & 1u); endl();
        } else if (word_is(l, "prx")) {
            if (!on) { puts_("P_RX fail no ps command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 10) || !parse_u(&a, &v[2], 16)) { puts_("P_RX fail usage: prx <ms> <n> <seed hex>"); endl(); continue; }
            prx(v[0], v[1], v[2]);
        } else if (word_is(l, "ptx")) {
            if (!on) { puts_("P_TX fail no ps command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || !parse_u(&a, &v[2], 10) || !parse_u(&a, &v[3], 10)) {
                puts_("P_TX fail usage: ptx <n> <seed hex> <badpar_every> <gap_us>"); endl(); continue;
            }
            ptx(v[0], v[1], v[2], v[3] > 1000000u ? 1000000u : v[3]);
        } else if (word_is(l, "pinh")) {
            if (!on) { puts_("P_INH fail no ps command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 10) || !parse_u(&a, &v[2], 16) || v[1] < 1u || v[1] > 10u) { puts_("P_INH fail usage: pinh <n> <k 1..10> <seed hex>"); endl(); continue; }
            pinh(v[0], v[1], v[2]);
        } else if (word_is(l, "poff")) {
            all_off(); puts_("P_OFF ok"); endl();
        } else { puts_("P_ERR unknown command"); endl(); }
    }
}
