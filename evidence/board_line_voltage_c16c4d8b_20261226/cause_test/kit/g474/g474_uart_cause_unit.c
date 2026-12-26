// line_scope3 의 진단 프로그램 사본에, F446 이 S0 을 끌어내리는 원인을 세 단계로 보이는 명령(임의 비트열, 모드 묻기, S3 전압 DAC, 입력 문턱, 잡음 클록 세기, S0 붙잡기)을 더한 G474 진단 펌웨어
/*
 * Built by uart_agent/build.sh (g474_flash.ld), written by run_units.sh. VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Pins (DS12288 table 13): USART1 with TX and RX swapped: TX on PA10 (S1, AF7, push-pull), RX on PA9 (S0, AF7). TIM3_CH1 = PA6 (S1), TIM3_CH2 = PA7 (S0), AF2.
 * TIM2_CH3 = PA9 (S0), AF10. Every pin of the shared lines is analog at the start, after uoff, after enc off and after pwm.
 * Commands:
 *   uart <brr> <8N1|8E1|8O1>                 USART1 on, bit time <brr> periods of PCLK2 = 144 MHz        -> U_CFG ok fmt=.. brr=.. cr1=0x.. cr2=0x.. cr3=0x.. isr=0x..
 *   echo <n> <seed hex> <block> <gap_bits>   sends n characters of xorshift32 in blocks back to back, an idle gap between blocks (0: none),
 *                                            and compares what comes back in order; ends 20 ms after the last character or when all came back
 *                                            -> U_ECHO sent= got= bad= first_bad= pe= fe= ne= ore= us=   (first_bad -1: none; us: first character written to last one received)
 *   ustat                                    -> U_STAT brr=.. cr1=0x.. cr2=0x.. isr=0x..
 *   uoff                                     USART1 off, pins analog                                     -> U_OFF ok
 *   enc on | enc read | enc off              TIM3 counts every edge of both inputs (16 bits)             -> U_ENC on ok | U_ENC cnt=.. dir=<0 up, 1 down> | U_ENC off ok
 *   pwm <n>                                  n periods on S0, both edges captured by TIM2 (32 bits, 144 MHz)
 *                                            -> U_PWM ok periods= pmin= pmax= hmin= hmax= lost=          (timer counts; lost: captures overwritten before they were read)
 * Added for the line scope (diagnostic copy of the registered g474_uart_unit.c; the old commands are unchanged):
 *   scope <n> <seed hex> <block> <gap_bits> <maxev 0..16>  echo with ADC2 on S0 (PA7) and S1 (PA6); events are resynced
 *                                            -> U_SCOPE sent= got= bad= first_bad= pe= fe= ne= ore= us= events= kept= ... s0_* s1_* levels
 *   uwatch <s> <maxev> <8|10>              the chip released: PA9 and PA8/PA10 pull-down inputs, ADC2 + AWD1 below 2.6 V -> U_WATCH ...
 *   uwet <s> <burst> <idle_ms> <maxev> [mV]  after uart: bursts, then S1 released and idle_ms watched, AWD1 below 2.5 V -> U_WET ...
 *   uev <i>                                  window of kept event i of the last scope -> U_EV ... S=<hex samples>
 * line_scope2 additions (H-F446: the NUCLEO-F446RE still on the lines, its PA14/SWCLK on S3 and PA13/SWDIO on S0 through 220 Ohm):
 *   ulvl                                     S0, S1, S2, S3 in mV (PA7 IN4, PA6 IN3, PA5 IN13, PA4 IN17; DS12288 table 13), PA10 released
 *                                            while measuring; S3 again with the PA4 pull-up and with the pull-down
 *                                            -> U_LVL s0= s1= s2= s3= s3_pu= s3_pd= vref_mv= hold=
 *   s3hold <0|1>                             1: PA4 push-pull output low (S3 held low), kept through every later command until 0 -> U_HOLD s3=
 *   uwet: the ADC sequence is S0, S1, S0, S3 (IN4, IN3, IN4, IN17), AWD2 on IN3 and IN4 only (S3 may rest between the levels)
 * line_scope3 addition (make H-F446 happen on purpose; the chip must have released its pins, board script phase rel):
 *   f446 swd <n> <7|9>    SWCLK = PA4 (S3), SWDIO = PA7 or PA9 (S0; the F446's PA13 sits behind R30 220 Ohm), about 100 kHz, idle high:
 *                         56 ones, 0xE79E LSB first (JTAG to SWD), 56 ones, 8 idle cycles, then n reads of DPIDR (request 0xA5), each
 *                         with its ACK and parity checked. Nothing is written to the F446 (no DP or AP write, no reset).
 *                         The pins are released at the end, the F446 left in SWD.
 *   f446 jtag <n> <7|9>   56 ones, 0xE73C LSB first (SWD to JTAG), 8 clocks with SWDIO (TMS) 1; then n tries of 56 ones, 8 idle and a DPIDR
 *                         read without the switch sequence (expected: no ACK).
 *                         -> U_F446 mode= reads= ok= ack_ok= ack_bad= par_bad= other= dpidr=0x........ last_ack=
 * cause kit additions (why does S0 fall now and then? the F446 as a suspect, three steps):
 *   f446 ask <n> <7|9>    n tries of 56 ones, 8 idle and a DPIDR read, no switch sequence: the mode is asked, not changed (SWD: ok = n; JTAG: 0)
 *   rnd <bits> <seed hex> <rnd|ones|avoid>  SPI1 sends bits: SCK = PB3 (S3 = SWCLK), MOSI = PA7 (S0 = SWDIO), mode 0, 1.125 MHz, one
 *                         xorshift32 step a byte, high bit first. avoid: the same bits, but the bit that would complete the JTAG-to-SWD
 *                         sequence 0111 1001 1110 0111 (IHI 0031G B5.2.2) is turned over        -> U_RND bits= pat= first= changed= us=
 *   s3cal <mV>            DAC1_OUT1 on PA4 (output buffer off) brings S3 to mV, measured by ADC2; then off   -> U_CAL mv= code= s3=
 *   s3set <code|off>      the DAC holds S3 from here on through every command (f446 and rnd take PA4 in between) -> U_SET
 *   s3get                 S0 and S3 in mV, nothing else touched                                   -> U_GET s0= s3= dac=
 *   vth                   (F446 in SWD) SWCLK made by the DAC: the lowest high level and the highest low level at which DPIDR still
 *                         reads right                                                             -> U_VTH hi_ok= hi_fail= lo_ok= lo_fail=
 *   nclk <n> <us> <code|off> <0|1>  (F446 in SWD, chip released) n times: a DPIDR read is stopped after its ACK, PA4 lets go of SWCLK
 *                         (or the DAC holds it) for us, then the read goes on. Every clock edge that the F446 saw in between moves the
 *                         data by one bit. 1: random characters at 1 Mbaud on S1 meanwhile         -> U_NCLK n= zero= sum= max= sat= odd= noack=
 *   low                   (F446 in SWD) a DPIDR read is stopped while the F446 sends the second ACK bit, a 0: S0 in mV -> U_LOW s0= s3= ack=
 *   aecho <ms> <seed hex> <chars> <maxev 0..16> <swd|jtag>  (after uart, the chip echoes) again and again: 100 clocks with S0 high (a line
 *                         reset, PA4 and PA7; jtag: then 0xE73C and 8 ones, so that every burst starts in JTAG), both pins let go (S3 free or at the s3set level), then a burst of chars through the chip, compared.
 *                         maxev > 0: ADC2 runs and that many windows are kept (order S0 S1 S0 S3)
 *                         -> U_AECHO trials= chars= events=<bursts with a wrong or missing character> wrong= lost= held=<S0 low 0.2 ms after> kept=
 *   nscope, scope3        scope without the ADC (full speed); scope with the ADC order S0 S1 S0 S3
 * A command that fails answers "... fail <why>". Every wait has a limit.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
/* USART1 (RM0440 2.2.2, 40.8.1 to 40.8.13) */
#define USART1 0x40013800u
#define U_CR1  REG(USART1 + 0x00)
#define U_CR2  REG(USART1 + 0x04)
#define U_CR3  REG(USART1 + 0x08)
#define U_BRR  REG(USART1 + 0x0C)
#define U_RQR  REG(USART1 + 0x18)
#define U_ISR  REG(USART1 + 0x1C)
#define U_ICR  REG(USART1 + 0x20)
#define U_RDR  REG(USART1 + 0x24)
#define U_TDR  REG(USART1 + 0x28)
#define CR1_FIFOEN (1u << 29)
#define CR1_M0     (1u << 12)                            /* M[1:0] = 01: 9 bits after the start bit, with PCE = 1 the 9th is the parity (40.8.1, table 376) */
#define CR1_PCE    (1u << 10)
#define CR1_PS     (1u << 9)                             /* 1: odd */
#define CR1_TE     (1u << 3)
#define CR1_RE     (1u << 2)
#define CR1_UE     1u
#define CR2_SWAP   (1u << 15)                            /* TX and RX pins swapped (40.8.3) */
#define ISR_PE     1u                                    /* the bits of 40.8.9 (FIFO mode); PE, FE and NE have the same places in ICR (40.8.11) */
#define ISR_FE     (1u << 1)
#define ISR_NE     (1u << 2)
#define ISR_ORE    (1u << 3)
#define ISR_RXFNE  (1u << 5)
#define ISR_TC     (1u << 6)
#define ISR_TXFNF  (1u << 7)
#define ISR_TEACK  (1u << 21)
#define ISR_REACK  (1u << 22)
/* TIM2 and TIM3 (RM0440 2.2.2, 30.5) */
#define TIM2 0x40000000u
#define TIM3 0x40000400u
#define T_CR1(t)   REG((t) + 0x00)
#define T_SMCR(t)  REG((t) + 0x08)
#define T_SR(t)    REG((t) + 0x10)
#define T_CCMR1(t) REG((t) + 0x18)
#define T_CCMR2(t) REG((t) + 0x1C)
#define T_CCER(t)  REG((t) + 0x20)
#define T_CNT(t)   REG((t) + 0x24)
#define T_ARR(t)   REG((t) + 0x2C)
#define T_CCR3(t)  REG((t) + 0x3C)
#define T_CCR4(t)  REG((t) + 0x40)
#define SR_CC3IF   (1u << 3)                             /* 30.5.5: set by a capture, cleared by reading CCR */
#define SR_CC4IF   (1u << 4)
#define SR_CC3OF   (1u << 11)                            /* a capture while CCxIF was still set; cleared by writing 0 */
#define SR_CC4OF   (1u << 12)

#define ECHO_LIMIT_S 600u                                /* the longest echo run */

static int uart_on;

/* one step of xorshift32; the character is the low byte of the new x (sim/uart_model.py has the same) */
static uint32_t next_x(uint32_t x)
{
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    return x;
}

/* v / d without the 64-bit division of libgcc: this toolchain has it only in ARM state, which a Cortex-M4 cannot run. The result fits in 32 bits. */
static uint32_t div64(uint64_t v, uint32_t d)
{
    uint32_t w[2] = {(uint32_t)(v >> 32), (uint32_t)v}, q = 0, r = 0;
    for (int k = 0; k < 2; k++)
        for (uint32_t m = 1u << 31; m; m >>= 1) { r = (r << 1) | ((w[k] & m) != 0); q <<= 1; if (r >= d) { r -= d; q |= 1u; } }
    return q;
}

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v) { puts_(k); puthex(v, 8); }

/* ---- Line scope (added for uart_scope; the code above and the old commands are those of g474_uart_unit.c) ----
   ADC2 (RM0440 21; 2.2.2: ADC1/ADC2 at 0x5000 0000, table 180: ADC2 at 0x100, common registers at 0x300) measures S0 on PA7
   (ADC2_IN4) and S1 on PA6 (ADC2_IN3), both fast channels (DS12288 table 13). Both pins stay analog without a pull, as
   bus_pins_detach leaves them (9.3.2: an ADC input must be in analog mode; 9.3.12). Clock HCLK / 4 = 36 MHz (CKMODE = 11,
   21.8.2), 8-bit (RES = 10), sampling time 6.5 cycles (SMP3 = SMP4 = 001, 21.7.6): 15 cycles a conversion, 2.4 MS/s in all.
   Regular sequence of four (21.7.11): S0, S0, S0, S1, continuous (CONT), so S0 gets 1.8 MS/s and S1 0.6 MS/s.
   DMA2 channel 1 (DMAMUX1 channel 8, request 36 = ADC2, 13.3.2 table 93) writes the low byte of ADC_DR (PSIZE 16, MSIZE 8,
   12.4.6 table 89) into a ring of ABUF bytes, circular (DMACFG = 1, 21.4.26). A group of four bytes = one sequence. */
#define ADC2B        0x50000100u
#define A_ISR        REG(ADC2B + 0x00)
#define A_CR         REG(ADC2B + 0x08)
#define A_CFGR       REG(ADC2B + 0x0C)
#define A_SMPR1      REG(ADC2B + 0x14)
#define A_SQR1       REG(ADC2B + 0x30)
#define ADC12_CCR    REG(0x50000308u)
#define ADC1B        0x50000000u
#define VREFINT_CAL  (*(volatile uint16_t *)0x1FFF75AAu)
#define RCC_AHB1ENR  REG(RCC + 0x48)
#define RCC_AHB2RSTR REG(RCC + 0x2C)
#define DMA2_CCR1    REG(0x40020400u + 0x08)
#define DMA2_CNDTR1  REG(0x40020400u + 0x0C)
#define DMA2_CPAR1   REG(0x40020400u + 0x10)
#define DMA2_CMAR1   REG(0x40020400u + 0x14)
#define DMAMUX_C8CR  REG(0x40020800u + 0x20)
/* ring: 8192 samples = 2048 sequences = 3.41 ms; window kept for an event: 4608 samples = 1.92 ms, 0.3 ms of it after the event */
#define ABUF     8192u
#define AMASK    (ABUF - 1u)
#define WIN      4608u
#define POST_US  300u
#define NEV      16u
#define NKEEP    8u
/* a run stops after this many events (a dead line would otherwise resync for minutes) */
#define EV_STOP  200u
/* event kinds (bits) */
#define K_BAD    1u
#define K_PE     2u
#define K_FE     4u
#define K_NE     8u
#define K_ORE    16u
#define K_LATE   32u
/* watch events: S0 or S1 went below the watch threshold (from the samples), or only the AWD1 flag (no sample found) */
#define K_S0     64u
#define K_S1     128u
#define K_AWD    256u
#define ADC_TR1  REG(ADC2B + 0x20)

struct sev { uint32_t kind, idx, us, sent, got, isr, pos, ovr, nb, na; uint8_t exp[NKEEP], rx[NKEEP], pexp[NKEEP], post[NKEEP]; };
static volatile uint8_t abuf[ABUF];
static uint8_t evs[NEV][WIN];
static struct sev ev[NEV];
/* per channel (0 = S0, 1 = S1): codes of stable samples (the channel's sample before had the same class), codes around a rising edge */
static uint32_t hst[2][256], hrise[2][256], nrise[2], nglitch[2], cls1[2], cls2[2], lastlow[2], rleft[2];
/* watch mode (uwatch): sequence S0, S1 at 2.5 cycles (11 cycles a conversion, 3.27 MS/s, 1.64 MS/s a channel); AWD1 on both */
static uint32_t s3_dac, dac_code;                        /* cause kit: s3_dac 1: the DAC holds S3 */
static uint32_t s3sum, s3n, s3min, s3max;
static uint32_t wmv = 2600u, wmode, wthr, wlow, wmin[3], wbelow[3], wn[3], s3_hold;
static uint64_t wsum[3];
static uint32_t adc_on, adc_ok, adc_ovr, adc_lag, vref_mv, vint, thr, proc_p, nev_all, nev_kept, ndrop;

static void spin_us(uint32_t us) { uint32_t t0 = cyc(); while (cyc() - t0 < US_CYC(us)) { } }
static int wait_bits(uint32_t addr, uint32_t mask, uint32_t want, uint32_t us)
{
    uint32_t t0 = cyc();
    while (cyc() - t0 < US_CYC(us)) if ((REG(addr) & mask) == want) return 1;
    return 0;
}
/* ring position of the next sample (12.6.4: CNDTR counts down, reloaded at 0 in circular mode) */
static uint32_t adc_pos(void) { return (ABUF - DMA2_CNDTR1) & AMASK; }

/* DMA2 channel 1 from the start of the ring, then ADSTART (21.4.26: DMA set up before ADSTART). The ring starts with S0 again,
   because ADSTP resets the sequence (21.4.17) */
static void adc_go(void)
{
    DMA2_CCR1 = 0;
    DMA2_CPAR1 = ADC2B + 0x40u;
    DMA2_CMAR1 = (uint32_t)abuf;
    DMA2_CNDTR1 = ABUF;
    /* PL low, MSIZE 8 (00), PSIZE 16 (01), MINC, CIRC, DIR 0, EN (12.6.3) */
    DMA2_CCR1 = (1u << 8) | (1u << 7) | (1u << 5) | 1u;
    A_ISR = 1u << 4;
    A_CR |= 1u << 2;
    proc_p = 0; cls1[0] = cls1[1] = cls2[0] = cls2[1] = 2u; rleft[0] = rleft[1] = 0;
}

/* ADSTP and its end (21.4.17), DMA2 channel 1 off; the ADC stays enabled */
static void adc_halt(void)
{
    if (A_CR & (1u << 2)) { A_CR |= 1u << 4; (void)wait_bits(ADC2B + 0x08u, 1u << 4, 0, 200); }
    DMA2_CCR1 = 0;
}

/* Steps as g474_spic_diag_unit.c: 21.4.6 (DEEPPWD = 0, ADVREGEN = 1, 20 us), 21.4.8 (ADCAL), 21.4.9 (ADEN, ADRDY), VREFINT once on
   ADC1 channel 18 (21.4.33, DS12288 table 6: VREF+ = 3.0 V x VREFINT_CAL / VREFINT_DATA), 21.7.4 (CFGR with ADSTART = 0).
   adc_on stays 0 when a step does not end. */
static void adc_start(void)
{
    /* DMA2EN bit 1, DMAMUX1EN bit 2 (7.4.14); ADC12EN bit 13 (7.4.15) */
    RCC_AHB1ENR |= (1u << 1) | (1u << 2); (void)RCC_AHB1ENR;
    RCC_AHB2ENR |= 1u << 13; (void)RCC_AHB2ENR;
    /* CKMODE = 11 (adc_hclk / 4), VREFEN (21.8.2) */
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
    /* ADC1: 12 bit single conversion, SMP18 = 110 (247.5 cycles), after tstart_vrefint 12 us; EOC, then ADDIS */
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
    /* class threshold: 1.0 V in codes of VREF+ (3.3 V when VREFINT gave nothing); below = low, from it on = high */
    { uint32_t vr = (vref_mv >= 1800u && vref_mv <= 3600u) ? vref_mv : 3300u; thr = (1000u * 256u + vr / 2u) / vr; }
    A_ISR = 1u;
    A_CR |= 1u;
    if (!wait_bits(ADC2B + 0x00u, 1u, 1u, 200)) return;
    /* JQDIS, CONT 13, OVRMOD 12, RES = 10 (8 bit), DMACFG 1, DMAEN 0 (21.7.4) */
    A_CFGR = (1u << 31) | (1u << 13) | (1u << 12) | (2u << 3) | (1u << 1) | 1u;
    /* SMP3 (bits 11:9) = SMP4 (bits 14:12) = 001: 6.5 cycles (21.7.6); SQR1 (21.7.11): L = 3, SQ1 = SQ2 = SQ3 = 4 (S0), SQ4 = 3 (S1) */
    A_SMPR1 = (1u << 9) | (1u << 12);
    A_SQR1 = 3u | (4u << 6) | (4u << 12) | (4u << 18) | (3u << 24);
    if (wmode) {
        /* watch: SMP3 = SMP4 = 000 (2.5 cycles); L = 1, SQ1 = 4 (S0), SQ2 = 3 (S1) */
        A_SMPR1 = 0;
        A_SQR1 = 1u | (4u << 6) | (3u << 12);
        /* AWD1 on all regular channels: AWD1EN = 1 (bit 23), AWD1SGL = 0 (21.7.4, table 172). TR1 (21.7.8, table 173): 8-bit data are
           compared as DATA[11:4],0000, so LT1 = code << 4 and HT1 = 0xFF0 (never above); AWDFILT = 0 (no filter: more than one channel) */
        { uint32_t vr = (vref_mv >= 1800u && vref_mv <= 3600u) ? vref_mv : 3300u; wthr = (wmv * 256u + vr / 2u) / vr; if (wthr > 255u) wthr = 255u; }
        if (wmode == 2u) {
            /* line_scope2 wet: L = 3, SQ1 = 4 (S0), SQ2 = 3 (S1), SQ3 = 4 (S0), SQ4 = 17 (S3); SMP17 (SMPR2 bits 23:21) = 000, the reset value.
               AWD2 (21.4.28, table 174): AWD2CH (ADC_AWD2CR 0xA0, 21.7.19) = channels 3 and 4; TR2 (0x24, 21.7.9) LT2 = the 8-bit code,
               HT2 = 0xFF; flag AWD2 = ISR bit 8 (21.7.1) */
            A_SQR1 = 3u | (4u << 6) | (3u << 12) | (4u << 18) | (17u << 24);
            REG(ADC2B + 0xA0u) = (1u << 3) | (1u << 4);
            REG(ADC2B + 0x24u) = (0xFFu << 16) | wthr;
            A_ISR = 1u << 8;
        } else {
            A_CFGR |= 1u << 23;
            ADC_TR1 = (0xFF0u << 16) | (wthr << 4);
            A_ISR = 1u << 7;
        }
    }
    DMAMUX_C8CR = 36u;
    adc_go();
    adc_on = 1; adc_ok = 1;
}

/* ADC off, DMA2 channel 1 off, ADC1/2 reset (ADC12RST, 7.4.9: back to Deep-power-down) */
static void adc_stop(void)
{
    adc_halt();
    DMAMUX_C8CR = 0;
    RCC_AHB2RSTR |= 1u << 13; RCC_AHB2RSTR &= ~(1u << 13);
    adc_on = 0;
}

/* line_scope2: S3 held low by PA4, push-pull output (9.4.1 to 9.4.4; BSRR bit 20 resets PA4 first, so it goes straight to low) */
static void s3_low(void)
{
    REG(GPIOA + 0x18u) = 1u << 20;
    pin_od(GPIOA, 4, 0); pin_pull(GPIOA, 4, 0); pin_mode(GPIOA, 4, 1);
}

/* cause kit: DAC1 channel 1 on PA4 (RM0440 22.7: CR 0x00, DHR12R1 0x08, MCR 0x3C). MODE1 = 010: external pin, buffer off (11.7 kOhm
   typical, DS12288 table DAC characteristics RO); HFSEL = 01 because AHB is 144 MHz (table 191). MCR is written with EN1 = 0 only. */
#define DAC1B 0x50000800u
#define D_CR  REG(DAC1B + 0x00)
#define D_DHR REG(DAC1B + 0x08)
#define D_MCR REG(DAC1B + 0x3C)
static void dac_off(void) { D_CR = 0; }
/* PA4 becomes analog only after the DAC has settled: when PA4 drove S3 high before, S3 goes straight to the new level and not below it */
static void dac_on(uint32_t code)
{
    pin_pull(GPIOA, 4, 0);
    if (!(D_CR & 1u)) { D_MCR = (1u << 14) | 2u; D_DHR = code; D_CR = 1u; }
    else D_DHR = code;
    spin_us(20);
    pin_mode(GPIOA, 4, 3);
}

/* line_scope2: one channel of ADC2, 12 bit, single conversion, sampling time 640.5 cycles (17.8 us: the lines can be high impedance,
   RM 21.4.12), 16 conversions averaged; returns mV of VREF+ */
static uint32_t lvl_one(uint32_t ch)
{
    uint32_t sum = 0, n, vr = (vref_mv >= 1800u && vref_mv <= 3600u) ? vref_mv : 3300u;
    A_SQR1 = ch << 6;
    for (n = 0; n < 16u; n++) {
        A_ISR = 1u << 2;
        A_CR |= 1u << 2;
        if (!wait_bits(ADC2B + 0x00u, 1u << 2, 1u << 2, 200)) return 0xFFFFu;
        sum += REG(ADC2B + 0x40u) & 0xFFFu;
    }
    return (sum / 16u * vr + 2048u) / 4096u;
}
/* everything off: the timers and USART1 reset, every pin of the shared lines analog */
static void all_off(void)
{
    if (adc_on) adc_stop();
    bus_pins_detach();
    if (s3_hold) s3_low();
    if (s3_dac) dac_on(dac_code); else dac_off();
    RCC_APB2RSTR |= 1u << 14; RCC_APB2RSTR &= ~(1u << 14);   /* USART1RST (7.4.13) */
    RCC_APB1RSTR1 |= 3u; RCC_APB1RSTR1 &= ~3u;           /* TIM2RST, TIM3RST (7.4.11) */
    uart_on = 0;
}

/* par: 0 none, 1 odd, 2 even */
static int uart_cfg(uint32_t brr, int par)
{
    all_off();
    RCC_CCIPR &= ~3u;                                    /* USART1SEL = 00: PCLK2 (7.4.26) */
    U_BRR = brr;                                         /* OVER8 = 0: BRR = kernel clocks a bit (40.5.7) */
    U_CR2 = CR2_SWAP;                                    /* STOP = 00: one stop bit */
    U_CR1 = CR1_FIFOEN | (par ? CR1_M0 | CR1_PCE : 0) | (par == 1 ? CR1_PS : 0);
    U_CR1 |= CR1_UE;                                     /* the bits above are written with UE = 0, TE after UE (40.5.5) */
    U_CR1 |= CR1_TE | CR1_RE;
    uint32_t t = cyc();
    while ((U_ISR & (ISR_TEACK | ISR_REACK)) != (ISR_TEACK | ISR_REACK)) if (cyc() - t > US_CYC(1000)) return 0;
    /* TX idles high now (40.5.5): the pins change over without a pulse */
    pin_od(GPIOA, 10, 0); G_OSPEEDR(GPIOA) = (G_OSPEEDR(GPIOA) & ~(3u << 20)) | (1u << 20);   /* push-pull, medium speed (9.4.2, 9.4.3) */
    pin_af(GPIOA, 10, 7); pin_mode(GPIOA, 10, 2);
    pin_af(GPIOA, 9, 7); pin_mode(GPIOA, 9, 2);
    t = cyc(); while (cyc() - t < US_CYC(100)) { }       /* the lines settle before the first character */
    uart_on = 1;
    return 1;
}

/* sends and receives at the same time, polling; the FIFOs (8 deep each way) cover the longest pass through the loop */
static void echo(uint32_t n, uint32_t seed, uint32_t block, uint32_t gap_bits)
{
    enum { SEND, LAST_OUT, GAP, REST } st = SEND;
    uint32_t xt = seed, xr = seed, sent = 0, got = 0, bad = 0, first = 0, pe = 0, fe = 0, ne = 0, ore = 0, left = block;
    uint32_t gap = gap_bits * U_BRR, t_mark = 0, last;
    uint64_t total = 0, t_rx = 0;                        /* clocks since the start: the 32-bit counter wraps after 29.8 s */
    int over = 0;
    U_RQR = 1u << 3;                                     /* RXFRQ: drop what came before (40.8.8) */
    U_ICR = ISR_PE | ISR_FE | ISR_NE | ISR_ORE | ISR_TC;
    last = cyc();
    for (;;) {
        uint32_t s = U_ISR, now = cyc();
        total += now - last; last = now;
        if (s & ISR_ORE) { ore++; U_ICR = ISR_ORE; }
        if (s & ISR_RXFNE) {
            if (s & (ISR_PE | ISR_FE | ISR_NE)) {        /* the flags of the character in RDR: cleared before it is read, so those of the next one stay */
                pe += s & 1u; fe += (s >> 1) & 1u; ne += (s >> 2) & 1u;
                U_ICR = s & (ISR_PE | ISR_FE | ISR_NE); (void)U_ISR;
            }
            uint32_t c = U_RDR & 0xFFu;                  /* with parity bit 8 is the parity bit (40.8.12) */
            xr = next_x(xr);
            if (c != (xr & 0xFFu) || got >= sent) { if (!bad) first = got; bad++; }
            got++; t_rx = total;
        }
        if (st == SEND) {
            if (s & ISR_TXFNF) {
                xt = next_x(xt); U_TDR = xt & 0xFFu; sent++;
                if (sent == n) st = REST, t_mark = now;
                else if (--left == 0) { left = block; if (gap) st = LAST_OUT; }
            }
        } else if (st == LAST_OUT) {
            if (s & ISR_TC) { st = GAP; t_mark = now; }  /* the stop bit of the block's last character is over */
        } else if (st == GAP) {
            if (now - t_mark >= gap) st = SEND;
        } else {
            if (got >= n) break;
            if (!(s & ISR_TC)) t_mark = now;             /* characters still going out */
            else if (now - t_mark > US_CYC(20000)) break;
        }
        if (total > (uint64_t)ECHO_LIMIT_S * SYSCLK_HZ) { over = 1; break; }
    }
    puts_("U_ECHO"); if (over) puts_(" fail time limit");
    kv(" sent=", sent); kv(" got=", got); kv(" bad=", bad); if (bad) kv(" first_bad=", first); else puts_(" first_bad=-1");
    kv(" pe=", pe); kv(" fe=", fe); kv(" ne=", ne); kv(" ore=", ore); kv(" us=", div64(t_rx, SYSCLK_HZ / 1000000u)); endl();
}

/* one sample of channel c (0 = S0, 1 = S1) into the level counts. A sample is stable when the channel's sample before had the
   same class. Around each rising edge (low class, then high class) the last low sample and the first three high samples go to
   hrise: from them and the levels the mean 10 %..90 % rise time follows (scope_print). A glitch: one sample whose class differs
   from both neighbours. */
static void lv_one(uint32_t c, uint32_t v)
{
    uint32_t k = v >= thr ? 1u : 0u;
    if (k == cls1[c]) hst[c][v]++;
    if (k == 1u && cls1[c] == 0u) { nrise[c]++; hrise[c][lastlow[c]]++; rleft[c] = 3u; }
    if (k == 1u && rleft[c]) { hrise[c][v]++; rleft[c]--; }
    if (k == 0u) { lastlow[c] = v; rleft[c] = 0; }
    if (cls2[c] == k && cls1[c] != k && cls1[c] != 2u) nglitch[c]++;
    cls2[c] = cls1[c]; cls1[c] = k;
}

/* the sequences written since the last call, at most 32 of them a call; a ring that ran too far ahead is skipped (adc_lag) */
static void lv_proc(void)
{
    uint32_t end, i;
    if (!adc_on) return;
    end = adc_pos() & ~3u;
    if (((end - proc_p) & AMASK) > ABUF - 512u) {
        adc_lag++; proc_p = end; cls1[0] = cls1[1] = cls2[0] = cls2[1] = 2u; rleft[0] = rleft[1] = 0;
        return;
    }
    for (i = 0; i < 32u && proc_p != end; i++) {
        if (wmode == 2u) {
            uint32_t v = abuf[proc_p + 3u];
            lv_one(0, abuf[proc_p]); lv_one(1, abuf[proc_p + 1u]); lv_one(0, abuf[proc_p + 2u]);
            s3sum += v; s3n++; if (v < s3min) s3min = v; if (v > s3max) s3max = v;
            if (s3n == 1u << 23) { s3sum /= 2u; s3n /= 2u; }
        } else { lv_one(0, abuf[proc_p]); lv_one(0, abuf[proc_p + 1u]); lv_one(0, abuf[proc_p + 2u]); lv_one(1, abuf[proc_p + 3u]); }
        proc_p = (proc_p + 4u) & AMASK;
    }
}

static void scope_clear(void)
{
    uint32_t i;
    for (i = 0; i < 256u; i++) { hst[0][i] = hst[1][i] = hrise[0][i] = hrise[1][i] = 0; }
    nrise[0] = nrise[1] = nglitch[0] = nglitch[1] = 0;
    adc_ok = adc_ovr = adc_lag = vref_mv = vint = nev_all = nev_kept = ndrop = 0;
    thr = 78u;
}

/* An event: the kind, the character number, the last NKEEP characters compared. Then 0.3 ms more of samples (the characters that
   come in that time are kept, nothing is sent), the ADC stopped, the window of WIN samples ending there copied, the ADC started
   again. Then the line drains: until the transmitter is empty (TC) and nothing came for 2 ms, at most 100 ms. The caller then
   starts the comparison again at the next character it sends. */
static void ev_take(uint32_t kind, uint32_t idx, uint64_t total, uint32_t sent, uint32_t got, uint32_t isr,
                    const uint8_t *ke, const uint8_t *kr, uint32_t kn, uint32_t *xr, int keep)
{
    uint32_t pos = adc_pos() & ~3u, t0 = cyc(), i, na = 0, end, st;
    struct sev *e = keep ? &ev[nev_kept] : 0;
    if (e) {
        e->kind = kind; e->idx = idx; e->us = div64(total, SYSCLK_HZ / 1000000u); e->sent = sent; e->got = got; e->isr = isr;
        e->nb = kn < NKEEP ? kn : NKEEP;
        for (i = 0; i < e->nb; i++) { e->exp[i] = ke[(kn - e->nb + i) % NKEEP]; e->rx[i] = kr[(kn - e->nb + i) % NKEEP]; }
    }
    while (cyc() - t0 < US_CYC(POST_US)) {
        uint32_t s = U_ISR;
        if (s & (ISR_PE | ISR_FE | ISR_NE | ISR_ORE)) U_ICR = s & (ISR_PE | ISR_FE | ISR_NE | ISR_ORE);
        if (s & ISR_RXFNE) {
            uint32_t c = U_RDR & 0xFFu;
            *xr = next_x(*xr);
            if (e && na < NKEEP) { e->post[na] = (uint8_t)c; e->pexp[na] = (uint8_t)*xr; na++; }
            ndrop++;
        }
    }
    if (e) {
        e->na = na;
        if (adc_on) {
            adc_halt();
            end = adc_pos() & ~3u;
            e->ovr = (A_ISR >> 4) & 1u;
            st = (end - WIN) & AMASK;
            e->pos = (pos - st) & AMASK;
            for (i = 0; i < WIN; i++) evs[nev_kept][i] = abuf[(st + i) & AMASK];
            if (e->ovr) adc_ovr = 1;
            adc_go();
        } else e->pos = 0xFFFFFFFFu;
        nev_kept++;
    }
    nev_all++;
    t0 = cyc(); st = cyc();
    while (cyc() - st < US_CYC(100000)) {
        uint32_t s = U_ISR;
        lv_proc();
        if (s & (ISR_PE | ISR_FE | ISR_NE | ISR_ORE)) U_ICR = s & (ISR_PE | ISR_FE | ISR_NE | ISR_ORE);
        if (s & ISR_RXFNE) { uint32_t c = U_RDR; (void)c; ndrop++; t0 = cyc(); }
        else if ((s & ISR_TC) && cyc() - t0 > US_CYC(2000)) break;
    }
    U_RQR = 1u << 3;
    U_ICR = ISR_PE | ISR_FE | ISR_NE | ISR_ORE;
}

/* code of channel c's histogram h: the most frequent code in [lo, hi], the lowest or highest code that is there, the code below
   which a share 1/1000 lies; 0xFFFF when none */
static uint32_t h_mode(const uint32_t *h, uint32_t lo, uint32_t hi) { uint32_t b = 0xFFFFu, m = 0; for (uint32_t i = lo; i <= hi; i++) if (h[i] > m) { m = h[i]; b = i; } return b; }
static uint32_t h_min(const uint32_t *h, uint32_t lo, uint32_t hi) { for (uint32_t i = lo; i <= hi; i++) if (h[i]) return i; return 0xFFFFu; }
static uint32_t h_max(const uint32_t *h, uint32_t lo, uint32_t hi) { for (uint32_t i = hi + 1u; i-- > lo;) if (h[i]) return i; return 0xFFFFu; }
static uint32_t h_sum(const uint32_t *h, uint32_t lo, uint32_t hi) { uint32_t s = 0; for (uint32_t i = lo; i <= hi; i++) s += h[i]; return s; }
static uint32_t h_q(const uint32_t *h, uint32_t lo, uint32_t hi)
{
    uint32_t n = h_sum(h, lo, hi) / 1000u, s = 0;
    for (uint32_t i = lo; i <= hi; i++) { s += h[i]; if (s > n) return i; }
    return 0xFFFFu;
}
static void kmv(const char *k, uint32_t code)
{
    uint32_t vr = (vref_mv >= 1800u && vref_mv <= 3600u) ? vref_mv : 3300u;
    puts_(k); if (code == 0xFFFFu) puts_("-"); else putu((code * vr + 128u) / 256u);
}

/* the level line of one channel: stable high mode, min, 0.1 % point; stable low mode, max; samples; rise time; glitches.
   Rise time: the samples around rising edges that lie between 10 % and 90 % of low mode .. high mode, times the mean sample spacing
   of the channel (S0: 4/3 x 416.7 ns = 555.6 ns, S1: 1666.7 ns), divided by the number of rising edges (a mean, not a mode). */
static void lv_print(const char *p, uint32_t c)
{
    uint32_t hm = h_mode(hst[c], thr, 255u), lm = h_mode(hst[c], 0, thr - 1u);
    puts_(" "); puts_(p); kmv("_hi_mode=", hm);
    puts_(" "); puts_(p); kmv("_hi_min=", h_min(hst[c], thr, 255u));
    puts_(" "); puts_(p); kmv("_hi_q001=", h_q(hst[c], thr, 255u));
    puts_(" "); puts_(p); kmv("_lo_mode=", lm);
    puts_(" "); puts_(p); kmv("_lo_max=", h_max(hst[c], 0, thr - 1u));
    puts_(" "); puts_(p); kv("_n_hi=", h_sum(hst[c], thr, 255u));
    puts_(" "); puts_(p); kv("_n_lo=", h_sum(hst[c], 0, thr - 1u));
    puts_(" "); puts_(p); kv("_rises=", nrise[c]);
    puts_(" "); puts_(p); puts_("_rise_ns=");
    if (hm != 0xFFFFu && lm != 0xFFFFu && hm > lm + 4u && nrise[c]) {
        uint32_t a = lm + (hm - lm + 5u) / 10u, b = lm + (9u * (hm - lm) + 5u) / 10u, n = h_sum(hrise[c], a, b);
        putu((n * 100u / nrise[c]) * (c ? 16667u : 5556u) / 1000u);
    } else puts_("-");
    puts_(" "); puts_(p); kv("_glitch=", nglitch[c]);
}

/* echo() of g474_uart_unit.c (same data, same sending) with the scope: every character compared; the first wrong one, a PE, FE,
   NE or ORE flag, or no character for 16 character times while some are owed, is an event (ev_take). After an event the
   comparison starts again at the next character sent. The first maxev events (at most NEV) keep their window. */
/* am: 0 the ADC order S0 S0 S0 S1 (scope), 1 the order S0 S1 S0 S3 (scope3), 2 no ADC (nscope) */
static void scope(uint32_t n, uint32_t seed, uint32_t block, uint32_t gap_bits, uint32_t maxev, uint32_t am)
{
    enum { SEND, LAST_OUT, GAP, REST } st = SEND;
    uint32_t xt = seed, xr = seed, sent = 0, got = 0, bad = 0, first = 0, pe = 0, fe = 0, ne = 0, ore = 0, left = block, owe = 0;
    uint32_t gap = gap_bits * U_BRR, t_mark = 0, last, t_ref, kn = 0, to, ev_over = 0;
    uint32_t chr = ((U_CR1 & CR1_PCE) ? 11u : 10u) * U_BRR;
    uint8_t ke[NKEEP], kr[NKEEP];
    uint64_t total = 0, t_rx = 0;
    int over = 0;
    to = 16u * chr + gap;
    scope_clear();
    wmode = am == 1u ? 2u : 0; wmv = 2500u;
    s3sum = s3n = s3max = 0; s3min = 255u;
    if (am != 2u) adc_start();
    U_RQR = 1u << 3;
    U_ICR = ISR_PE | ISR_FE | ISR_NE | ISR_ORE | ISR_TC;
    last = cyc(); t_ref = last;
    for (;;) {
        uint32_t s = U_ISR, now = cyc(), kind = 0, idx = got;
        total += now - last; last = now;
        lv_proc();
        if (s & ISR_ORE) { ore++; U_ICR = ISR_ORE; kind |= K_ORE; }
        if (s & ISR_RXFNE) {
            if (s & (ISR_PE | ISR_FE | ISR_NE)) {
                pe += s & 1u; fe += (s >> 1) & 1u; ne += (s >> 2) & 1u;
                kind |= (s & (ISR_PE | ISR_FE | ISR_NE)) << 1;
                U_ICR = s & (ISR_PE | ISR_FE | ISR_NE); (void)U_ISR;
            }
            uint32_t c = U_RDR & 0xFFu;
            xr = next_x(xr);
            if (c != (xr & 0xFFu) || !owe) { if (!bad) first = got; bad++; kind |= K_BAD; }
            if (owe) owe--;
            ke[kn % NKEEP] = (uint8_t)xr; kr[kn % NKEEP] = (uint8_t)c; kn++;
            got++; t_rx = total; t_ref = now;
        } else if (owe && now - t_ref > to) kind |= K_LATE;
        if (kind) {
            ev_take(kind, idx, total, sent, got, s, ke, kr, kn, &xr, nev_kept < maxev && nev_kept < NEV);
            xr = xt; owe = 0; kn = 0; t_ref = cyc();
            if (nev_all >= EV_STOP) { ev_over = 1; break; }
            continue;
        }
        if (st == SEND) {
            if (s & ISR_TXFNF) {
                xt = next_x(xt); U_TDR = xt & 0xFFu; sent++;
                if (owe++ == 0) t_ref = now;
                if (sent == n) st = REST, t_mark = now;
                else if (--left == 0) { left = block; if (gap) st = LAST_OUT; }
            }
        } else if (st == LAST_OUT) {
            if (s & ISR_TC) { st = GAP; t_mark = now; }
        } else if (st == GAP) {
            if (now - t_mark >= gap) st = SEND;
        } else {
            if (!owe) break;
            if (!(s & ISR_TC)) t_mark = now;
            else if (now - t_mark > US_CYC(20000)) break;
        }
        if (total > (uint64_t)ECHO_LIMIT_S * SYSCLK_HZ) { over = 1; break; }
    }
    if (adc_on && ((A_ISR >> 4) & 1u)) adc_ovr = 1;
    if (adc_on) adc_stop();
    puts_("U_SCOPE"); if (over) puts_(" fail time limit"); if (ev_over) puts_(" fail too many events");
    kv(" sent=", sent); kv(" got=", got); kv(" bad=", bad); if (bad) kv(" first_bad=", first); else puts_(" first_bad=-1");
    kv(" pe=", pe); kv(" fe=", fe); kv(" ne=", ne); kv(" ore=", ore); kv(" us=", div64(t_rx, SYSCLK_HZ / 1000000u));
    kv(" events=", nev_all); kv(" kept=", nev_kept); kv(" dropped=", ndrop); kv(" adc=", adc_ok); kv(" adc_ovr=", adc_ovr);
    if (am == 2u) { endl(); return; }
    kv(" adc_lag=", adc_lag); kv(" vref_mv=", vref_mv); kv(" vrefint=", vint); kv(" thr=", thr); kv(" sps=", am ? 3272727u : 2400000u);
    if (am == 1u) { kmv(" s3_mean_mv=", s3n ? s3sum / s3n : 0xFFFFu); kmv(" s3_min_mv=", s3n ? s3min : 0xFFFFu); kmv(" s3_max_mv=", s3n ? s3max : 0xFFFFu); }
    lv_print("s0", 0); lv_print("s1", 1);
    endl();
}

static void hexs(const uint8_t *b, uint32_t n) { for (uint32_t i = 0; i < n; i++) puthex8(b[i]); }

/* one kept event of the last scope: U_EV i= kind= idx= us= sent= got= isr= ovr= pos= len= order=s0s0s0s1 exp= rx= pexp= post= S= */
static void uev(uint32_t i)
{
    struct sev *e = &ev[i];
    if (i >= nev_kept) { puts_("U_EV fail no event "); putu(i); kv(" kept=", nev_kept); endl(); return; }
    kv("U_EV i=", i); kx(" kind=0x", e->kind); kv(" idx=", e->idx); kv(" us=", e->us); kv(" sent=", e->sent); kv(" got=", e->got);
    kx(" isr=0x", e->isr); kv(" ovr=", e->ovr); puts_(" pos="); if (e->pos == 0xFFFFFFFFu) puts_("-"); else putu(e->pos);
    kv(" len=", e->pos == 0xFFFFFFFFu ? 0 : WIN); kv(" vref_mv=", vref_mv); kv(" thr=", thr); puts_(wmode == 2u ? " order=s0s1s0s3 sps=3272727" : wmode ? " order=s0s1 sps=3272727" : " order=s0s0s0s1 sps=2400000"); kv(" wthr=", wthr);
    puts_(" exp="); hexs(e->exp, e->nb); puts_(" rx="); hexs(e->rx, e->nb);
    puts_(" pexp="); hexs(e->pexp, e->na); puts_(" post="); hexs(e->post, e->na);
    puts_(" S="); if (e->pos != 0xFFFFFFFFu) hexs(evs[i], WIN);
    endl();
}

/* watch: the samples written since the last call (at most 256 pairs): mean, minimum and samples below wthr for each channel;
   wlow bit 0 / 1 = S0 / S1 went below since the last event */
static void wv_proc(void)
{
    uint32_t end, i, c, v;
    if (!adc_on) return;
    uint32_t g = wmode == 2u ? 4u : 2u, k;
    static const uint8_t chq[4] = {0, 1, 0, 2};
    end = adc_pos() & ~(g - 1u);
    if (((end - proc_p) & AMASK) > ABUF - 512u) { adc_lag++; proc_p = end; return; }
    for (i = 0; i < 256u && proc_p != end; i++) {
        for (k = 0; k < g; k++) {
            c = g == 4u ? chq[k] : k;
            v = abuf[proc_p + k];
            wsum[c] += v; wn[c]++;
            if (v < wmin[c]) wmin[c] = v;
            if (v < wthr) { wbelow[c]++; if (c < 2u) wlow |= 1u << c; }
        }
        proc_p = (proc_p + g) & AMASK;
    }
}

static void kmw(const char *k, uint32_t c)
{
    uint32_t vr = (vref_mv >= 1800u && vref_mv <= 3600u) ? vref_mv : 3300u, m100 = wn[c] ? div64(wsum[c] * 100u, wn[c]) : 0;
    puts_(k); puts_("_mean_mv="); putu((m100 * vr + 12800u) / 25600u);
    puts_(" "); puts_(k); kmv("_min_mv=", wn[c] ? wmin[c] : 0xFFFFu);
    puts_(" "); puts_(k); kv("_below=", wbelow[c]);
    puts_(" "); puts_(k); kv("_n=", wn[c]);
}

/* The quiet line watch. The chip releases P0 and P1 (no hart runs, the board script), so S0 and S1 rest at the pull-ups. PA9 (S0) and
   PA8 or PA10 (S1) become inputs with the internal pull-down (9.4.4 PUPDR = 10; DS12288 table 54: RPD 25..55 kOhm), so a line whose
   pull-up opens falls towards 0 V. PA7 and PA6 stay analog (ADC2). AWD1 watches every sample of both: below wthr (2.6 V) is an
   event: 0.3 ms more of samples, the window kept (the first maxev, at most NEV), then 2 ms hold-off, the flag cleared, on. */
static void uwatch(uint32_t sec, uint32_t maxev, uint32_t p1)
{
    uint32_t last, t0, c, over = 0;
    uint64_t total = 0, lim = (uint64_t)sec * SYSCLK_HZ;
    all_off();
    wmv = 2600u;
    pin_pull(GPIOA, 9, 2); pin_mode(GPIOA, 9, 0);
    pin_pull(GPIOA, (int)p1, 2); pin_mode(GPIOA, (int)p1, 0);
    spin_us(200);
    scope_clear();
    wmode = 1; wlow = 0;
    for (c = 0; c < 2u; c++) { wsum[c] = 0; wn[c] = 0; wbelow[c] = 0; wmin[c] = 255u; }
    adc_start();
    if (!adc_on) over = 1;
    last = cyc();
    while (adc_on && total < lim) {
        uint32_t now = cyc();
        total += now - last; last = now;
        wv_proc();
        if (A_ISR & (1u << 7)) {
            uint32_t pos = adc_pos() & ~1u, keep = nev_kept < maxev && nev_kept < NEV;
            struct sev *e = keep ? &ev[nev_kept] : 0;
            t0 = cyc();
            while (cyc() - t0 < US_CYC(POST_US)) wv_proc();
            if (e) {
                uint32_t end, st, i;
                adc_halt();
                wv_proc();
                end = adc_pos() & ~1u;
                e->ovr = (A_ISR >> 4) & 1u;
                st = (end - WIN) & AMASK;
                e->pos = (pos - st) & AMASK;
                for (i = 0; i < WIN; i++) evs[nev_kept][i] = abuf[(st + i) & AMASK];
                if (e->ovr) adc_ovr = 1;
                e->kind = (wlow & 1u ? K_S0 : 0) | (wlow & 2u ? K_S1 : 0); if (!e->kind) e->kind = K_AWD;
                e->idx = nev_all; e->us = div64(total, SYSCLK_HZ / 1000000u); e->sent = 0; e->got = 0; e->isr = 0; e->nb = 0; e->na = 0;
                nev_kept++;
                adc_go();
            }
            nev_all++;
            t0 = cyc();
            while (cyc() - t0 < US_CYC(2000)) wv_proc();
            wlow = 0;
            A_ISR = 1u << 7;
        }
    }
    if (adc_on && ((A_ISR >> 4) & 1u)) adc_ovr = 1;
    adc_stop();
    all_off();
    puts_("U_WATCH"); if (over) puts_(" fail adc");
    kv(" s=", div64(total, SYSCLK_HZ)); kv(" events=", nev_all); kv(" kept=", nev_kept); kv(" adc=", adc_ok); kv(" adc_ovr=", adc_ovr);
    kv(" adc_lag=", adc_lag); kv(" vref_mv=", vref_mv); kv(" vrefint=", vint); kv(" wthr=", wthr); kmv(" wthr_mv=", wthr);
    kv(" pd=9,", p1); kv(" sps=", 3272727u); puts_(" "); kmw("s0", 0); puts_(" "); kmw("s1", 1);
    endl();
}

/* one kept or counted event of uwet: window as uwatch; idx = cycle, got = microseconds since the last character of the burst ended */
static void wet_event(uint32_t kind, uint32_t cycle, uint32_t dt_us, uint64_t total, uint32_t maxev)
{
    uint32_t pos = adc_pos() & ~3u, t0 = cyc(), keep = nev_kept < maxev && nev_kept < NEV;
    struct sev *e = keep ? &ev[nev_kept] : 0;
    while (cyc() - t0 < US_CYC(POST_US)) wv_proc();
    if (e) {
        uint32_t end, st, i;
        adc_halt();
        wv_proc();
        end = adc_pos() & ~3u;
        e->ovr = (A_ISR >> 4) & 1u;
        st = (end - WIN) & AMASK;
        e->pos = (pos - st) & AMASK;
        for (i = 0; i < WIN; i++) evs[nev_kept][i] = abuf[(st + i) & AMASK];
        if (e->ovr) adc_ovr = 1;
        e->kind = kind | (wlow & 1u ? K_S0 : 0) | (wlow & 2u ? K_S1 : 0);
        if (!(e->kind & (K_S0 | K_S1 | K_BAD))) e->kind |= K_AWD;
        e->idx = cycle; e->us = div64(total, SYSCLK_HZ / 1000000u); e->sent = 0; e->got = dt_us; e->isr = 0; e->nb = 0; e->na = 0;
        nev_kept++;
        adc_go();
    }
    nev_all++;
}

/* Wetting watch (the chip runs uart_echo and keeps its '1' on S0). Every cycle: a burst of n characters (echo() data, block 16,
   gap 1 bit; 0: none) with PA10 driving S1, then PA10 analog (S1 left to its pull-up, nobody drives it) and idle_ms of watching:
   AWD1 on S0 and S1 below wmv (default 2.5 V), and any character the USART gets while nothing was sent (PA9 stays the RX input,
   no pull, as in the failed echoes). Each event: the window, and the microseconds since the burst's last character came back.
   Level counts (wv_proc) cover the idle parts only. */
static void uwet(uint32_t sec, uint32_t n, uint32_t idle_ms, uint32_t maxev, uint32_t mv)
{
    uint32_t last, c, over = 0, cycle = 0, xt = 0x1234567u, xr, bbad = 0, idle_rx = 0, t_end, owe, t0;
    uint64_t total = 0, lim = (uint64_t)sec * SYSCLK_HZ;
    scope_clear();
    wmv = mv; wmode = 2; wlow = 0;
    for (c = 0; c < 3u; c++) { wsum[c] = 0; wn[c] = 0; wbelow[c] = 0; wmin[c] = 255u; }
    adc_start();
    if (!adc_on) over = 1;
    last = cyc();
    while (adc_on && total < lim) {
        uint32_t sent = 0, now;
        /* burst: PA10 drives again (TX idles high, so no pulse: 40.5.5), the RX FIFO and the flags cleared */
        pin_mode(GPIOA, 10, 2);
        U_RQR = 1u << 3; U_ICR = ISR_PE | ISR_FE | ISR_NE | ISR_ORE | ISR_TC;
        xr = xt; owe = 0; t_end = cyc(); t0 = cyc();
        while (sent < n || owe) {
            uint32_t s = U_ISR;
            if (s & (ISR_PE | ISR_FE | ISR_NE | ISR_ORE)) U_ICR = s & (ISR_PE | ISR_FE | ISR_NE | ISR_ORE);
            if (s & ISR_RXFNE) {
                uint32_t ch = U_RDR & 0xFFu;
                xr = next_x(xr);
                if (ch != (xr & 0xFFu) || !owe) bbad++;
                if (owe) owe--;
                t_end = cyc();
            }
            if (sent < n && (s & ISR_TXFNF)) { xt = next_x(xt); U_TDR = xt & 0xFFu; sent++; owe++; }
            if (cyc() - t0 > US_CYC(50000) || (owe && cyc() - t_end > US_CYC(5000))) { bbad += owe; break; }
        }
        t0 = cyc(); while (!(U_ISR & ISR_TC) && cyc() - t0 < US_CYC(5000)) { }
        /* idle: S1 released, the samples of the burst skipped, AWD1 cleared */
        pin_mode(GPIOA, 10, 3);
        proc_p = adc_pos() & ~3u; wlow = 0; A_ISR = 1u << 8;
        now = cyc(); total += now - last; last = now;
        t0 = cyc();
        while (cyc() - t0 < US_CYC(idle_ms * 1000u)) {
            uint32_t s = U_ISR, k = 0;
            wv_proc();
            if (s & ISR_RXFNE) { uint32_t ch = U_RDR; (void)ch; idle_rx++; k |= K_BAD; }
            if (s & (ISR_PE | ISR_FE | ISR_NE | ISR_ORE)) U_ICR = s & (ISR_PE | ISR_FE | ISR_NE | ISR_ORE);
            if (A_ISR & (1u << 8)) k |= K_AWD;
            if (k) {
                now = cyc(); total += now - last; last = now;
                wet_event(k & K_BAD, cycle, (now - t_end) / US_CYC(1), total, maxev);
                now = cyc(); while (cyc() - now < US_CYC(2000)) wv_proc();
                wlow = 0; A_ISR = 1u << 8;
                while (U_ISR & ISR_RXFNE) { uint32_t ch = U_RDR; (void)ch; idle_rx++; }
            }
        }
        now = cyc(); total += now - last; last = now;
        cycle++;
    }
    if (adc_on && ((A_ISR >> 4) & 1u)) adc_ovr = 1;
    adc_stop();
    if (uart_on) { pin_mode(GPIOA, 10, 2); }
    puts_("U_WET"); if (over) puts_(" fail adc");
    kv(" s=", div64(total, SYSCLK_HZ)); kv(" cycles=", cycle); kv(" burst=", n); kv(" idle_ms=", idle_ms); kv(" burst_bad=", bbad);
    kv(" idle_rx=", idle_rx); kv(" events=", nev_all); kv(" kept=", nev_kept); kv(" adc=", adc_ok); kv(" adc_ovr=", adc_ovr);
    kv(" adc_lag=", adc_lag); kv(" vref_mv=", vref_mv); kv(" vrefint=", vint); kv(" wthr=", wthr); kmv(" wthr_mv=", wthr);
    kv(" sps=", 3272727u); puts_(" "); kmw("s0", 0); puts_(" "); kmw("s1", 1); puts_(" "); kmw("s3", 2); kv(" hold=", s3_hold);
    endl();
}

/* line_scope2: the levels while the lines rest. PA10 (S1) is released while measuring and then put back. The ADC is powered as for
   scope (adc_start: VREFINT once), then reconfigured: CFGR single 12-bit (RES = 00), no DMA, no continuous; SMPR1 SMP3 and SMP4,
   SMPR2 SMP13 and SMP17 = 111 (21.7.6, 21.7.7). S3 then again with the PA4 pull-up (PUPDR 01) and with the pull-down (10), 300 us
   after each change; PA4 back to analog without a pull (or low again when held). */
static void ulvl(void)
{
    uint32_t m10 = (G_MODER(GPIOA) >> 20) & 3u, s0, s1, s2, s3, pu = 0xFFFFu, pd = 0xFFFFu;
    scope_clear();
    wmode = 0;
    pin_mode(GPIOA, 10, 3);
    adc_start();
    if (adc_on) {
        adc_halt();
        A_CFGR = 1u << 31;
        A_SMPR1 = (7u << 9) | (7u << 12);
        REG(ADC2B + 0x18u) = (7u << 9) | (7u << 21);
        spin_us(50);
        s0 = lvl_one(4); s1 = lvl_one(3); s2 = lvl_one(13); s3 = lvl_one(17);
        if (!s3_hold) {
            pin_pull(GPIOA, 4, 1); spin_us(300); pu = lvl_one(17);
            pin_pull(GPIOA, 4, 2); spin_us(300); pd = lvl_one(17);
            pin_pull(GPIOA, 4, 0);
        }
    } else s0 = s1 = s2 = s3 = 0xFFFFu;
    adc_stop();
    pin_mode(GPIOA, 10, m10);
    kv("U_LVL s0=", s0); kv(" s1=", s1); kv(" s2=", s2); kv(" s3=", s3); puts_(" s3_pu="); if (pu == 0xFFFFu) puts_("-"); else putu(pu);
    puts_(" s3_pd="); if (pd == 0xFFFFu) puts_("-"); else putu(pd); kv(" vref_mv=", vref_mv); kv(" vrefint=", vint); kv(" hold=", s3_hold);
    kv(" pa10_mode=", m10); endl();
}

/* line_scope3: SWD host by bit banging (CMSIS-DAP timing: SWCLK idle high; a bit written while SWCLK is low, read just before the
   rising edge at which the target moves on). Half a period 5 us: about 100 kHz. */
static uint32_t swp, sw_dac, dac_hi, dac_lo, sw_half = 5u;      /* sw_dac 1: the clock is made by the DAC (vth), half a period 12 us */
static void sw_clk(uint32_t hi) { if (sw_dac) D_DHR = hi ? dac_hi : dac_lo; else REG(GPIOA + 0x18u) = hi ? (1u << 4) : (1u << 20); }
static void sw_w(uint32_t b) { REG(GPIOA + 0x18u) = b ? (1u << swp) : (1u << (swp + 16u)); sw_clk(0); spin_us(sw_half); sw_clk(1); spin_us(sw_half); }
static uint32_t sw_r(void) { uint32_t v; sw_clk(0); spin_us(sw_half); v = (G_IDR(GPIOA) >> swp) & 1u; sw_clk(1); spin_us(sw_half); return v; }
static void sw_bits(uint32_t v, uint32_t n) { for (uint32_t i = 0; i < n; i++) sw_w((v >> i) & 1u); }
static void sw_ones(uint32_t n) { for (uint32_t i = 0; i < n; i++) sw_w(1); }
static uint32_t par32(uint32_t v) { uint32_t p = 0; while (v) { p ^= v & 1u; v >>= 1; } return p; }

/* one DPIDR read: request 0xA5 (start, DP, read, A[3:2] = 0, parity 1, stop, park; LSB first), turnaround, ACK (3 bits, OK = 001
   LSB first), 32 data bits and parity when ACK is OK, turnaround, the host drives again, 8 idle cycles. Returns the ACK. */
static uint32_t sw_dpidr(uint32_t *val, uint32_t *par_ok)
{
    uint32_t ack, v = 0, i, p;
    sw_bits(0xA5u, 8);
    pin_mode(GPIOA, (int)swp, 0);
    (void)sw_r();
    ack = sw_r(); ack |= sw_r() << 1; ack |= sw_r() << 2;
    *par_ok = 0;
    if (ack == 1u) {
        for (i = 0; i < 32u; i++) v |= sw_r() << i;
        p = sw_r();
        *par_ok = p == par32(v);
        *val = v;
    }
    (void)sw_r();
    REG(GPIOA + 0x18u) = 1u << (swp + 16u);
    pin_mode(GPIOA, (int)swp, 1);
    sw_bits(0, 8);
    return ack;
}

/* SWCLK (PA4) and SWDIO (pin) high first, then push-pull outputs, low speed (9.4.1 to 9.4.4); the DAC lets go of PA4 before */
static void sw_take(uint32_t pin)
{
    dac_off();
    swp = pin;
    REG(GPIOA + 0x18u) = (1u << 4) | (1u << swp);
    pin_od(GPIOA, 4, 0); pin_od(GPIOA, (int)swp, 0); pin_pull(GPIOA, 4, 0); pin_pull(GPIOA, (int)swp, 0);
    pin_mode(GPIOA, 4, 1); pin_mode(GPIOA, (int)swp, 1);
    spin_us(20);
}

/* to_swd: 1 JTAG to SWD, 0 SWD to JTAG, 2 (cause kit) neither: only ask */
static void f446(uint32_t to_swd, uint32_t n, uint32_t pin)
{
    uint32_t i, ok = 0, ackok = 0, ackbad = 0, parbad = 0, other = 0, last = 0, dp = 0, ack = 0;
    all_off();
    sw_take(pin);
    sw_ones(56);
    if (to_swd == 1u) { sw_bits(0xE79Eu, 16); sw_ones(56); sw_bits(0, 8); }
    else if (to_swd == 0) { sw_bits(0xE73Cu, 16); sw_ones(8); }
    for (i = 0; i < n; i++) {
        uint32_t v = 0, pk = 0;
        if (to_swd != 1u) { sw_ones(56); sw_bits(0, 8); }
        ack = sw_dpidr(&v, &pk);
        if (ack == 1u) { ackok++; if (!pk) parbad++; else { dp = v; if (v == 0x2BA01477u) ok++; else other++; } }
        else ackbad++;
        last = ack;
    }
    /* release: SWDIO and SWCLK analog again (all_off), the F446 stays in the mode it was put in */
    all_off();
    puts_(to_swd == 2u ? "U_F446 mode=ask" : to_swd ? "U_F446 mode=swd" : "U_F446 mode=jtag"); kv(" reads=", n); kv(" ok=", ok); kv(" ack_ok=", ackok); kv(" ack_bad=", ackbad);
    kv(" par_bad=", parbad); kv(" other=", other); kx(" dpidr=0x", dp); kv(" last_ack=", last); kv(" swdio=pa", pin); endl();
}

/* ---- cause kit ---- */
/* SPI1 (RM0440 42.9; set as in g474_spi_unit.c): 8-bit frames, mode 0 (MOSI changes at the falling, is read at the rising edge of SCK) */
#define SPI1    0x40013000u
#define SP_CR1  REG(SPI1 + 0x00)
#define SP_CR2  REG(SPI1 + 0x04)
#define SP_SR   REG(SPI1 + 0x08)
#define SP_DR8  (*(volatile uint8_t *)(SPI1 + 0x0C))
#define SEQ_J2S 0x79E7u                                  /* JTAG to SWD in the order of time, high bit first (IHI 0031G B5.2.2) */

static void rnd(uint32_t nbits, uint32_t seed, uint32_t kind)
{
    uint32_t x = seed, w = 0, nb = 0, pat = 0, first = 0, chg = 0, t0, t, late = 0;
    all_off(); dac_off();
    RCC_APB2ENR |= 1u << 12; (void)RCC_APB2ENR;          /* SPI1EN (7.4.19) */
    SP_CR2 = (7u << 8) | (1u << 12);
    SP_CR1 = (1u << 2) | (6u << 3) | (1u << 8) | (1u << 9);   /* MSTR, BR = 110: 144 MHz / 128, SSI, SSM; CPOL = CPHA = 0 */
    pin_od(GPIOB, 3, 0); pin_od(GPIOA, 7, 0);
    G_OSPEEDR(GPIOB) = (G_OSPEEDR(GPIOB) & ~(3u << 6)) | (1u << 6); G_OSPEEDR(GPIOA) = (G_OSPEEDR(GPIOA) & ~(3u << 14)) | (1u << 14);
    pin_af(GPIOB, 3, 5); pin_af(GPIOA, 7, 5); pin_mode(GPIOB, 3, 2); pin_mode(GPIOA, 7, 2);
    SP_CR1 |= 1u << 6;                                   /* SPE */
    t0 = cyc();
    while (nb < nbits && !late) {
        uint32_t c, by = 0;
        x = next_x(x); c = kind == 1u ? 0xFFu : x & 0xFFu;
        for (int k = 7; k >= 0; k--) {
            uint32_t b = (c >> k) & 1u;
            w = ((w << 1) | b) & 0xFFFFu; nb++;
            if (w == SEQ_J2S) {
                if (kind == 2u) { b ^= 1u; w ^= 1u; chg++; }
                else { if (!pat) first = nb; pat++; }
            }
            by = (by << 1) | b;
        }
        t = cyc();
        while (!(SP_SR & 2u)) if (cyc() - t > US_CYC(1000)) { late = 1; break; }
        SP_DR8 = (uint8_t)by;
    }
    t = cyc();
    while ((SP_SR & ((3u << 11) | (1u << 7))) && cyc() - t < US_CYC(1000)) { }
    t0 = (cyc() - t0) / US_CYC(1);
    all_off();
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12);
    puts_(late ? "U_RND fail SPI1 does not send" : "U_RND ok"); kv(" bits=", nb); kx(" seed=0x", seed); kv(" kind=", kind); kv(" pat=", pat); kv(" first=", first);
    kv(" changed=", chg); kv(" us=", t0); endl();
}

/* ADC2 for single 12-bit conversions, as in ulvl; adc_stop() afterwards */
static int lvl_start(void)
{
    scope_clear();
    wmode = 0;
    adc_start();
    if (!adc_on) return 0;
    adc_halt();
    A_CFGR = 1u << 31;
    A_SMPR1 = (7u << 9) | (7u << 12);
    REG(ADC2B + 0x18u) = (7u << 9) | (7u << 21);
    spin_us(50);
    return 1;
}

/* two DAC codes measured on S3: mV = ca + (code - 1024) * (cb - ca) / 2048. The line's own pulls are inside this straight line. */
static uint32_t cal_a, cal_b;
static int s3_line(void)
{
    if (!lvl_start()) return 0;
    dac_on(1024); spin_us(300); cal_a = lvl_one(17);
    dac_on(3072); spin_us(300); cal_b = lvl_one(17);
    adc_stop();
    return cal_b > cal_a + 200u && cal_b < 4000u;
}
static uint32_t mv_code(uint32_t mv)
{
    int32_t c = 1024 + ((int32_t)mv - (int32_t)cal_a) * 2048 / ((int32_t)cal_b - (int32_t)cal_a);
    return c < 0 ? 0 : c > 4095 ? 4095u : (uint32_t)c;
}

static void s3cal(uint32_t mv)
{
    uint32_t m = 0, code;
    all_off();
    if (!s3_line()) { all_off(); puts_("U_CAL fail"); kv(" a=", cal_a); kv(" b=", cal_b); endl(); return; }
    code = mv_code(mv);
    if (lvl_start()) { dac_on(code); spin_us(500); m = lvl_one(17); }
    adc_stop();
    all_off();
    kv("U_CAL mv=", mv); kv(" code=", code); kv(" s3=", m); kv(" a=", cal_a); kv(" b=", cal_b); kv(" vref_mv=", vref_mv); endl();
}

/* the level of S0 and S3 as they are now; PA7 and PA4 are analog all the time while USART1 runs, so nothing changes on the lines */
static void s3get(void)
{
    uint32_t a = 0xFFFFu, b = 0xFFFFu;
    if (lvl_start()) { a = lvl_one(4); b = lvl_one(17); }
    adc_stop();
    kv("U_GET s0=", a); kv(" s3=", b); kv(" dac=", s3_dac); kv(" code=", dac_code); kv(" vref_mv=", vref_mv); endl();
}

/* a line reset, 8 idle cycles, a DPIDR read: 1 when ACK, parity and value are right */
static int dp_right(void)
{
    uint32_t v = 0, pk = 0;
    sw_ones(56); sw_bits(0, 8);
    return sw_dpidr(&v, &pk) == 1u && pk && v == 0x2BA01477u;
}

static void vth(void)
{
    uint32_t mv, hok = 0, hfail = 0, lok = 0, lfail = 0, top, bot;
    all_off();
    if (!s3_line()) { all_off(); puts_("U_VTH fail DAC"); kv(" a=", cal_a); kv(" b=", cal_b); endl(); return; }
    top = cal_a + 3071u * (cal_b - cal_a) / 2048u; bot = cal_a > (cal_b - cal_a) / 2u ? cal_a - (cal_b - cal_a) / 2u : 0;
    sw_take(7);
    dac_on(4095);                                        /* PA4 analog again, the DAC high: the clock stays high */
    sw_dac = 1; sw_half = 12; dac_lo = 0; dac_hi = 4095;
    for (mv = top; mv > bot + 100u; mv -= 20u) { dac_hi = mv_code(mv); if (dp_right() && dp_right()) hok = mv; else { hfail = mv; break; } }
    dac_hi = 4095;
    for (mv = bot; mv + 100u < top; mv += 20u) { dac_lo = mv_code(mv); if (dp_right() && dp_right()) lok = mv; else { lfail = mv; break; } }
    dac_lo = 0; { int ok = dp_right(); sw_dac = 0; sw_half = 5; all_off();
    kv("U_VTH hi_ok=", hok); kv(" hi_fail=", hfail); kv(" lo_ok=", lok); kv(" lo_fail=", lfail); kv(" top=", top); kv(" bottom=", bot); kv(" end_ok=", (uint32_t)ok); endl(); }
}

static void nclk(uint32_t n, uint32_t us, uint32_t code, uint32_t s1)
{
    uint8_t d[67], r[33];
    uint32_t i, k, m, zero = 0, sum = 0, max = 0, sat = 0, odd = 0, noack = 0, sent = 0, xt = 0x1234567u, t0;
    for (k = 0; k < 32u; k++) d[k] = (0x2BA01477u >> k) & 1u;
    d[32] = (uint8_t)par32(0x2BA01477u);
    for (k = 33; k < 67u; k++) d[k] = 1;                 /* after the parity bit the F446 lets go: the pull-up */
    all_off();
    if (s1 && !uart_cfg(144, 0)) { puts_("U_NCLK fail uart"); endl(); return; }
    sw_take(7);
    for (i = 0; i < n; i++) {
        uint32_t ack;
        sw_ones(56); sw_bits(0, 8); sw_bits(0xA5u, 8);
        pin_mode(GPIOA, 7, 0);
        (void)sw_r(); ack = sw_r(); ack |= sw_r() << 1; ack |= sw_r() << 2;
        if (ack == 1u) {
            /* SWCLK is high and the F446 drives data bit 0. PA4 lets go (or the DAC takes over). */
            if (code <= 4095u) dac_on(code); else pin_mode(GPIOA, 4, 3);
            t0 = cyc();
            while (cyc() - t0 < US_CYC(us)) if (s1 && (U_ISR & ISR_TXFNF)) { xt = next_x(xt); U_TDR = xt & 0xFFu; sent++; }
            t0 = cyc();
            if (s1) while (!(U_ISR & ISR_TC) && cyc() - t0 < US_CYC(1000)) { }
            /* low first, then PA4 drives again: no rising edge by this */
            sw_clk(0); pin_mode(GPIOA, 4, 1); dac_off(); spin_us(5);
            for (k = 0; k < 33u; k++) r[k] = (uint8_t)sw_r();
            for (m = 0; m < 34u; m++) { for (k = 0; k < 33u && r[k] == d[k + m]; k++) { } if (k == 33u) break; }
            if (m == 34u) odd++; else if (m == 33u) sat++; else { if (!m) zero++; sum += m; if (m > max) max = m; }
        } else noack++;
        (void)sw_r();
        REG(GPIOA + 0x18u) = 1u << 23;
        pin_mode(GPIOA, 7, 1);
        sw_bits(0, 8);
    }
    all_off();
    kv("U_NCLK n=", n); kv(" us=", us); puts_(" code="); if (code <= 4095u) putu(code); else puts_("off"); kv(" s1=", s1); kv(" zero=", zero); kv(" sum=", sum);
    kv(" max=", max); kv(" sat=", sat); kv(" odd=", odd); kv(" noack=", noack); kv(" sent=", sent); endl();
}

/* The F446 answers only what follows a line reset (50 clocks with SWDIO high). In the long run such a reset has to come by chance; here
   every burst gets one, so that the question is only: do the clocks that S3 makes by itself let the F446 answer into the echo? */
static void aecho(uint32_t ms, uint32_t seed, uint32_t nc, uint32_t maxev, uint32_t jt)
{
    uint32_t tr = 0, nev = 0, bad = 0, lost = 0, held = 0, xt = seed, last;
    uint64_t total = 0, lim = (uint64_t)ms * (SYSCLK_HZ / 1000u);
    uint8_t ke[NKEEP], kr[NKEEP];
    scope_clear();
    wmode = 2; wmv = 2500u; s3sum = s3n = s3max = 0; s3min = 255u;
    if (maxev) adc_start();
    last = cyc();
    while (total < lim) {
        uint32_t xr, sent = 0, got = 0, b = 0, kn = 0, t, s = 0, now;
        sw_take(7); sw_half = 1; sw_ones(100); if (jt) { sw_bits(0xE73Cu, 16); sw_ones(8); } sw_half = 5;
        pin_mode(GPIOA, 7, 3);
        if (s3_dac) dac_on(dac_code); else pin_mode(GPIOA, 4, 3);
        spin_us(30);
        U_RQR = 1u << 3; U_ICR = ISR_PE | ISR_FE | ISR_NE | ISR_ORE | ISR_TC;
        xr = xt; t = cyc();
        while (got < nc) {
            s = U_ISR;
            if (s & ISR_RXFNE) {
                uint32_t c;
                if (s & (ISR_PE | ISR_FE | ISR_NE)) U_ICR = s & (ISR_PE | ISR_FE | ISR_NE);
                c = U_RDR & 0xFFu; xr = next_x(xr); got++; t = cyc();
                ke[kn % NKEEP] = (uint8_t)xr; kr[kn % NKEEP] = (uint8_t)c; kn++;
                if (c != (xr & 0xFFu)) { b++; if (maxev) break; }
            }
            if (sent < nc && (s & ISR_TXFNF)) { xt = next_x(xt); U_TDR = xt & 0xFFu; sent++; if (sent == 1u) t = cyc(); }
            if (cyc() - t > US_CYC(200)) break;          /* 20 character times without a character */
        }
        now = cyc(); total += now - last; last = now;
        if (b || got < nc) {
            nev++;
            if (maxev) ev_take(b ? K_BAD : K_LATE, tr, total, sent, got, s, ke, kr, kn, &xr, nev_kept < maxev && nev_kept < NEV);
            else { lost += nc - got; spin_us(200); }
            if (!((G_IDR(GPIOA) >> 9) & 1u)) held++;
        }
        bad += b; tr++;
        t = cyc(); while (!(U_ISR & ISR_TC) && cyc() - t < US_CYC(5000)) { }
        now = cyc(); total += now - last; last = now;
    }
    if (adc_on && ((A_ISR >> 4) & 1u)) adc_ovr = 1;
    if (adc_on) adc_stop();
    kv("U_AECHO trials=", tr); kv(" chars=", nc); kv(" events=", nev); kv(" wrong=", bad); kv(" lost=", lost); kv(" held=", held); kv(" kept=", nev_kept);
    kv(" ms=", ms); kv(" jtag=", jt); kv(" dac=", s3_dac); kv(" vref_mv=", vref_mv); endl();
}

/* SWDIO = PA9, so that PA7 (ADC2_IN4) can measure S0 at the same time */
static void low(void)
{
    uint32_t a0, a, s0 = 0xFFFFu, s3 = 0xFFFFu, h0 = 0xFFFFu;
    all_off();
    sw_take(9);
    sw_ones(56); sw_bits(0, 8); sw_bits(0xA5u, 8);
    pin_mode(GPIOA, 9, 0);
    (void)sw_r(); a0 = sw_r();                           /* ACK bit 0 is a 1; after this edge the F446 drives bit 1, a 0 */
    spin_us(200);
    if (lvl_start()) { s0 = lvl_one(4); s3 = lvl_one(17); }
    adc_stop();
    a = a0 | sw_r() << 1; a |= sw_r() << 2;              /* now data bit 0, a 1 */
    spin_us(200);
    if (lvl_start()) h0 = lvl_one(4);
    adc_stop();
    for (uint32_t k = 0; k < 34u; k++) (void)sw_r();     /* the rest of the read: the F446 lets go of S0 */
    REG(GPIOA + 0x18u) = 1u << 25;
    pin_mode(GPIOA, 9, 1);
    sw_bits(0, 8);
    all_off();
    kv("U_LOW s0=", s0); kv(" s0_high=", h0); kv(" s3=", s3); kv(" ack=", a); kv(" vref_mv=", vref_mv); endl();
}

static void enc_on(void)
{
    all_off();
    T_SMCR(TIM3) = 3u;                                   /* SMS = 0011: encoder mode 3, both edges of both inputs (30.4.18, 30.5.3) */
    T_CCMR1(TIM3) = 1u | (1u << 8);                      /* CC1S = 01: TI1, CC2S = 01: TI2, no filter (30.5.7) */
    T_CCER(TIM3) = 0;                                    /* not inverted (30.5.11) */
    T_ARR(TIM3) = 0xFFFFu;
    pin_af(GPIOA, 6, 2); pin_af(GPIOA, 7, 2); pin_mode(GPIOA, 6, 2); pin_mode(GPIOA, 7, 2);
    uint32_t t = cyc(); while (cyc() - t < US_CYC(10)) { }   /* the inputs settle before the counter starts */
    T_CNT(TIM3) = 0;
    T_CR1(TIM3) = 1u;                                    /* CEN */
}

/* the rising edges of S0 go to CCR3, the falling edges to CCR4: a free running 32-bit count of 144 MHz */
static void pwm(uint32_t n)
{
    uint32_t r0 = 0, have = 0, periods = 0, pmin = 0xFFFFFFFFu, pmax = 0, hmin = 0xFFFFFFFFu, hmax = 0, lost = 0;
    all_off();
    T_CCMR2(TIM2) = 1u | (2u << 8);                      /* CC3S = 01: IC3 on TI3, CC4S = 10: IC4 on TI3, no filter, no prescaler (30.5.9) */
    T_CCER(TIM2) = (1u << 8) | (1u << 12) | (1u << 13);  /* CC3E rising, CC4E with CC4P falling (30.5.11) */
    T_ARR(TIM2) = 0xFFFFFFFFu;
    pin_af(GPIOA, 9, 10); pin_mode(GPIOA, 9, 2);
    T_CR1(TIM2) = 1u;
    /* The input reads 0 while the pin is analog (9.3.12), so connecting it while the line is high is captured as a rising edge.
       Wait and drop what was captured: the first edge that counts is a real one. */
    uint32_t t = cyc(); while (cyc() - t < US_CYC(10)) { }
    (void)T_CCR3(TIM2); (void)T_CCR4(TIM2); T_SR(TIM2) = 0;
    t = cyc(); uint32_t t_all = t;
    while (periods < n && cyc() - t < US_CYC(100000) && cyc() - t_all < US_CYC(20000000)) {   /* 100 ms without an edge or 20 s in all end it */
        uint32_t s = T_SR(TIM2), r = 0, f = 0;
        int rise = (s & SR_CC3IF) != 0, fall = (s & SR_CC4IF) != 0;
        if (!rise && !fall) continue;
        if (rise) r = T_CCR3(TIM2);
        if (fall) f = T_CCR4(TIM2);
        t = cyc();
        if (T_SR(TIM2) & (SR_CC3OF | SR_CC4OF)) {        /* read after the data (30.4.7): a capture was overwritten, start again */
            T_SR(TIM2) = ~(SR_CC3OF | SR_CC4OF); lost++; have = 0; continue;
        }
        if (fall && !(rise && (int32_t)(f - r) > 0)) {   /* alone, or before the rising edge read with it */
            if (have) { uint32_t h = f - r0; if (h < hmin) hmin = h; if (h > hmax) hmax = h; }
            fall = 0;
        }
        if (rise) {
            if (have) { uint32_t p = r - r0; if (p < pmin) pmin = p; if (p > pmax) pmax = p; periods++; }
            r0 = r; have = 1;
        }
        if (fall) { uint32_t h = f - r0; if (h < hmin) hmin = h; if (h > hmax) hmax = h; }
    }
    all_off();
    puts_(periods == n ? "U_PWM ok" : "U_PWM fail no edge for 100 ms or 20 s over");
    kv(" periods=", periods); kv(" pmin=", periods ? pmin : 0); kv(" pmax=", pmax); kv(" hmin=", hmax ? hmin : 0); kv(" hmax=", hmax); kv(" lost=", lost); endl();
}

int main(void)
{
    sys_init();
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;          /* USART1EN (7.4.19) */
    RCC_AHB2ENR |= 1u << 16; (void)RCC_AHB2ENR;          /* DAC1EN (7.4.15) */
    RCC_APB1ENR1 |= 3u; (void)RCC_APB1ENR1;              /* TIM2EN, TIM3EN (7.4.17); timer clock = PCLK1 = 144 MHz (APB1 / 1, 7.2.13) */
    all_off();
    puts_("U_INIT ok uart_cause usart1 tx pa10 rx pa9, tim3 pa6 pa7, tim2 pa9, ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[4];
        if (word_is(l, "uart")) {
            int par = -1; const char *f = a;
            if (parse_u(&f, &v[0], 10)) { f = skip_sp(f); par = word_is(f, "8N1") ? 0 : word_is(f, "8O1") ? 1 : word_is(f, "8E1") ? 2 : -1; }
            if (par < 0 || v[0] < 16u || v[0] > 65535u) { puts_("U_CFG fail usage: uart <brr 16..65535> <8N1|8E1|8O1>"); endl(); continue; }
            puts_(uart_cfg(v[0], par) ? "U_CFG ok" : "U_CFG fail no TEACK or REACK"); puts_(par == 0 ? " fmt=8N1" : par == 1 ? " fmt=8O1" : " fmt=8E1");
            kv(" brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" cr3=0x", U_CR3); kx(" isr=0x", U_ISR); endl();
        } else if (word_is(l, "echo")) {
            if (!uart_on) { puts_("U_ECHO fail no uart command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || !parse_u(&a, &v[2], 10) || !parse_u(&a, &v[3], 10) ||
                v[0] < 1u || v[0] > 1000000u || !v[1] || !v[2] || v[3] > 10000u) {
                puts_("U_ECHO fail usage: echo <n 1..1000000> <seed hex, not 0> <block> <gap_bits 0..10000>"); endl(); continue; }
            echo(v[0], v[1], v[2], v[3]);
        } else if (word_is(l, "rnd")) {
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || v[0] < 16u || v[0] > 16777216u || !v[1]) { puts_("U_RND fail usage"); endl(); continue; }
            a = skip_sp(a);
            rnd(v[0], v[1], word_is(a, "ones") ? 1u : word_is(a, "avoid") ? 2u : 0);
        } else if (word_is(l, "s3cal")) {
            if (!parse_u(&a, &v[0], 10) || v[0] < 300u || v[0] > 2600u) { puts_("U_CAL fail usage: s3cal <mV 300..2600>"); endl(); continue; }
            s3cal(v[0]);
        } else if (word_is(l, "s3set")) {
            if (word_is(a, "off")) { s3_dac = 0; dac_off(); }
            else if (parse_u(&a, &v[0], 10) && v[0] <= 4095u) { s3_dac = 1; dac_code = v[0]; dac_on(dac_code); }
            else { puts_("U_SET fail usage: s3set <code 0..4095|off>"); endl(); continue; }
            kv("U_SET dac=", s3_dac); kv(" code=", dac_code); kx(" cr=0x", D_CR); kx(" mcr=0x", D_MCR); endl();
        } else if (word_is(l, "s3get")) {
            s3get();
        } else if (word_is(l, "vth")) {
            vth();
        } else if (word_is(l, "nclk")) {
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 10) || v[0] < 1u || v[0] > 10000u || v[1] > 10000000u) { puts_("U_NCLK fail usage"); endl(); continue; }
            a = skip_sp(a); v[2] = 0xFFFFu;
            if (word_is(a, "off")) a = next_word(a); else if (!parse_u(&a, &v[2], 10) || v[2] > 4095u) { puts_("U_NCLK fail usage"); endl(); continue; }
            if (!parse_u(&a, &v[3], 10) || v[3] > 1u) { puts_("U_NCLK fail usage"); endl(); continue; }
            nclk(v[0], v[1], v[2], v[3]);
        } else if (word_is(l, "aecho")) {
            if (!uart_on) { puts_("U_AECHO fail no uart command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || !parse_u(&a, &v[2], 10) || !parse_u(&a, &v[3], 10) || v[0] < 1u || v[0] > 60000u ||
                !v[1] || v[2] < 1u || v[2] > 1000u || v[3] > NEV) { puts_("U_AECHO fail usage"); endl(); continue; }
            a = skip_sp(a);
            aecho(v[0], v[1], v[2], v[3], word_is(a, "jtag") ? 1u : 0);
        } else if (word_is(l, "low")) {
            low();
        } else if (word_is(l, "scope") || word_is(l, "nscope") || word_is(l, "scope3")) {
            uint32_t am = word_is(l, "nscope") ? 2u : word_is(l, "scope3") ? 1u : 0;
            if (!uart_on) { puts_("U_SCOPE fail no uart command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || !parse_u(&a, &v[2], 10) || !parse_u(&a, &v[3], 10) ||
                v[0] < 1u || v[0] > 1000000u || !v[1] || !v[2] || v[3] > 10000u) {
                puts_("U_SCOPE fail usage: scope <n 1..1000000> <seed hex, not 0> <block> <gap_bits 0..10000> <maxev 0..16>"); endl(); continue; }
            uint32_t m = 0;
            if (!parse_u(&a, &m, 10) || m > NEV) { puts_("U_SCOPE fail usage: maxev 0..16"); endl(); continue; }
            scope(v[0], v[1], v[2], v[3], m, am);
        } else if (word_is(l, "uwatch")) {
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 10) || !parse_u(&a, &v[2], 10) || v[0] < 1u || v[0] > 600u || v[1] > NEV ||
                (v[2] != 8u && v[2] != 10u)) {
                puts_("U_WATCH fail usage: uwatch <seconds 1..600> <maxev 0..16> <S1 pull-down pin 8|10>"); endl(); continue; }
            uwatch(v[0], v[1], v[2]);
        } else if (word_is(l, "uwet")) {
            uint32_t m = 2500u, mt;
            const char *b = a;
            if (!uart_on) { puts_("U_WET fail no uart command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 10) || !parse_u(&a, &v[2], 10) || !parse_u(&a, &v[3], 10) || v[0] < 1u ||
                v[0] > 600u || v[1] > 10000u || v[2] < 1u || v[2] > 10000u || v[3] > NEV || ((b = a, parse_u(&b, &mt, 10)) && ((m = mt) < 500u || m > 3200u))) {
                puts_("U_WET fail usage: uwet <seconds 1..600> <burst 0..10000> <idle_ms 1..10000> <maxev 0..16> [threshold mV, 2500]"); endl(); continue; }
            uwet(v[0], v[1], v[2], v[3], m);
        } else if (word_is(l, "ulvl")) {
            ulvl();
        } else if (word_is(l, "s3hold")) {
            if (!parse_u(&a, &v[0], 10) || v[0] > 1u) { puts_("U_HOLD fail usage: s3hold <0|1>"); endl(); continue; }
            s3_hold = v[0];
            if (s3_hold) s3_low(); else { pin_pull(GPIOA, 4, 0); pin_mode(GPIOA, 4, 3); }
            kv("U_HOLD s3=", s3_hold); kx(" moder=0x", G_MODER(GPIOA)); endl();
        } else if (word_is(l, "f446")) {
            uint32_t sw = word_is(a, "swd") ? 1u : word_is(a, "jtag") ? 0u : word_is(a, "ask") ? 2u : 3u;
            const char *b = next_word(a);
            if (sw > 2u || !parse_u(&b, &v[0], 10) || !parse_u(&b, &v[1], 10) || v[0] < 1u || v[0] > 1000u || (v[1] != 7u && v[1] != 9u)) {
                puts_("U_F446 fail usage: f446 <swd|jtag|ask> <reads 1..1000> <SWDIO pin 7|9>"); endl(); continue; }
            f446(sw, v[0], v[1]);
        } else if (word_is(l, "uev")) {
            if (!parse_u(&a, &v[0], 10)) { puts_("U_EV fail usage: uev <i>"); endl(); continue; }
            uev(v[0]);
        } else if (word_is(l, "ustat")) {
            kv("U_STAT brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" isr=0x", U_ISR); endl();
        } else if (word_is(l, "uoff")) {
            all_off(); puts_("U_OFF ok"); endl();
        } else if (word_is(l, "enc") && word_is(a, "on")) {
            enc_on(); puts_("U_ENC on ok"); endl();
        } else if (word_is(l, "enc") && word_is(a, "read")) {
            if (!(T_CR1(TIM3) & 1u)) { puts_("U_ENC fail not on"); endl(); continue; }
            uint32_t c = T_CNT(TIM3), d = (T_CR1(TIM3) >> 4) & 1u;   /* DIR (30.5.1) */
            kv("U_ENC cnt=", c & 0xFFFFu); kv(" dir=", d); endl();
        } else if (word_is(l, "enc") && word_is(a, "off")) {
            all_off(); puts_("U_ENC off ok"); endl();
        } else if (word_is(l, "pwm")) {
            if (!parse_u(&a, &v[0], 10) || v[0] < 1u || v[0] > 1000000u) { puts_("U_PWM fail usage: pwm <n 1..1000000>"); endl(); continue; }
            pwm(v[0]);
        } else { puts_("U_ERR unknown command"); endl(); }
    }
}
