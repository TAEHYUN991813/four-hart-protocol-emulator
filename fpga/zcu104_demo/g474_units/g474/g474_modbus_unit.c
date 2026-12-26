// NUCLEO-G474RE 의 USART1(8E1, SWAP, 수신 시간 초과 RTOR)과 CRC 장치(다항식 0x8005, 입출력 반사)로 칩 Modbus RTU slave 에 요청을 보내고 응답·플래그·CRC 를 VCP 로 답하는 플래시 실행 펌웨어
/*
 * Built by build_dmx_modbus.sh (g474_flash.ld), written by run_units.sh. VCP (LPUART1, 115200 8N1): one command a line, one
 * answer line a command, CR LF.
 * Pins (DS12288 table 13, AF7 = USART1) with TX and RX swapped (CR2.SWAP): TX on PA10 (S1 = chip P1, modbus.pe RX,
 * push-pull), RX on PA9 (S0 = chip P0, modbus.pe TX). Every pin of the shared lines is analog at the start, after moff
 * and before a new mb command.
 * Commands:
 *   mb <brr>                        USART1 on: 8 data bits + even parity (M = 01, PCE = 1), 1 stop bit, FIFO off, receiver
 *                                   timeout 22 bit times (RTOEN, RTOR); CRC unit: 16-bit polynomial 0x8005, input reversed
 *                                   by byte, output reversed, initial 0xFFFF (the CRC of Modbus 6.2.2)
 *                                   -> M_CFG ok brr=.. cr1=0x.. cr2=0x.. rtor=0x.. crc_chk=<CRC of "123456789", 4B37 expected> isr=0x..
 *   mreq <badbit 0..16> <hex>       sends the bytes <hex> and their CRC from the CRC unit, low byte first; badbit k > 0 inverts
 *                                   bit k - 1 of the CRC (a frame the slave must drop). Then receives until the receiver
 *                                   timeout after the last byte, or 200 ms without a first byte.
 *     -> M_RESP sent=<bytes> crc=<sent CRC hex> got=<bytes> crc_ok=<CRC unit over the response is 0> pe= fe= ne= ore= rto=
 *        wait_us=<end of the request (TC) to the first byte read> data=<response hex>|-
 *   mstat                           -> M_STAT brr=.. cr1=0x.. cr2=0x.. isr=0x.. on=..
 *   moff                            USART1 off, pins analog                                     -> M_OFF ok
 * A command that fails answers "... fail <why>". Every wait has a limit.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.14, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_AHB1ENR  REG(RCC + 0x48)
#define RCC_APB2ENR  REG(RCC + 0x60)
/* CRC unit (RM0440 2.2.2 memory map 0x4002 3000; registers 16.4.1 to 16.4.5) */
#define CRC_BASE 0x40023000u
#define CRC_DR   REG(CRC_BASE + 0x00)
#define CRC_DR8  (*(volatile uint8_t *)(CRC_BASE + 0x00))
#define CRC_CR   REG(CRC_BASE + 0x08)
#define CRC_INIT REG(CRC_BASE + 0x10)
#define CRC_POL  REG(CRC_BASE + 0x14)
/* 16.4.3: REV_OUT bit 7, REV_IN[1:0] = 01 (by byte) bits 6:5, POLYSIZE[1:0] = 01 (16 bits) bits 4:3, RESET bit 0 */
#define CRCCR_MODBUS ((1u << 7) | (1u << 5) | (1u << 3))
#define CRCCR_RESET  1u
/* USART1 (RM0440 2.2.2 memory map 0x4001 3800; registers 40.8.1 to 40.8.13) */
#define USART1 0x40013800u
#define U_CR1  REG(USART1 + 0x00)
#define U_CR2  REG(USART1 + 0x04)
#define U_CR3  REG(USART1 + 0x08)
#define U_BRR  REG(USART1 + 0x0C)
#define U_RTOR REG(USART1 + 0x14)
#define U_RQR  REG(USART1 + 0x18)
#define U_ISR  REG(USART1 + 0x1C)
#define U_ICR  REG(USART1 + 0x20)
#define U_RDR  REG(USART1 + 0x24)
#define U_TDR  REG(USART1 + 0x28)
/* 40.8.1: M[1:0] = 01 (M0): 9 bits after the start bit, with PCE = 1 the 9th is the parity (Table 376); PS = 0: even */
#define CR1_M0     (1u << 12)
#define CR1_PCE    (1u << 10)
#define CR1_TE     (1u << 3)
#define CR1_RE     (1u << 2)
#define CR1_UE     1u
/* 40.8.3: STOP[1:0] = 00 (one stop bit), RTOEN bit 23, SWAP bit 15 */
#define CR2_RTOEN  (1u << 23)
#define CR2_SWAP   (1u << 15)
/* 40.5.11: the end of a Modbus/RTU block is a silence of about 2 characters, for example 22 bit times, in RTO */
#define RTO_BITS   22u
/* 40.8.8 */
#define RQR_RXFRQ  (1u << 3)
/* 40.8.10 (FIFO off); PE, FE, NE, ORE, TC, RTOF have the same places in ICR (40.8.11: RTOCF bit 11) */
#define ISR_PE     1u
#define ISR_FE     (1u << 1)
#define ISR_NE     (1u << 2)
#define ISR_ORE    (1u << 3)
#define ISR_RXNE   (1u << 5)
#define ISR_TC     (1u << 6)
#define ISR_TXE    (1u << 7)
#define ISR_RTOF   (1u << 11)
#define ISR_TEACK  (1u << 21)
#define ISR_REACK  (1u << 22)
#define ICR_ALL    (ISR_PE | ISR_FE | ISR_NE | ISR_ORE | ISR_TC | ISR_RTOF)

static int mb_on;
static uint8_t rx_v[256];

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v) { puts_(k); puthex(v, 8); }

static void all_off(void)
{
    bus_pins_detach();
    /* USART1RST (7.4.13) */
    RCC_APB2RSTR |= 1u << 14; RCC_APB2RSTR &= ~(1u << 14);
    mb_on = 0;
}

/* CRC of n bytes by the CRC unit: RESET loads CRC_INIT (16.4.3), each byte written to CRC_DR as a byte (16.3.3) */
static uint32_t crc16(const uint8_t *d, uint32_t n)
{
    CRC_CR = CRCCR_MODBUS | CRCCR_RESET;
    for (uint32_t i = 0; i < n; i++) CRC_DR8 = d[i];
    return CRC_DR & 0xFFFFu;
}

static int mb_cfg(uint32_t brr)
{
    all_off();
    /* the polynomial is changed with no calculation going on (16.3.3) */
    CRC_CR = CRCCR_MODBUS;
    CRC_POL = 0x8005u;
    CRC_INIT = 0xFFFFu;
    /* USART1SEL = 00: PCLK2 (7.4.26) */
    RCC_CCIPR &= ~3u;
    /* OVER8 = 0: BRR = kernel clocks a bit (40.5.7) */
    U_BRR = brr;
    U_CR2 = CR2_SWAP | CR2_RTOEN;
    U_CR3 = 0;
    /* RTO counts bit times from the end of the stop bit (40.5.16, 40.8.7) */
    U_RTOR = RTO_BITS;
    /* the bits above are written with UE = 0, TE and RE after UE (40.5.5) */
    U_CR1 = CR1_M0 | CR1_PCE;
    U_CR1 |= CR1_UE;
    U_CR1 |= CR1_TE | CR1_RE;
    uint32_t t = cyc();
    while ((U_ISR & (ISR_TEACK | ISR_REACK)) != (ISR_TEACK | ISR_REACK)) if (cyc() - t > US_CYC(1000)) return 0;
    /* TX idles high now (40.5.5): PA10 push-pull, medium speed (9.4.2, 9.4.3), AF7; PA9 AF7 */
    pin_od(GPIOA, 10, 0); G_OSPEEDR(GPIOA) = (G_OSPEEDR(GPIOA) & ~(3u << 20)) | (1u << 20);
    pin_af(GPIOA, 10, 7); pin_mode(GPIOA, 10, 2);
    pin_af(GPIOA, 9, 7); pin_mode(GPIOA, 9, 2);
    /* a pin that leaves analog while its line is high can make a false edge: wait 20 us, then drop what came */
    t = cyc(); while (cyc() - t < US_CYC(20)) { }
    U_RQR = RQR_RXFRQ;
    U_ICR = ICR_ALL;
    mb_on = 1;
    return 1;
}

static int hexval(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }

static void mreq(uint32_t badbit, const uint8_t *req, uint32_t n)
{
    uint8_t tx[42];
    uint32_t i, crc, got = 0, pe = 0, fe = 0, ne = 0, ore = 0, rto = 0, wait_us = 0, t, t_tc;
    for (i = 0; i < n; i++) tx[i] = req[i];
    crc = crc16(req, n);
    if (badbit) crc ^= 1u << (badbit - 1);
    tx[n] = (uint8_t)crc; tx[n + 1] = (uint8_t)(crc >> 8);
    U_RQR = RQR_RXFRQ;
    U_ICR = ICR_ALL;
    for (i = 0; i < n + 2; i++) {
        t = cyc();
        while (!(U_ISR & ISR_TXE)) if (cyc() - t > US_CYC(10000)) { puts_("M_RESP fail TXE stays 0"); endl(); return; }
        U_TDR = tx[i];
    }
    t = cyc();
    while (!(U_ISR & ISR_TC)) if (cyc() - t > US_CYC(10000)) { puts_("M_RESP fail TC stays 0"); endl(); return; }
    t_tc = cyc();
    U_ICR = ISR_RTOF | ISR_TC;
    for (;;) {
        uint32_t s = U_ISR, now = cyc();
        if (s & ISR_ORE) { ore++; U_ICR = ISR_ORE; }
        if (s & ISR_RXNE) {
            /* the flags belong to the byte in RDR: cleared before it is read; RTOF cleared so that it marks the silence after this byte */
            pe += s & 1u; fe += (s >> 1) & 1u; ne += (s >> 2) & 1u;
            U_ICR = (s & (ISR_PE | ISR_FE | ISR_NE)) | ISR_RTOF;
            uint8_t v = (uint8_t)U_RDR;
            if (!got) wait_us = (now - t_tc) / (SYSCLK_HZ / 1000000u);
            if (got < sizeof rx_v) rx_v[got] = v;
            got++;
            continue;
        }
        if (got && (s & ISR_RTOF)) { rto = 1; break; }
        if (!got && now - t_tc > US_CYC(200000)) break;
        if (now - t_tc > US_CYC(500000)) break;
    }
    uint32_t m = got < sizeof rx_v ? got : sizeof rx_v;
    kv("M_RESP sent=", n + 2); puts_(" crc="); puthex(crc, 4); kv(" got=", got);
    kv(" crc_ok=", (uint32_t)(m >= 3 && crc16(rx_v, m) == 0));
    kv(" pe=", pe); kv(" fe=", fe); kv(" ne=", ne); kv(" ore=", ore); kv(" rto=", rto); kv(" wait_us=", wait_us);
    puts_(" data="); for (i = 0; i < m; i++) puthex8(rx_v[i]); if (!m) puts_("-");
    endl();
}

int main(void)
{
    sys_init();
    /* USART1EN (7.4.19), CRCEN (7.4.14) */
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;
    RCC_AHB1ENR |= 1u << 12; (void)RCC_AHB1ENR;
    all_off();
    puts_("M_INIT ok usart1 8e1 tx pa10 rx pa9 (swap), crc unit, ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[2];
        if (word_is(l, "mb")) {
            if (!parse_u(&a, &v[0], 10) || v[0] < 16u || v[0] > 65535u) { puts_("M_CFG fail usage: mb <brr 16..65535>"); endl(); continue; }
            int ok = mb_cfg(v[0]);
            static const uint8_t chk[9] = {'1', '2', '3', '4', '5', '6', '7', '8', '9'};
            puts_(ok ? "M_CFG ok" : "M_CFG fail no TEACK or REACK");
            kv(" brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" rtor=0x", U_RTOR);
            puts_(" crc_chk="); puthex(crc16(chk, 9), 4); kx(" isr=0x", U_ISR); endl();
        } else if (word_is(l, "mreq")) {
            uint8_t req[40];
            uint32_t n = 0;
            int bad = 0;
            if (!mb_on) { puts_("M_RESP fail no mb command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || v[0] > 16u) bad = 1;
            a = skip_sp(a);
            while (!bad && *a && *a != ' ') {
                int h = hexval(a[0]), lo = h < 0 ? -1 : hexval(a[1]);
                if (lo < 0 || n >= sizeof req) { bad = 1; break; }
                req[n++] = (uint8_t)(h << 4 | lo); a += 2;
            }
            if (bad || n < 2) { puts_("M_RESP fail usage: mreq <badbit 0..16> <hex bytes, 2..40, no CRC>"); endl(); continue; }
            mreq(v[0], req, n);
        } else if (word_is(l, "mstat")) {
            kv("M_STAT brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" isr=0x", U_ISR); kv(" on=", (uint32_t)mb_on); endl();
        } else if (word_is(l, "moff")) {
            all_off(); puts_("M_OFF ok"); endl();
        } else { puts_("M_ERR unknown command"); endl(); }
    }
}
