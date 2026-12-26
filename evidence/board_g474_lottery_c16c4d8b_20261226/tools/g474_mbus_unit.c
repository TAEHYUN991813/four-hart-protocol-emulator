// NUCLEO-G474RE 의 USART1(8E1, SWAP, 수신 시간 초과 RTOR)로 칩 M-Bus slave(mbus.pe)에 libmbus 가 만든 telegram 을 보내고 답 byte 와 parity·framing·noise 플래그를 VCP 로 답하는 플래시 실행 펌웨어
/*
 * Built by build.sh (g474_flash.ld). VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Pins (DS12288 table 13, AF7 = USART1) with TX and RX swapped (CR2.SWAP): TX on PA10 (S1 = chip P1, the RX of mbus.pe,
 * push-pull), RX on PA9 (S0 = chip P0, the TX of mbus.pe). Every pin of the shared lines is analog at the start, after
 * moff and before a new mb command.
 * Commands:
 *   mb <brr>              USART1 on: 8 data bits + parity (M = 01, PCE = 1), even parity, 1 stop bit, FIFO off, receiver
 *                         timeout 22 bit times (RTOEN, RTOR)  -> MB_CFG ok brr=.. cr1=0x.. cr2=0x.. rtor=0x.. isr=0x..
 *   mreq <e|o> <hex>      sends the bytes <hex> as they are (the telegram with its check sum, made on the PC), with even
 *                         parity (e) or, as a planted fault, odd parity (o); then receives until the receiver timeout after
 *                         the last byte, or 150 ms without a first byte (a slave answers within 330 bit times + 50 ms, M-Bus p.25: 84 ms at 9600)
 *     -> MB_RESP sent=<bytes> par=<e|o> got=<bytes> pe= fe= ne= ore= rto= wait_us=<end of the request (TC) to the first
 *        byte read> data=<answer hex>|-
 *   mstat                 -> MB_STAT brr=.. cr1=0x.. cr2=0x.. isr=0x.. on=..
 *   moff                  USART1 off, pins analog  -> MB_OFF ok
 * A command that fails answers "... fail <why>". Every wait has a limit. The PC script and the judge decode the answer.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
/* GPIO bit set/reset register (RM0440 9.4.7) */
#define G_BSRR(p)    REG((p) + 0x18)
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
/* 40.8.1: M[1:0] = 01 (M0): 9 bits after the start bit, with PCE = 1 the 9th is the parity (Table 376); PS = 0 even, 1 odd */
#define CR1_M0     (1u << 12)
#define CR1_PCE    (1u << 10)
#define CR1_PS     (1u << 9)
#define CR1_TE     (1u << 3)
#define CR1_RE     (1u << 2)
#define CR1_UE     1u
/* 40.8.3: STOP[1:0] = 00 (one stop bit), RTOEN bit 23, SWAP bit 15 */
#define CR2_RTOEN  (1u << 23)
#define CR2_SWAP   (1u << 15)
/* 40.5.11: the receiver timeout counts bit times of silence after the stop bit; a telegram has no pauses (M-Bus p.21) */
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

static int wait_ack(void)
{
    uint32_t t = cyc();
    while ((U_ISR & (ISR_TEACK | ISR_REACK)) != (ISR_TEACK | ISR_REACK)) if (cyc() - t > US_CYC(1000)) return 0;
    return 1;
}

static int mb_cfg(uint32_t brr)
{
    all_off();
    /* USART1SEL = 00: PCLK2 (7.4.26) */
    RCC_CCIPR &= ~3u;
    /* OVER8 = 0: BRR = kernel clocks a bit (40.5.7) */
    U_BRR = brr;
    U_CR2 = CR2_SWAP | CR2_RTOEN;
    U_CR3 = 0;
    U_RTOR = RTO_BITS;
    /* the bits above are written with UE = 0, TE and RE after UE (40.5.5) */
    U_CR1 = CR1_M0 | CR1_PCE;
    U_CR1 |= CR1_UE;
    U_CR1 |= CR1_TE | CR1_RE;
    if (!wait_ack()) return 0;
    /* TX idles high now (40.5.5): PA10 push-pull, medium speed (9.4.2, 9.4.3), AF7; PA9 AF7 */
    pin_od(GPIOA, 10, 0); G_OSPEEDR(GPIOA) = (G_OSPEEDR(GPIOA) & ~(3u << 20)) | (1u << 20);
    pin_af(GPIOA, 10, 7); pin_mode(GPIOA, 10, 2);
    pin_af(GPIOA, 9, 7); pin_mode(GPIOA, 9, 2);
    /* a pin that leaves analog while its line is high can make a false edge: wait 20 us, then drop what came */
    uint32_t t = cyc(); while (cyc() - t < US_CYC(20)) { }
    U_RQR = RQR_RXFRQ;
    U_ICR = ICR_ALL;
    mb_on = 1;
    return 1;
}

/* PS is written only with UE = 0 (40.8.1); the transmitter idles high while UE = 0 is not driven: the TX pin goes to a GPIO
   high output for the change, so the line stays at mark */
static int set_parity(int odd)
{
    if (!!(U_CR1 & CR1_PS) == odd) return 1;
    G_BSRR(GPIOA) = 1u << 10;
    pin_mode(GPIOA, 10, 1);
    U_CR1 &= ~CR1_UE;
    if (odd) U_CR1 |= CR1_PS; else U_CR1 &= ~CR1_PS;
    U_CR1 |= CR1_UE;
    int ok = wait_ack();
    pin_mode(GPIOA, 10, 2);
    U_RQR = RQR_RXFRQ;
    U_ICR = ICR_ALL;
    return ok;
}

static int hexval(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }

static void mreq(int odd, const uint8_t *tx, uint32_t n)
{
    uint32_t i, got = 0, pe = 0, fe = 0, ne = 0, ore = 0, rto = 0, wait_us = 0, t, t_tc;
    if (!set_parity(odd)) { puts_("MB_RESP fail no TEACK or REACK after the parity change"); endl(); return; }
    U_RQR = RQR_RXFRQ;
    U_ICR = ICR_ALL;
    for (i = 0; i < n; i++) {
        t = cyc();
        while (!(U_ISR & ISR_TXE)) if (cyc() - t > US_CYC(10000)) { puts_("MB_RESP fail TXE stays 0"); endl(); return; }
        U_TDR = tx[i];
    }
    t = cyc();
    while (!(U_ISR & ISR_TC)) if (cyc() - t > US_CYC(10000)) { puts_("MB_RESP fail TC stays 0"); endl(); return; }
    t_tc = cyc();
    /* the receiver is on while the request goes out: RX is S0, the chip's TX, which stays at mark; drop anything seen */
    U_RQR = RQR_RXFRQ;
    U_ICR = ICR_ALL;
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
        if (!got && now - t_tc > US_CYC(150000)) break;
        if (now - t_tc > US_CYC(900000)) break;
    }
    uint32_t m = got < sizeof rx_v ? got : sizeof rx_v;
    kv("MB_RESP sent=", n); puts_(odd ? " par=o" : " par=e"); kv(" got=", got);
    kv(" pe=", pe); kv(" fe=", fe); kv(" ne=", ne); kv(" ore=", ore); kv(" rto=", rto); kv(" wait_us=", wait_us);
    puts_(" data="); for (i = 0; i < m; i++) puthex8(rx_v[i]); if (!m) puts_("-");
    endl();
}

int main(void)
{
    sys_init();
    /* USART1EN (7.4.19) */
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;
    all_off();
    puts_("MB_INIT ok usart1 8e1 tx pa10 rx pa9 (swap), ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v;
        if (word_is(l, "mb")) {
            if (!parse_u(&a, &v, 10) || v < 16u || v > 65535u) { puts_("MB_CFG fail usage: mb <brr 16..65535>"); endl(); continue; }
            int ok = mb_cfg(v);
            puts_(ok ? "MB_CFG ok" : "MB_CFG fail no TEACK or REACK");
            kv(" brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" rtor=0x", U_RTOR); kx(" isr=0x", U_ISR); endl();
        } else if (word_is(l, "mreq")) {
            uint8_t req[44];
            uint32_t n = 0;
            int bad = 0, odd = 0;
            if (!mb_on) { puts_("MB_RESP fail no mb command before"); endl(); continue; }
            if (*a == 'o') odd = 1; else if (*a != 'e') bad = 1;
            a = next_word(a);
            while (!bad && *a && *a != ' ') {
                int h = hexval(a[0]), lo = h < 0 ? -1 : hexval(a[1]);
                if (lo < 0 || n >= sizeof req) { bad = 1; break; }
                req[n++] = (uint8_t)(h << 4 | lo); a += 2;
            }
            if (bad || n < 1) { puts_("MB_RESP fail usage: mreq <e|o> <hex bytes, 1..44>"); endl(); continue; }
            mreq(odd, req, n);
        } else if (word_is(l, "mstat")) {
            kv("MB_STAT brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" isr=0x", U_ISR); kv(" on=", (uint32_t)mb_on); endl();
        } else if (word_is(l, "moff")) {
            all_off(); puts_("MB_OFF ok"); endl();
        } else { puts_("MB_ERR unknown command"); endl(); }
    }
}
