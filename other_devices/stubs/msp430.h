/* The few MSP430 registers the RodentDBS pulse code uses, as ordinary variables. */
#pragma once
#include <stdint.h>
#define __interrupt
#define BIT0 1
#define BIT1 2
#define BIT2 4
#define BIT3 8
#define BIT4 16
#define BIT5 32
#define BIT6 64
#define BIT7 128
#define WDTPW 0
#define WDTHOLD 0
#define CALBC1_8MHZ 0
#define CALDCO_8MHZ 0
#define LFXT1S_2 0
#define DIVS_3 0
#define TASSEL_2 0x200
#define MC_1 0x10
#define MC_2 0x20
#define CCIE 0x10
#define OUTMOD_7 0xE0
#define CPUOFF 0x10
#define GIE 8
extern volatile uint16_t WDTCTL, BCSCTL1, DCOCTL, BCSCTL2, BCSCTL3, P1DIR, P2DIR, P3DIR, P1OUT, P2OUT, P3OUT, P2SEL, P2SEL2,
	TA0CTL, TA0CCR0, TA0CCTL0, TA1CTL, TA1CCR0, TA1CCTL0, TA1CCR2, TA1CCTL2;
#define CCR0 TA0CCR0
uint16_t fake_ta0r(void);   /* the free-running timer count; only the fixed copy reads it */
#define TA0R fake_ta0r()
void fake_sleep(void);
#define __bis_SR_register(x) fake_sleep()
#define __bic_SR_register_on_exit(x) ((void)0)
