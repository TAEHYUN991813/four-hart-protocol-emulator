// NUCLEO-G474RE 의 SPI1(master, CPOL 1 CPHA 1, LSB first, 281 kHz)을 PlayStation 콘솔로 두고 칩 psx_pad 사본(패드)을 poll 해 ID·5Ah·스위치·아날로그 값을 시드와 견준 셈을 VCP 로 답하는 플래시 실행 펌웨어
/*
 * Built by build.sh (g474_flash.ld). VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Pins (DS12288 table 13, AF5 = SPI1): SCK PB3 (S3 = chip P3, CLK), MOSI PA7 (S0 = chip P0, CMD), MISO PA6 (S1 = chip P1, DAT,
 * open drain on the chip side, 1.5 kOhm pull-up), /SEL PA15 (S2 = chip P2), push-pull GPIO. /ACK (chip P4) is not wired on the
 * board: instead of waiting for it the console waits 12 us after each byte (the pad's /ACK pulse is 3 us, psx_pad.pe ACKW).
 * SPI1 (RM0440 42.9.1, 42.9.2): CPOL = 1 (clock idles high), CPHA = 1 (data put out on the falling edge, read on the rising
 * one: psx-spx, Controller and Memory Card Signals), LSBFIRST, MSTR, SSM = SSI = 1, BR = 111 (PCLK2 / 256); DS = 0111 (8 bit),
 * FRXTH = 1. PCLK2 = HCLK / 2 (RCC_CFGR PPRE2 = 100, 7.4.3) while xcfg is on: 72 MHz / 256 = 281 kHz (the console's clock is
 * 250 kHz); PPRE2 back to 1 at xoff. The VCP is on APB1 and keeps its rate.
 * Values of a seed (as board/psx_board.py loads them): x = xorshift32 of the seed, six times: switches low, high, adc0..adc3 =
 * the low byte of each x. Access k: the console sends 01 42 00 MOT0 MOT1 00 .. with MOT0 = (seed + 7 k) & FF,
 * MOT1 = (seed >> 8 + 13 k) & FF; the pad answers FF, ID, 5A, switches low, high, adc0.. (3 + 2 * halfwords bytes, ID bits 0..3).
 * Every card_every-th access (k % card_every == card_every - 1) starts with 81 (a memory card access): the pad must stay silent
 * (FF every byte).
 * Commands:
 *   xcfg                       SPI1 and pins on                            -> X_CFG ok cr1= cr2= pclk2_div=2
 *   xpoll <n> <seed> <id> <card_every>   n accesses             -> X_POLL n= pad= right= wrong= first_wrong= card= card_quiet=
 *                                        bytes= fnv=<FNV-1a 32 of every byte received> us= [W <k> <answer hex>]
 *   xoff                       SPI1 off, PPRE2 1, pins analog              -> X_OFF ok
 * A command that fails answers "... fail <why>". Every wait has a limit.
 */
#include "common.h"

#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
#define G_BSRR(p)    REG((p) + 0x18)
/* SPI1 (RM0440 2.2.2 memory map 0x4001 3000; 42.9.1 to 42.9.4) */
#define SPI1    0x40013000u
#define S_CR1   REG(SPI1 + 0x00)
#define S_CR2   REG(SPI1 + 0x04)
#define S_SR    REG(SPI1 + 0x08)
#define S_DR8   (*(volatile uint8_t *)(SPI1 + 0x0C))
#define SR_RXNE 1u
#define SR_TXE  (1u << 1)
#define SR_BSY  (1u << 7)

static int on;
static uint8_t ans[16], wans[3][9];
static uint32_t wk[3];

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v) { puts_(k); puthex(v, 4); }
static void wait_us(uint32_t us) { uint32_t t = cyc(); while (cyc() - t < US_CYC(us)) { } }

static void all_off(void)
{
    if (on) { S_CR1 = 0; }
    bus_pins_detach();
    pin_mode(GPIOB, 3, 3);
    /* SPI1RST (7.4.13), PPRE2 back to 0xx (HCLK not divided) */
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12);
    RCC_CFGR &= ~(7u << 11);
    on = 0;
}

static void xcfg(void)
{
    all_off();
    RCC_CFGR = (RCC_CFGR & ~(7u << 11)) | (4u << 11);
    S_CR1 = 0;
    S_CR2 = (7u << 8) | (1u << 12);
    S_CR1 = (1u << 9) | (1u << 8) | (1u << 7) | (7u << 3) | (1u << 2) | (1u << 1) | 1u;
    S_CR1 |= 1u << 6;
    /* /SEL high first, then the SPI pins: SCK idles high (CPOL 1) as soon as PB3 is AF */
    G_BSRR(GPIOA) = 1u << 15; pin_od(GPIOA, 15, 0); pin_mode(GPIOA, 15, 1);
    pin_pull(GPIOB, 3, 0); pin_af(GPIOB, 3, 5); pin_mode(GPIOB, 3, 2);
    pin_pull(GPIOA, 7, 0); pin_af(GPIOA, 7, 5); pin_mode(GPIOA, 7, 2);
    pin_pull(GPIOA, 6, 0); pin_af(GPIOA, 6, 5); pin_mode(GPIOA, 6, 2);
    wait_us(100);
    while (S_SR & SR_RXNE) (void)S_DR8;
    on = 1;
}

/* one byte out and in; 0x100 on a time-out */
static uint32_t xfer(uint32_t v)
{
    uint32_t t = cyc();
    while (!(S_SR & SR_TXE)) if (cyc() - t > US_CYC(1000)) return 0x100u;
    S_DR8 = (uint8_t)v;
    t = cyc();
    while (!(S_SR & SR_RXNE)) if (cyc() - t > US_CYC(1000)) return 0x100u;
    return S_DR8;
}

static uint32_t xs(uint32_t x) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; return x; }

static void xpoll(uint32_t n, uint32_t seed, uint32_t id, uint32_t card_every)
{
    uint8_t want[16];
    uint32_t fnv = 2166136261u, x = seed, pad = 0, right = 0, wrong = 0, first_wrong = 0xFFFFFFFFu, card = 0, card_quiet = 0, bytes = 0, nw = 0, t0 = cyc();
    uint32_t hw = id & 15u ? id & 15u : 16u, nb = 3u + 2u * hw;
    if (nb > 9u) nb = 9u;
    want[0] = 0xFF; want[1] = (uint8_t)id; want[2] = 0x5A;
    for (int k = 3; k < 9; k++) { x = xs(x); want[k] = (uint8_t)x; }
    for (uint32_t k = 0; k < n; k++) {
        int is_card = card_every && k % card_every == card_every - 1u;
        uint8_t cmd[9] = {is_card ? 0x81u : 0x01u, 0x42u, 0x00u, (uint8_t)(seed + 7u * k), (uint8_t)((seed >> 8) + 13u * k), 0, 0, 0, 0};
        G_BSRR(GPIOA) = 1u << (15 + 16);
        wait_us(20);
        int ok = 1;
        for (uint32_t j = 0; j < nb; j++) {
            uint32_t r = xfer(cmd[j]);
            ans[j] = (uint8_t)r;
            fnv = (fnv ^ (r & 0xFFu)) * 16777619u;
            if (r > 0xFFu) ok = 0;
            bytes++;
            wait_us(12);
        }
        G_BSRR(GPIOA) = 1u << 15;
        if (is_card) {
            card++;
            int quiet = ok;
            for (uint32_t j = 0; j < nb; j++) if (ans[j] != 0xFF) quiet = 0;
            card_quiet += quiet;
            if (!quiet) ok = 0;
        } else {
            pad++;
            for (uint32_t j = 0; j < nb; j++) if (ans[j] != want[j]) ok = 0;
            if (ok) right++;
        }
        if (!ok) {
            wrong++;
            if (first_wrong == 0xFFFFFFFFu) first_wrong = k;
            if (nw < 3) { wk[nw] = k; for (uint32_t j = 0; j < nb; j++) wans[nw][j] = ans[j]; nw++; }
        }
        wait_us(100);
    }
    kv("X_POLL n=", n); kv(" pad=", pad); kv(" right=", right); kv(" wrong=", wrong);
    puts_(" first_wrong="); if (first_wrong == 0xFFFFFFFFu) puts_("-1"); else putu(first_wrong);
    kv(" card=", card); kv(" card_quiet=", card_quiet); kv(" bytes=", bytes); puts_(" fnv=0x"); puthex(fnv, 8); kv(" us=", (cyc() - t0) / (SYSCLK_HZ / 1000000u));
    for (uint32_t i = 0; i < nw; i++) { kv(" W ", wk[i]); puts_(" "); for (uint32_t j = 0; j < nb; j++) puthex8(wans[i][j]); }
    endl();
}

int main(void)
{
    sys_init();
    /* SPI1EN (7.4.19 RCC_APB2ENR bit 12) */
    RCC_APB2ENR |= 1u << 12; (void)RCC_APB2ENR;
    all_off();
    puts_("X_INIT ok psx console: spi1 sck pb3 mosi pa7 miso pa6, sel pa15, ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[4];
        if (word_is(l, "xcfg")) {
            xcfg(); puts_("X_CFG ok"); kx(" cr1=0x", S_CR1); kx(" cr2=0x", S_CR2); kv(" pclk2_div=", ((RCC_CFGR >> 11) & 7u) == 4u ? 2u : 1u); endl();
        } else if (word_is(l, "xpoll")) {
            if (!on) { puts_("X_POLL fail no xcfg command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || !parse_u(&a, &v[2], 16) || !parse_u(&a, &v[3], 10) || v[2] > 0xFFu) {
                puts_("X_POLL fail usage: xpoll <n> <seed hex> <id hex> <card_every>"); endl(); continue;
            }
            xpoll(v[0], v[1], v[2], v[3]);
        } else if (word_is(l, "xoff")) {
            all_off(); puts_("X_OFF ok"); endl();
        } else { puts_("X_ERR unknown command"); endl(); }
    }
}
