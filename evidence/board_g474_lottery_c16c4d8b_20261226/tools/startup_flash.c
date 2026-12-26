// 플래시(0x08000000)에서 시작하는 G474 이미지의 벡터 표와 Reset 처리기(.data 복사, .bss 지움, main 호출): run_ka.sh 처럼 굽고 끝나면 원본을 되돌리는 실행용
#include <stdint.h>
extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _estack;
int main(void);
void Reset_Handler(void)
{
    uint32_t *s = &_sidata;
    for (uint32_t *d = &_sdata; d < &_edata; ) *d++ = *s++;
    for (uint32_t *d = &_sbss; d < &_ebss; ) *d++ = 0;
    main();
    for (;;) { }
}
static void Default_Handler(void) { for (;;) { } }
__attribute__((section(".isr_vector"), used))
const void *const vectors[16] = {
    &_estack, Reset_Handler, Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, 0, 0, 0, 0, Default_Handler, Default_Handler, 0, Default_Handler, Default_Handler,
};
