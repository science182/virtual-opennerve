/* Runs the unmodified RodentDBS Main.c, SwitchMatrix.c and CurrentSource.c. Only the radio chip, the battery check and the
 * I2C link are stand-ins. Times are whole microseconds; the timer runs at 1 MHz, as the firmware sets it up. */
#include <setjmp.h>
#include <string.h>
#include "SwitchMatrix.h"
#include "NFCInterface.h"
volatile uint16_t WDTCTL, BCSCTL1, DCOCTL, BCSCTL2, BCSCTL3, P1DIR, P2DIR, P3DIR, P1OUT, P2OUT, P3OUT, P2SEL, P2SEL2,
	TA0CTL, TA0CCR0, TA0CCTL0, TA1CTL, TA1CCR0, TA1CCTL0, TA1CCR2, TA1CCTL2;
int BatteryVoltage, i2c_debug_flag;
volatile int RF430InterruptTriggered;
void fw_main(void), Timer_A0_ISR(void), MasterClockISR(void);

#define I2C_US 290      /* 3 bytes at 100 kHz. The result doesn't depend on it: every arrival time is tried. */
static jmp_buf done;
static double now, end, *rows;
static int n, max, next_update, updates, current;
static const double *plan;      /* rows of: time, enabled, period, amplitude, pulse width, jitter */
static StimParams_t stored;

static void record(void) {
	double r[3] = {now, P1OUT & 0xF, current};
	if (n && rows[3 * n - 2] == r[1] && rows[3 * n - 1] == r[2]) return;
	if (n < max) memcpy(rows + 3 * n++, r, sizeof r);
}
static void pass(int us) {
	while (us--) {
		now++;
		record();
		if (now > end) longjmp(done, 1);
		if ((TA0CCTL0 & CCIE) && (uint16_t)now == TA0CCR0) Timer_A0_ISR();
		if (TA1CCTL0 && (long)now % 1000 == 0) MasterClockISR();
		if (next_update < updates && now >= plan[6 * next_update]) {
			const double *p = plan + 6 * next_update++;
			stored = (StimParams_t){p[1], p[2], p[3], p[4], p[5]};
			RF430InterruptTriggered = 1;
		}
		record();
	}
}
uint16_t fake_ta0r(void) { return (uint16_t)now; }
void fake_sleep(void) { do pass(1); while ((long)now % 1000 && !RF430InterruptTriggered); }
void I2CSetup(void) {}
void BatteryStatusSetup(void) {}
void CheckBattery(void) { DeviceData.Status.BatteryVoltage = 700; }
void NFCInterfaceSetup(void) { stored = *(StimParams_t *)&DeviceData.StimParams; }
void ClearNFCInterrupts(void) { pass(I2C_US); }
int UpdateDeviceStatus(void) { pass(I2C_US); return 0; }
int ReadDeviceParams(StimParams_t *p) { pass(I2C_US); *p = stored; return 0; }
void InitializeI2CSlave(unsigned char a) { (void)a; }
void WriteRegister_ByteAddress(unsigned char reg, unsigned char value) { pass(I2C_US); if (reg == 0xF8) current = value & 0x7F; }

/* Rows out: time, switch pins, current setting. */
int rd_run(double us, const double *updates_in, int count, double *out, int size) {
	end = us; plan = updates_in; updates = count; rows = out; max = size;
	if (!setjmp(done)) fw_main();
	return n;
}
