// console.h 의 실제 쪽: LPUART1(ST-LINK 가상 직렬 포트, PA2/PA3, 115200 8N1, 8 글자 FIFO)로 줄을 받고 글자를 보냄. 설정은 startup.c 가 함
#ifndef CONSOLE_G474_H
#define CONSOLE_G474_H
#define LPU_REG(a) (*(volatile uint32_t *)(0x40008000u + (a)))
#define LPU_ISR LPU_REG(0x1C)
#define LPU_ICR LPU_REG(0x20)
#define LPU_RDR LPU_REG(0x24)
#define LPU_TDR LPU_REG(0x28)

static char con_line[LINE_SIZE];
static uint32_t con_len, con_there;

CON_FN int line_poll(void)
{
    if (LPU_ISR & (1u << 3)) LPU_ICR = 1u << 3;          /* ORE: an overrun loses characters, not the program */
    while (!con_there && (LPU_ISR & (1u << 5))) {        /* RXFNE */
        char c = (char)LPU_RDR;
        if (c == '\r' || c == '\n') { if (con_len) { con_line[con_len] = 0; con_there = 1; } }
        else if (con_len < LINE_SIZE - 1) con_line[con_len++] = c;
    }
    return con_there != 0;
}
CON_FN const char *line_get(void)
{
    while (!line_poll()) { }
    con_there = 0; con_len = 0;
    return con_line;
}
CON_FN void put_c(char c) { while (!(LPU_ISR & (1u << 7))) { } LPU_TDR = (uint8_t)c; }    /* TXFNF */
#endif
