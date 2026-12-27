// g474_spic_unit.c 와 같게 SPI 전송을 받고 답을 내면서, 틀린 전송의 받은 바이트와 S0(PA7, ADC2_IN4) 전압을 기록해 ydiag 로 내는 진단용 플래시 펌웨어
/*
 * Diagnostic copy of g474_spic_unit.c (registered 2026-12-26). Added, nothing else changed: ADC2 with DMA2 channel 1 measures S0
 * on PA7 all the time, and a log of every transfer with a wrong byte (see "Diagnostic log" below). Command added: ydiag.
 * Built by build_diag.sh (g474_flash.ld). VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Pins (DS12288 table 13, AF7): PA8 = USART1_CK (S1, the chip's SCK), PA9 = USART1_TX pin used as RX with SWAP = 1 (S0, the chip's
 * MOSI). PA10 (the RX pin, TX after the swap) stays analog: it shares S1 with the clock. Every other pin of S0..S3 stays analog.
 * USART1 in synchronous slave mode (RM0440 40.5.14 "Slave mode"): SLVEN = 1, DIS_NSS = 1 (no NSS pin), receiver only, 8 data
 * bits, MSBFIRST, CPOL/CPHA = the SPI mode, FIFO on. Kernel clock PCLK2 = 144 MHz (more than 3 x CK, 40.5.14 note).
 * Without NSS the bit counter is only restarted by UE = 0 / UE = 1 while the clock is idle (40.5.14: enable "between frames while
 * the clock is stable"). The program does that before the first transfer, after every full transfer and after a broken one.
 * Transfer layout (spic_board.py): n bytes, byte 0 = k (the board's transfer number, low byte), bytes 1..n-1 = xorshift32 low bytes
 * of (seed + k). So any transfer can be checked alone, also when the G474 missed earlier ones.
 * MISO (optional, `miso` = 1): not a hardware SPI slave but our own bit engine. PA6 (also on S1) is TIM3_CH1 (AF2) in input
 * capture on the SCK edge at which the slave changes its data (CPHA 0: trailing edge, CPHA 1: leading edge); each capture is
 * a DMA request (DMAMUX1 channel 0, request 61 = TIM3_CH1, RM0440 13.3.2) that makes DMA1 channel 1 write the next word of a
 * table to GPIOA_BSRR, which sets or resets PA5 (S2, push-pull output). The MISO bytes are the same in every transfer: the
 * xorshift32 low bytes of (seed ^ 0xA5A5A5A5), MSB first. CPHA 0: the first bit is put on PA5 when the receiver is restarted.
 * Commands:
 *   yserve <mode 0..3> <n 2..64> <seed hex> <max_ms> <quiet_ms> [miso 0|1]
 *        -> Y_SERVE ms= xfers= partial= rx_bytes= rx_bad= first_bad= ore= ne= fe= idle_to= last_k= miso= dma_left_max= pause_max_us=
 *   ystat -> Y_STAT cr1=0x.. cr2=0x.. isr=0x.. ck=        yoff -> USART1 reset, pins analog, Y_OFF ok
 *   ydiag -> Y_DIAG ... (the log of the last yserve, one line; format below)
 * Every wait has a limit.
 *
 * Diagnostic log. ADC2 (RM0440 21): clock HCLK / 4 = 36 MHz (CKMODE = 11, 21.8.2), 8-bit (RES = 10, 21.4.22), sampling time 6.5
 * cycles (SMP4 = 001, 21.7.6): 6.5 + 8.5 = 15 cycles a sample, 2.4 MS/s, one sample every 60 core clocks. Continuous mode (CONT,
 * 21.4.14), DMA circular (DMACFG = 1, 21.4.26), OVRMOD = 1. DMA2 channel 1 (DMAMUX1 channel 8, request 36 = ADC2, 13.3.2 table 93)
 * writes the low byte of ADC_DR (PSIZE 16, MSIZE 8, 12.4.6 table 89) into a ring of ABUF bytes. DMA2 and not DMA1: DMA1 channel 1
 * carries the MISO bits and stays alone in its controller (12.4.4: one transfer at a time per controller).
 * Per transfer: the ring position is read at the first byte (a_first) and at the last one (a_end). After the receiver restart
 * (the clock rested 2 ms, the next transfer is 20 ms away) the window [a_first - pre, a_end + 8] is read: pre = one byte time + 8
 * samples. Kept: its maximum, its samples between mid_lo and mid_hi (codes of 1.0 V and 2.4 V: VIL 0.3 VDD = 0.99 V, VIH
 * 0.7 VDD = 2.31 V, DS12288 table 54), and three histograms over all transfers. Transfer with a wrong byte (rx_bad counted in it):
 * transfer number (0 = first full transfer of this yserve), ms, the n bytes as received, DMA1_CNDTR1 after the last byte, the
 * window's maximum and mid count (NREC records, then only counted), and the window samples (NDUMP transfers, DUMP_LEN samples).
 * VREF+ (NUCLEO JP8: VREF 2.5 V or 3.25 V, or VDD; UM2505 7.6.3) is measured once at yserve with VREFINT on ADC1; the mid band
 * codes follow from it (3.3 V assumed when that measurement failed: vref_mv=0).
 * The first good transfer's window is kept too (dump slot 0), as a reference.
 * Y_DIAG mode= n= seed= xfers= bad_xfers= bad_bytes= recs= lost= adc= adc_ovr= adc_n= adc_skip= proc_max_us= sps=2400000
 *   vref_mv= vrefint= mid_lo= mid_hi= hs=<16 counts: samples by code / 16> hmax=<16: transfer maximum by code / 16> hmid=<9: mid count 0, 1, 2,
 *   3-4, 5-8, 9-16, 17-32, 33-64, 65 or more> then R=<xfer>,<ms>,<cndtr>,<max>,<mid>,<dump slot or ->,<hex bytes> per record
 *   and W=<slot>,<xfer>,<pre>,<len>,<hex samples> per dump. max and mid are - when the window was not measured.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
/* USART1 (RM0440 2.2.2: 0x4001 3800; registers 40.8.1 to 40.8.12) */
#define USART1   0x40013800u
#define U_CR1    REG(USART1 + 0x00)
#define U_CR2    REG(USART1 + 0x04)
#define U_CR3    REG(USART1 + 0x08)
#define U_BRR    REG(USART1 + 0x0C)
#define U_ISR    REG(USART1 + 0x1C)
#define U_ICR    REG(USART1 + 0x20)
#define U_RDR    REG(USART1 + 0x24)
/* CR1 (40.8.1): UE 0, RE 2, FIFOEN 29; M1:M0 = 00: 8 data bits */
#define CR1_UE     (1u << 0)
#define CR1_RE     (1u << 2)
#define CR1_FIFOEN (1u << 29)
/* CR2 (40.8.3): SLVEN 0, DIS_NSS 3, CPHA 9, CPOL 10, SWAP 15, MSBFIRST 19 */
#define CR2_SLVEN   (1u << 0)
#define CR2_DISNSS  (1u << 3)
#define CR2_CPHA    (1u << 9)
#define CR2_CPOL    (1u << 10)
#define CR2_SWAP    (1u << 15)
#define CR2_MSB     (1u << 19)
/* ISR (40.8.9): FE 1, NE 2, ORE 3, RXFNE 5 */
#define ISR_FE     (1u << 1)
#define ISR_NE     (1u << 2)
#define ISR_ORE    (1u << 3)
#define ISR_RXFNE  (1u << 5)
/* ICR (40.8.11): PECF 0, FECF 1, NECF 2, ORECF 3, UDRCF 13 */
#define ICR_ERR    ((1u << 0) | (1u << 1) | (1u << 2) | (1u << 3) | (1u << 13))

/* DMA1 channel 1, DMAMUX1 channel 0 (RM0440 12.6.3 to 12.6.6, 13.6.1), TIM3 (30.5) */
#define DMA1_CCR1   REG(0x40020000u + 0x08)
#define DMA1_CNDTR1 REG(0x40020000u + 0x0C)
#define DMA1_CPAR1  REG(0x40020000u + 0x10)
#define DMA1_CMAR1  REG(0x40020000u + 0x14)
#define DMAMUX_C0CR REG(0x40020800u + 0x00)
#define RCC_AHB1ENR REG(RCC + 0x48)
#define TIM3        0x40000400u
#define T_CR1       REG(TIM3 + 0x00)
#define T_DIER      REG(TIM3 + 0x0C)
#define T_CCMR1     REG(TIM3 + 0x18)
#define T_CCER      REG(TIM3 + 0x20)
#define T_PSC       REG(TIM3 + 0x28)
#define T_ARR       REG(TIM3 + 0x2C)
#define T_CCR1      REG(TIM3 + 0x34)
#define G_BSRR(p)   REG((p) + 0x18)

/* Diagnostic log: ADC2 (2.2.2: ADC1/ADC2 at 0x5000 0000; table 180: ADC2 at 0x100, common registers at 0x300; 21.7, 21.8.2),
   RCC_AHB2RSTR (7.4.9), DMA2 channel 1 (0x4002 0400, 12.6.3 to 12.6.6), DMAMUX1 channel 8 (13.6.1: 0x04 * 8) */
#define ADC2B        0x50000100u
#define A_ISR        REG(ADC2B + 0x00)
#define A_CR         REG(ADC2B + 0x08)
#define A_CFGR       REG(ADC2B + 0x0C)
#define A_SMPR1      REG(ADC2B + 0x14)
#define A_SQR1       REG(ADC2B + 0x30)
#define ADC12_CCR    REG(0x50000308u)
/* ADC1 only measures VREFINT once (ADC1 channel 18: 11.3.8 table 71; 21.4.33) */
#define ADC1B        0x50000000u
#define VREFINT_CAL  (*(volatile uint16_t *)0x1FFF75AAu)
#define RCC_AHB2RSTR REG(RCC + 0x2C)
#define DMA2_CCR1    REG(0x40020400u + 0x08)
#define DMA2_CNDTR1  REG(0x40020400u + 0x0C)
#define DMA2_CPAR1   REG(0x40020400u + 0x10)
#define DMA2_CMAR1   REG(0x40020400u + 0x14)
#define DMAMUX_C8CR  REG(0x40020800u + 0x20)
/* ring of samples (13.6 ms at 2.4 MS/s), core clocks a sample, longest window read, records, dumps */
#define ABUF     32768u
#define AMASK    (ABUF - 1u)
#define ACYC     60u
#define WIN_MAX  8192u
#define NREC     64u
#define NDUMP    16u
#define DUMP_LEN 640u

struct drec { uint32_t xfer, ms, cnd; uint16_t mid; uint8_t mx, slot; uint8_t b[64]; };
static volatile uint8_t abuf[ABUF];
static uint8_t rxb[64], dump[NDUMP + 1][DUMP_LEN];
static struct drec recs[NREC];
static uint32_t dx[NDUMP + 1], dpre[NDUMP + 1], dlen[NDUMP + 1], hs[16], hmax[16], hmid[9];
static uint32_t mid_lo, mid_hi, vref_mv, vint, adc_on, adc_ok, adc_ovr, a_first, a_end, t_end, t_cnd, tbad;
static uint32_t d_mode, d_n, d_seed, d_xfers, nrec, nlost, nbadx, nbadb, ndump, adc_n, adc_skip, proc_max;

/* the clock must have stayed at its idle level this long before UE = 1 (the board leaves 20 ms between transfers) */
#define IDLE_US     2000u
/* A broken transfer: no byte for this long although every clock of the transfer has come (the answer table is used up). */
#define PARTIAL_US  12000u
/* While clocks are still missing, wait this long: the chip pauses when Linux on the board pauses between two writes of one
   transfer (3 to 5 ms three times in 4000 transfers, 2026-12-26; pause_max_us tells the longest pause). */
#define STALL_US    500000u

static uint32_t cr2_cfg, ms, quiet, t_last, on, miso_on, nbits;
/* one BSRR word per MISO bit: set PA5 (bit 5) or reset it (bit 21); after the last one the first again (CPHA 0, see miso_arm) */
static uint32_t mtab[64 * 8 + 1];

static uint32_t xs(uint32_t *x) { uint32_t v = *x; v ^= v << 13; v ^= v >> 17; v ^= v << 5; *x = v; return v; }
static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v, int d) { puts_(k); puthex(v, d); }
static uint32_t ck(void) { return (G_IDR(GPIOA) >> 8) & 1u; }

static void tick(void)
{
    if (cyc() - t_last >= US_CYC(1000)) { t_last += US_CYC(1000); ms++; quiet++; }
}

/* Diagnostic log: wait until (reg & mask) == want, at most us microseconds; 1 when it came */
static int wait_bits(uint32_t addr, uint32_t mask, uint32_t want, uint32_t us)
{
    uint32_t t0 = cyc();
    while (cyc() - t0 < US_CYC(us)) if ((REG(addr) & mask) == want) return 1;
    return 0;
}
static void spin_us(uint32_t us) { uint32_t t0 = cyc(); while (cyc() - t0 < US_CYC(us)) { } }
/* ring position of the next sample DMA2 writes (12.6.4: CNDTR counts down, reloaded at 0 in circular mode) */
static uint32_t adc_pos(void) { return (ABUF - DMA2_CNDTR1) & AMASK; }

/* Diagnostic log: ADC2 on PA7 (ADC2_IN4, a fast channel: DS12288 table 13 and table 67 note 3), continuous, into the ring.
   PA7 itself is not touched: bus_pins_detach keeps it analog without a pull (9.3.12). Steps: 21.4.6 (DEEPPWD = 0, ADVREGEN = 1,
   20 us, DS12288 table 66 tADCVREG_STUP), 21.4.8 (ADCAL single-ended), 21.4.9 (ADEN, ADRDY; ADEN not within 4 ADC clocks of the
   end of ADCAL), 21.7.4 (CFGR with ADSTART = 0), DMA set up before ADSTART (21.4.26). adc_on stays 0 when a step does not end. */
static void adc_start(void)
{
    /* DMA2EN bit 1, DMAMUX1EN bit 2 (7.4.14); ADC12EN bit 13 (7.4.15) */
    RCC_AHB1ENR |= (1u << 1) | (1u << 2); (void)RCC_AHB1ENR;
    RCC_AHB2ENR |= 1u << 13; (void)RCC_AHB2ENR;
    /* CKMODE = 11: adc_hclk / 4 = 36 MHz, below 60 MHz (DS12288 table 66, one ADC); written while the ADC is off */
    ADC12_CCR = (3u << 16) | (1u << 22);
    A_CR &= ~(1u << 29);
    A_CR |= 1u << 28;
    REG(ADC1B + 0x08) &= ~(1u << 29);
    REG(ADC1B + 0x08) |= 1u << 28;
    spin_us(30);
    A_CR |= 1u << 31;
    if (!wait_bits(ADC2B + 0x08u, 1u << 31, 0, 200)) return;
    REG(ADC1B + 0x08) |= 1u << 31;
    if (!wait_bits(ADC1B + 0x08u, 1u << 31, 0, 200)) return;
    spin_us(1);
    /* VREF+ = 3.0 V x VREFINT_CAL / VREFINT_DATA (21.4.33; DS12288 table 6: VREFINT_CAL at 0x1FFF 75AA, 12 bit, VREF+ = 3.0 V).
       ADC1: 12 bit single conversion (CFGR reset value), SMP18 = 110: 247.5 cycles = 6.9 us (tS_vrefint 4 us, DS12288 table 20),
       after tstart_vrefint 12 us (VREFEN set above). EOC (21.7.1 bit 2), then ADDIS. */
    REG(ADC1B + 0x00) = 1u;
    REG(ADC1B + 0x08) |= 1u;
    if (wait_bits(ADC1B + 0x00u, 1u, 1u, 200)) {
        REG(ADC1B + 0x18) = 6u << 24;
        REG(ADC1B + 0x30) = 18u << 6;
        spin_us(12);
        REG(ADC1B + 0x00) = 1u << 2;
        REG(ADC1B + 0x08) |= 1u << 2;
        if (wait_bits(ADC1B + 0x00u, 1u << 2, 1u << 2, 100)) vint = REG(ADC1B + 0x40) & 0xFFFu;
        REG(ADC1B + 0x08) |= 1u << 1;
        (void)wait_bits(ADC1B + 0x08u, 1u, 0, 200);
    }
    vref_mv = vint ? 3000u * VREFINT_CAL / vint : 0;
    /* the mid band in 8-bit codes of VREF+ (3.3 V when VREFINT gave nothing): 1.0 V and 2.4 V */
    { uint32_t vr = (vref_mv >= 1800u && vref_mv <= 3600u) ? vref_mv : 3300u;
      mid_lo = (1000u * 256u + vr / 2u) / vr; mid_hi = 2400u * 256u / vr; if (mid_hi > 255u) mid_hi = 255u; }
    A_ISR = 1u;
    A_CR |= 1u;
    if (!wait_bits(ADC2B + 0x00u, 1u, 1u, 200)) return;
    /* JQDIS (reset value), CONT 13, OVRMOD 12, RES 4:3 = 10 (8 bit), DMACFG 1, DMAEN 0; ALIGN 0 (right) */
    A_CFGR = (1u << 31) | (1u << 13) | (1u << 12) | (2u << 3) | (1u << 1) | 1u;
    /* SMP4 = 001: 6.5 cycles; SQR1: L = 0 (one conversion), SQ1 = 4 */
    A_SMPR1 = 1u << 12;
    A_SQR1 = 4u << 6;
    DMAMUX_C8CR = 36u;
    DMA2_CCR1 = 0;
    DMA2_CPAR1 = ADC2B + 0x40u;
    DMA2_CMAR1 = (uint32_t)abuf;
    DMA2_CNDTR1 = ABUF;
    /* PL low, MSIZE 8 (00), PSIZE 16 (01), MINC, CIRC, DIR 0 (peripheral to memory), EN (12.6.3) */
    DMA2_CCR1 = (1u << 8) | (1u << 7) | (1u << 5) | 1u;
    A_ISR = 1u << 4;
    A_CR |= 1u << 2;
    adc_on = 1; adc_ok = 1;
}

/* ADSTP and its end (21.4.17), DMA2 channel 1 off, ADC1/2 reset (ADC12RST, 7.4.9: back to Deep-power-down) */
static void adc_stop(void)
{
    if (A_CR & (1u << 2)) { A_CR |= 1u << 4; (void)wait_bits(ADC2B + 0x08u, 1u << 4, 0, 200); }
    DMA2_CCR1 = 0;
    DMAMUX_C8CR = 0;
    RCC_AHB2RSTR |= 1u << 13; RCC_AHB2RSTR &= ~(1u << 13);
    adc_on = 0;
}

/* Diagnostic log of one full transfer (called after the receiver restart): idx = its number, bad = wrong bytes in it */
static void diag_xfer(uint32_t n, uint32_t idx, uint32_t bad)
{
    uint32_t t0 = cyc(), span, pre, len, p, mx = 0, mid = 0, i, b = 0, slot = 0xFFu;
    struct drec *r = 0;
    if (bad) {
        nbadx++; nbadb += bad;
        if (nrec < NREC) {
            r = &recs[nrec++];
            r->xfer = idx; r->ms = ms; r->cnd = t_cnd; r->mid = 0xFFFFu; r->mx = 0; r->slot = 0xFFu;
            for (i = 0; i < n; i++) r->b[i] = rxb[i];
        } else nlost++;
    }
    if (!adc_on) return;
    span = (a_end - a_first) & AMASK;
    pre = span / (n - 1u) + 8u;
    if (pre > 200u) pre = 200u;
    len = pre + span + 8u;
    if (len > WIN_MAX || (cyc() - t_end) / ACYC + len + 256u > ABUF) { adc_skip++; return; }
    if (bad && ndump < NDUMP) slot = 1u + ndump++;
    else if (!bad && dlen[0] == 0) slot = 0;
    p = (a_first - pre) & AMASK;
    for (i = 0; i < len; i++) {
        uint32_t v = abuf[(p + i) & AMASK];
        if (v > mx) mx = v;
        if (v >= mid_lo && v <= mid_hi) mid++;
        hs[v >> 4]++;
        if (slot != 0xFFu && i < DUMP_LEN) dump[slot][i] = (uint8_t)v;
    }
    hmax[mx >> 4]++;
    if (mid) { uint32_t m = mid - 1u; b = 1; while (m && b < 8u) { m >>= 1; b++; } }
    hmid[b]++;
    adc_n++;
    if (slot != 0xFFu) { dx[slot] = idx; dpre[slot] = pre; dlen[slot] = len < DUMP_LEN ? len : DUMP_LEN; }
    if (r) { r->mx = (uint8_t)mx; r->mid = (uint16_t)(mid < 0xFFFFu ? mid : 0xFFFEu); r->slot = (uint8_t)slot; }
    if (cyc() - t0 > proc_max) proc_max = cyc() - t0;
}

static void diag_clear(void)
{
    uint32_t i;
    nrec = nlost = nbadx = nbadb = ndump = adc_n = adc_skip = proc_max = adc_ok = adc_ovr = tbad = vint = vref_mv = 0;
    mid_lo = 78u; mid_hi = 186u;
    for (i = 0; i < 16u; i++) { hs[i] = 0; hmax[i] = 0; }
    for (i = 0; i < 9u; i++) hmid[i] = 0;
    for (i = 0; i <= NDUMP; i++) dlen[i] = 0;
}

static void putlist(const char *k, const uint32_t *v, uint32_t cnt)
{
    puts_(k);
    for (uint32_t i = 0; i < cnt; i++) { if (i) putc_(','); putu(v[i]); }
}

static void diag_print(void)
{
    uint32_t i, j;
    kv("Y_DIAG mode=", d_mode); kv(" n=", d_n); kx(" seed=", d_seed, 8); kv(" xfers=", d_xfers); kv(" bad_xfers=", nbadx);
    kv(" bad_bytes=", nbadb); kv(" recs=", nrec); kv(" lost=", nlost); kv(" adc=", adc_ok); kv(" adc_ovr=", adc_ovr);
    kv(" adc_n=", adc_n); kv(" adc_skip=", adc_skip); kv(" proc_max_us=", proc_max / US_CYC(1)); kv(" sps=", 2400000u);
    kv(" vref_mv=", vref_mv); kv(" vrefint=", vint); kv(" mid_lo=", mid_lo); kv(" mid_hi=", mid_hi);
    putlist(" hs=", hs, 16); putlist(" hmax=", hmax, 16); putlist(" hmid=", hmid, 9);
    for (i = 0; i < nrec; i++) {
        struct drec *r = &recs[i];
        kv(" R=", r->xfer); kv(",", r->ms); kv(",", r->cnd); putc_(',');
        if (r->mid == 0xFFFFu) puts_("-,-"); else { putu(r->mx); putc_(','); putu(r->mid); }
        putc_(','); if (r->slot == 0xFFu) putc_('-'); else putu(r->slot);
        putc_(','); for (j = 0; j < d_n; j++) puthex8(r->b[j]);
    }
    for (i = 0; i <= NDUMP; i++) {
        if (!dlen[i]) continue;
        kv(" W=", i); kv(",", dx[i]); kv(",", dpre[i]); kv(",", dlen[i]); putc_(',');
        for (j = 0; j < dlen[i]; j++) puthex8(dump[i][j]);
    }
    endl();
}

static void all_off(void)
{
    if (adc_on) adc_stop();
    U_CR1 = 0;
    if (miso_on) { DMA1_CCR1 = 0; T_CR1 = 0; T_DIER = 0; T_CCER = 0; miso_on = 0; }
    bus_pins_detach();
    /* USART1RST (7.4.13) */
    RCC_APB2RSTR |= 1u << 14; RCC_APB2RSTR &= ~(1u << 14);
    on = 0;
}

/* DMA1 channel 1 off, the table again from its start (CPHA 0: bit 0 put on PA5 now), a capture flag left over read away, on.
   A transfer has as many data edges as bits. With CPHA 0 the edge after the last bit has no bit of its own; it puts bit 0 back,
   because a request that found no word left would stay pending and move the next transfer by one bit (board, 2026-12-26). For the
   same reason the timer's request is off (CC1DE) while the channel is set up.
   12.6.3: CNDTR and CMAR are written while EN = 0. DIR 1 (memory to peripheral), MINC, PSIZE = MSIZE = 32 bit, PL high. */
static void miso_arm(void)
{
    uint32_t first = (cr2_cfg & CR2_CPHA) ? 0u : 1u;
    T_DIER = 0;
    DMA1_CCR1 = 0;
    if (first) G_BSRR(GPIOA) = mtab[0];
    (void)T_CCR1;
    DMA1_CPAR1 = GPIOA + 0x18u;
    DMA1_CMAR1 = (uint32_t)&mtab[first];
    DMA1_CNDTR1 = nbits;
    DMA1_CCR1 = (2u << 12) | (2u << 10) | (2u << 8) | (1u << 7) | (1u << 4) | 1u;
    T_DIER = 1u << 9;
}

/* UE = 0, wait until CK has been at the CPOL level for IDLE_US (at most limit_ms), drain the RX FIFO, clear the flags, UE = 1.
   Returns 0 when the clock never rested long enough. */
static int restart(uint32_t limit_ms)
{
    uint32_t idle = (cr2_cfg & CR2_CPOL) ? 1u : 0u, t0 = cyc(), th = cyc();
    U_CR1 = CR1_FIFOEN | CR1_RE;
    while (cyc() - t0 < US_CYC(limit_ms * 1000u)) {
        tick();
        if (ck() != idle) th = cyc();
        else if (cyc() - th >= US_CYC(IDLE_US)) {
            U_ICR = ICR_ERR;
            if (miso_on) miso_arm();
            U_CR1 = CR1_FIFOEN | CR1_RE | CR1_UE;
            return 1;
        }
    }
    U_CR1 = CR1_FIFOEN | CR1_RE | CR1_UE;
    return 0;
}

static void miso_setup(uint32_t mode, uint32_t n, uint32_t seed)
{
    uint32_t x = (seed ^ 0xA5A5A5A5u) ? (seed ^ 0xA5A5A5A5u) : 1u;
    for (uint32_t i = 0; i < n; i++) {
        uint8_t v = (uint8_t)xs(&x);
        for (int b = 7; b >= 0; b--) mtab[i * 8u + (uint32_t)(7 - b)] = ((v >> b) & 1u) ? (1u << 5) : (1u << 21);
    }
    nbits = n * 8u;
    mtab[nbits] = mtab[0];
    /* DMA1EN bit 0, DMAMUX1EN bit 2 (RCC_AHB1ENR); TIM3EN bit 1 (RCC_APB1ENR1, 7.4.17) */
    RCC_AHB1ENR |= (1u << 0) | (1u << 2); (void)RCC_AHB1ENR;
    RCC_APB1ENR1 |= 1u << 1; (void)RCC_APB1ENR1;
    /* DMAREQ_ID 61 = TIM3_CH1 (13.3.2 table 93) */
    DMAMUX_C0CR = 61u;
    /* TIM3: counter free running at 144 MHz, CC1S = 01 (IC1 on TI1), no filter (30.5.7); CC1E, CC1P = 1 / CC1NP = 0 for the falling
       edge, both 0 for the rising edge (30.5.11). The data edge is falling when CPHA == CPOL. CC1DE (30.5.4) is set in miso_arm. */
    T_CR1 = 0; T_PSC = 0; T_ARR = 0xFFFFu;
    T_CCMR1 = 1u;
    T_CCER = 1u | ((((mode >> 1) & 1u) == (mode & 1u)) ? (1u << 1) : 0u);
    T_CR1 = 1u;
    /* PA5 push-pull output, low speed (9.4.1, 9.4.3), because a fast edge on S2 can reach the clock on S1; PA6 AF2 = TIM3_CH1 input (DS12288 table 13), no pull */
    G_OSPEEDR(GPIOA) &= ~(3u << 10);
    pin_od(GPIOA, 5, 0); G_BSRR(GPIOA) = 1u << 5; pin_mode(GPIOA, 5, 1);
    pin_pull(GPIOA, 6, 0); pin_af(GPIOA, 6, 2); pin_mode(GPIOA, 6, 2);
    miso_on = 1;
}

static void serve(uint32_t mode, uint32_t n, uint32_t seed, uint32_t max_ms, uint32_t quiet_ms, uint32_t miso)
{
    uint32_t dma_left_max = 0;
    uint32_t xfers = 0, partial = 0, rx_bytes = 0, rx_bad = 0, first_bad = 0xFFFFFFFFu, ore = 0, ne = 0, fe = 0, idle_to = 0, last_k = 0;
    uint32_t got = 0, t_byte = cyc(), x = 1, pause_max = 0;
    uint8_t k = 0;
    all_off();
    /* USART1EN (7.4.19); USART1SEL = 00: PCLK2 (7.4.26 CCIPR bits 1:0, reset value) */
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;
    RCC_CCIPR &= ~3u;
    U_CR1 = 0;
    U_CR3 = 0;
    /* not used in slave mode; any legal value */
    U_BRR = 16u;
    /* CPOL and CPHA written while UE = 0 (40.5.14 note) */
    cr2_cfg = CR2_SLVEN | CR2_DISNSS | CR2_MSB | CR2_SWAP | ((mode & 2u) ? CR2_CPOL : 0) | ((mode & 1u) ? CR2_CPHA : 0);
    U_CR2 = cr2_cfg;
    /* PA8 CK, PA9 RX (swapped): AF7 inputs, no pull (S0 and S1 have 1.5 k pull-ups); PA10 stays analog (9.4.1, 9.4.4, 9.4.10) */
    pin_pull(GPIOA, 8, 0); pin_pull(GPIOA, 9, 0); pin_af(GPIOA, 8, 7); pin_af(GPIOA, 9, 7);
    pin_mode(GPIOA, 8, 2); pin_mode(GPIOA, 9, 2);
    if (miso) miso_setup(mode, n, seed);
    diag_clear(); d_mode = mode; d_n = n; d_seed = seed; d_xfers = 0;
    adc_start();
    /* the switch from analog to AF can show a false edge (board 2026-12-26): wait 10 us with UE = 0; restart() clears what came */
    { uint32_t t0 = cyc(); while (cyc() - t0 < US_CYC(10)) { } }
    on = 1;
    ms = quiet = 0; t_last = cyc();
    if (!restart(max_ms)) idle_to++;
    t_byte = cyc();
    while (ms < max_ms && !(xfers && quiet >= quiet_ms)) {
        tick();
        uint32_t s = U_ISR;
        if (s & (ISR_ORE | ISR_NE | ISR_FE)) {
            ore += (s >> 3) & 1u; ne += (s >> 2) & 1u; fe += (s >> 1) & 1u;
            U_ICR = ICR_ERR;
        }
        if (s & ISR_RXFNE) {
            uint8_t v = (uint8_t)U_RDR;
            rxb[got] = v;
            if (got == 0) a_first = adc_pos();
            if (got && cyc() - t_byte > pause_max) pause_max = cyc() - t_byte;
            rx_bytes++; t_byte = cyc();
            if (got == 0) { k = v; x = seed + v; if (!x) x = 1; }
            else if (v != (uint8_t)xs(&x)) { if (first_bad == 0xFFFFFFFFu) first_bad = rx_bytes - 1u; rx_bad++; tbad++; }
            got++;
            if (got == n) {
                xfers++; quiet = 0; last_k = k; got = 0;
                if (miso_on && DMA1_CNDTR1 > dma_left_max) dma_left_max = DMA1_CNDTR1;
                t_cnd = miso_on ? DMA1_CNDTR1 : 0u; a_end = adc_pos(); t_end = cyc();
                if (!restart(50)) idle_to++;
                t_byte = cyc();
                diag_xfer(n, xfers - 1u, tbad); tbad = 0;
            }
            continue;
        }
        if (got && cyc() - t_byte > US_CYC((miso_on && DMA1_CNDTR1 > 1u) ? STALL_US : PARTIAL_US)) {
            partial++; got = 0; tbad = 0;
            if (!restart(50)) idle_to++;
            t_byte = cyc();
        }
    }
    adc_ovr = adc_on ? (A_ISR >> 4) & 1u : 0u; d_xfers = xfers;
    all_off();
    kv("Y_SERVE ms=", ms); kv(" xfers=", xfers); kv(" partial=", partial); kv(" rx_bytes=", rx_bytes); kv(" rx_bad=", rx_bad);
    puts_(" first_bad="); if (first_bad == 0xFFFFFFFFu) puts_("-1"); else putu(first_bad);
    kv(" ore=", ore); kv(" ne=", ne); kv(" fe=", fe); kv(" idle_to=", idle_to); kv(" last_k=", last_k);
    kv(" miso=", miso); kv(" dma_left_max=", dma_left_max); kv(" pause_max_us=", pause_max / US_CYC(1));
    endl();
}

int main(void)
{
    sys_init();
    all_off();
    puts_("Y_INIT ok usart1 spi slave ck pa8 rx pa9 (swap), pclk_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[6];
        if (word_is(l, "yserve")) {
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 10) || !parse_u(&a, &v[2], 16) || !parse_u(&a, &v[3], 10) ||
                !parse_u(&a, &v[4], 10) || v[0] > 3u || v[1] < 2u || v[1] > 64u || v[3] < 1u || v[3] > 120000u) {
                puts_("Y_SERVE fail usage: yserve <mode 0..3> <n 2..64> <seed hex> <max_ms 1..120000> <quiet_ms> [miso 0|1]"); endl(); continue; }
            if (!parse_u(&a, &v[5], 10)) v[5] = 0;
            serve(v[0], v[1], v[2], v[3], v[4], v[5] ? 1u : 0u);
        } else if (word_is(l, "ystat")) {
            kx("Y_STAT cr1=0x", U_CR1, 8); kx(" cr2=0x", U_CR2, 8); kx(" isr=0x", U_ISR, 8); kv(" ck=", ck()); kv(" on=", on); endl();
        } else if (word_is(l, "ydiag")) {
            diag_print();
        } else if (word_is(l, "yoff")) {
            all_off(); puts_("Y_OFF ok"); endl();
        } else { puts_("Y_ERR unknown command"); endl(); }
    }
}
