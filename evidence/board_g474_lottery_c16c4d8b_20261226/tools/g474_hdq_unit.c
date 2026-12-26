// NUCLEO-G474RE 의 USART1 을 한 선 반이중(HDSEL, PA9 열린 드레인)으로 두고 PC 의 공개 HDQ host(hdq_python, TI SLUA408A 의 UART 방법)가 쓰는 직렬 포트 동작(속도, 쓰기, 읽기, break)을 칩 HDQ 선 위에서 하드웨어로 해 주는 다리 펌웨어
/*
 * Built by build.sh (g474_flash.ld). VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Line: S0 (1.5 kOhm pull-up) = chip P0 (hdq_device.pe, open drain) = PA9, USART1_TX (AF7, DS12288 table 13) in single-wire
 * half-duplex mode (RM0440 40.5.15: TX and RX joined inside, so every byte sent comes back, as through the diode of the
 * adapter in hdq_python's README; TX released when idle: alternate function open drain). No swap.
 * This program decides nothing about HDQ: the PC's hdq.py chooses the bytes (FE for a 1, C0 for a 0) and reads the device's
 * bits from the bytes the USART receives (above F8: 1). It only does what a USB serial adapter does, with the receiver
 * running all the time into a buffer, so that no byte is lost while the VCP is busy.
 * Commands:
 *   hb <brr> <stop 1|2>   USART1 on: BRR kernel clocks a bit (2500 for 57600), 8 data bits, no parity  -> H_CFG ok brr= cr1= cr2= cr3=
 *   hw <hex>              sends the bytes back to back, then keeps receiving until 3 ms without a start bit (at most 200 ms)
 *     -> H_W sent=<n> buf=<bytes waiting in the buffer>
 *   hr <n>                takes up to n bytes from the buffer       -> H_R n=<k> fe=<of them> ne= ore= data=<hex>|-
 *   hbrk <ms>             break: the pin as an open-drain output, low for ms (at most 300), released, back to the USART. Whether
 *                         the receiver hears it (as a byte 00 with a framing error) is not stated by RM0440 9.3.10; hdq.py reads
 *                         one byte after the break and does not look at it  -> H_BRK ms= buf=
 *   hoff                  USART1 off, pins analog                   -> H_OFF ok
 * A command that fails answers "... fail <why>". Every wait has a limit.
 */
#include "common.h"

#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
#define G_BSRR(p)    REG((p) + 0x18)
/* USART1 (RM0440 2.2.2 memory map 0x4001 3800; registers 40.8.1 to 40.8.13) */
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
#define CR1_TE     (1u << 3)
#define CR1_RE     (1u << 2)
#define CR1_UE     1u
/* 40.8.3: STOP[1:0] bits 13:12, 10 = 2 stop bits */
#define CR2_STOP2  (2u << 12)
#define CR3_HDSEL  (1u << 3)
#define RQR_RXFRQ  (1u << 3)
#define ISR_FE     (1u << 1)
#define ISR_NE     (1u << 2)
#define ISR_ORE    (1u << 3)
#define ISR_RXNE   (1u << 5)
#define ISR_TC     (1u << 6)
#define ISR_TXE    (1u << 7)
#define ISR_BUSY   (1u << 16)
#define ISR_TEACK  (1u << 21)
#define ISR_REACK  (1u << 22)
#define ICR_ALL    (ISR_FE | ISR_NE | ISR_ORE | ISR_TC | 1u)

static int on;
static uint8_t buf[512], flg[512];
static uint32_t head, tail, ore_cnt;

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v) { puts_(k); puthex(v, 8); }

static void all_off(void)
{
    bus_pins_detach();
    RCC_APB2RSTR |= 1u << 14; RCC_APB2RSTR &= ~(1u << 14);
    on = 0; head = tail = 0;
}

/* one look at the receiver: a byte and its flags into the buffer (bit 0 FE, bit 1 NE); returns 1 when a byte came */
static int poll_rx(void)
{
    uint32_t s = U_ISR;
    if (s & ISR_ORE) { ore_cnt++; U_ICR = ISR_ORE; }
    if (!(s & ISR_RXNE)) return 0;
    U_ICR = s & (ISR_FE | ISR_NE);
    uint8_t v = (uint8_t)U_RDR;
    if (head - tail < sizeof buf) { buf[head % sizeof buf] = v; flg[head % sizeof buf] = (uint8_t)(((s >> 1) & 1u) | ((s >> 1) & 2u)); head++; }
    return 1;
}

static int hb(uint32_t brr, uint32_t stop2)
{
    all_off();
    RCC_CCIPR &= ~3u;
    U_BRR = brr;
    U_CR2 = stop2 ? CR2_STOP2 : 0;
    U_CR3 = CR3_HDSEL;
    U_CR1 = 0;
    U_CR1 |= CR1_UE;
    U_CR1 |= CR1_TE | CR1_RE;
    uint32_t t = cyc();
    while ((U_ISR & (ISR_TEACK | ISR_REACK)) != (ISR_TEACK | ISR_REACK)) if (cyc() - t > US_CYC(1000)) return 0;
    pin_od(GPIOA, 9, 1); pin_pull(GPIOA, 9, 0); pin_af(GPIOA, 9, 7); pin_mode(GPIOA, 9, 2);
    t = cyc(); while (cyc() - t < US_CYC(20)) { }
    U_RQR = RQR_RXFRQ;
    U_ICR = ICR_ALL;
    head = tail = 0; ore_cnt = 0;
    on = 1;
    return 1;
}

/* receive until q us without a byte and without a start bit in progress (BUSY, 40.8.10), at most limit us */
static void drain(uint32_t q, uint32_t limit)
{
    uint32_t t0 = cyc(), tl = cyc();
    while (cyc() - t0 < US_CYC(limit)) {
        if (poll_rx() || (U_ISR & ISR_BUSY)) tl = cyc();
        else if (cyc() - tl > US_CYC(q)) break;
    }
}

static int hexval(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }

int main(void)
{
    sys_init();
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;
    all_off();
    puts_("H_INIT ok usart1 half-duplex on pa9 for hdq, ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        while (!line_poll()) if (on) poll_rx();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[2];
        if (word_is(l, "hb")) {
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 10) || v[0] < 16u || v[0] > 65535u || v[1] < 1u || v[1] > 2u) { puts_("H_CFG fail usage: hb <brr> <stop 1|2>"); endl(); continue; }
            int ok = hb(v[0], v[1] == 2u);
            puts_(ok ? "H_CFG ok" : "H_CFG fail no TEACK or REACK");
            kv(" brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" cr3=0x", U_CR3); endl();
        } else if (word_is(l, "hw")) {
            uint32_t n = 0, bad = 0;
            if (!on) { puts_("H_W fail no hb command before"); endl(); continue; }
            static uint8_t tx[40];
            while (*a && *a != ' ') {
                int h = hexval(a[0]), lo = h < 0 ? -1 : hexval(a[1]);
                if (lo < 0 || n >= sizeof tx) { bad = 1; break; }
                tx[n++] = (uint8_t)(h << 4 | lo); a += 2;
            }
            if (bad || !n) { puts_("H_W fail usage: hw <hex bytes, 1..40>"); endl(); continue; }
            for (uint32_t i = 0; i < n && !bad; i++) {
                uint32_t t = cyc();
                while (!(U_ISR & ISR_TXE)) { poll_rx(); if (cyc() - t > US_CYC(10000)) { bad = 1; break; } }
                if (!bad) U_TDR = tx[i];
            }
            uint32_t t = cyc();
            while (!bad && !(U_ISR & ISR_TC)) { poll_rx(); if (cyc() - t > US_CYC(20000)) bad = 1; }
            if (bad) { puts_("H_W fail TXE or TC stays 0"); endl(); continue; }
            drain(3000, 200000);
            kv("H_W sent=", n); kv(" buf=", head - tail); endl();
        } else if (word_is(l, "hr")) {
            if (!on) { puts_("H_R fail no hb command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || v[0] > 40u) { puts_("H_R fail usage: hr <n 0..40>"); endl(); continue; }
            uint32_t k = 0, fe = 0, ne = 0;
            static uint8_t o[40];
            while (k < v[0] && tail != head) { o[k] = buf[tail % sizeof buf]; fe += flg[tail % sizeof buf] & 1u; ne += (flg[tail % sizeof buf] >> 1) & 1u; tail++; k++; }
            kv("H_R n=", k); kv(" fe=", fe); kv(" ne=", ne); kv(" ore=", ore_cnt); puts_(" data=");
            for (uint32_t i = 0; i < k; i++) puthex8(o[i]);
            if (!k) puts_("-");
            endl();
        } else if (word_is(l, "hbrk")) {
            if (!on) { puts_("H_BRK fail no hb command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || v[0] > 300u) { puts_("H_BRK fail usage: hbrk <ms 0..300>"); endl(); continue; }
            G_BSRR(GPIOA) = 1u << (9 + 16);
            pin_mode(GPIOA, 9, 1);
            uint32_t t = cyc();
            for (uint32_t i = 0; i < v[0]; i++) { while (cyc() - t < US_CYC(1000)) poll_rx(); t += US_CYC(1000); }
            G_BSRR(GPIOA) = 1u << 9;
            pin_mode(GPIOA, 9, 2);
            drain(3000, 50000);
            kv("H_BRK ms=", v[0]); kv(" buf=", head - tail); endl();
        } else if (word_is(l, "hoff")) {
            all_off(); puts_("H_OFF ok"); endl();
        } else { puts_("H_ERR unknown command"); endl(); }
    }
}
