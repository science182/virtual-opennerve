/* Runs the unmodified MiniStiMo main.c with a stand-in for the Cypress library. Times in microseconds. */
#include <math.h>
#include <setjmp.h>
#include <string.h>
#include "project.h"
uint8 fake_sflash[4 * CY_SFLASH_SIZEOF_USERROW];
uint32 fake_route[2];
CYBLE_CONN_HANDLE_T cyBle_connHandle;
static CYBLE_GAPP_DISC_DATA_T adv;
CYBLE_GAPP_DISC_MODE_INFO_T cyBle_discoveryModeInfo = {&adv, 0};
int fw_main(void);

static jmp_buf done;
static double now, end, next_pulse = INFINITY, *rows;
static int n, max, mode[2], idac, next_write, writes;
static uint32 match;
static const double *plan;      /* rows of: time, which setting, value */
static void (*isr)(void), (*callback)(uint32, void *);
static uint8 shown[6][4];       /* what a phone would read back */

static int side(int e) {        /* +1: on the current source, 0: grounded, 9: anything else */
	uint32 route = fake_route[e] >> (4 * e) & 0xF;
	return route == 6 && mode[e] == 0 ? 1 : route == 0 && mode[e] == 6 ? 0 : 9;
}
static void record(void) {
	double r[4] = {now, side(0), side(1), idac};
	if (n && !memcmp(rows + 4 * n - 3, r + 1, 3 * sizeof(double))) return;
	if (n < max) memcpy(rows + 4 * n++, r, sizeof r);
}
void CyDelayUs(uint16 us) { record(); now += us; }
void CyBle_ProcessEvents(void) {                                    /* one turn of the main loop: go to the next event */
	double write = next_write < writes ? plan[3 * next_write] : INFINITY, t = fmin(write, next_pulse);
	if (t > end) longjmp(done, 1);
	now = fmax(now, t);
	if (t == write) {
		const double *p = plan + 3 * next_write++;
		uint8 v[2] = {(uint8)(int)p[2], (uint8)((int)p[2] >> 8)};
		CYBLE_GATTS_WRITE_REQ_PARAM_T w = {{0, 0}, {{v, p[1] == 1 ? 2 : 1, 2}, (uint16)p[1]}};
		callback(CYBLE_EVT_GATTS_WRITE_REQ, &w);
	} else { next_pulse = now + (match + 1) * 1e6 / 32768; isr(); record(); }
}
void Electrode_0_SetDriveMode(int m) { mode[0] = m; }
void Electrode_1_SetDriveMode(int m) { mode[1] = m; }
void Electrode_0_Write(int v) { (void)v; }
void Electrode_1_Write(int v) { (void)v; }
void IDAC_1_SetValue(uint32 v) { record(); idac = (int)v; record(); }
void IDAC_1_Start(void) {}
void IDAC_1_Sleep(void) {}
void IDAC_1_Wakeup(void) {}
void LED_Write(int v) { (void)v; }
void LED2_Write(int v) { (void)v; }
void isr_1_StartEx(void (*f)(void)) { isr = f; }
void isr_1_SetPriority(int p) { (void)p; }
void CySysWdtDisable(uint32 m) { if (m & 1) next_pulse = INFINITY; }
void CySysWdtEnable(uint32 m) { if (m & 1) next_pulse = now + (match + 1) * 1e6 / 32768; }
void CySysWdtWriteMatch(uint32 c, uint32 v) { if (c == 0) match = v; }
void CySysWdtClearInterrupt(uint32 m) { (void)m; }
void CySysWdtWriteMode(uint32 c, uint32 m) { (void)c; (void)m; }
void CySysWdtWriteToggleBit(uint32 b) { (void)b; }
void CySysWdtWriteClearOnMatch(uint32 c, uint32 v) { (void)c; (void)v; }
uint32 CySysWdtReadEnabledStatus(uint32 c) { (void)c; return 1; }
uint32 CySysWdtGetInterruptSource(void) { return CY_SYS_WDT_COUNTER0_INT; }
uint32 CySysSFlashWriteUserRow(uint32 row, const uint8 *d) { memcpy(fake_sflash + row * CY_SFLASH_SIZEOF_USERROW, d, CY_SFLASH_SIZEOF_USERROW); return 0; }
int CyBle_Start(void (*f)(uint32, void *)) { callback = f; f(CYBLE_EVT_STACK_ON, 0); return 0; }
int CyBle_GetState(void) { return 0; }
int CyBle_GetBleSsState(void) { return CYBLE_BLESS_STATE_EVENT_CLOSE; }
int CyBle_GappStartAdvertisement(int x) { (void)x; return 0; }
int CyBle_GattsWriteAttributeValue(CYBLE_GATT_HANDLE_VALUE_PAIR_T *p, uint16 o, CYBLE_CONN_HANDLE_T *c, uint8 f) {
	(void)o; (void)c; (void)f; memcpy(shown[p->attrHandle], p->value.val, p->value.len); return 0; }
int CyBle_GapUpdateAdvData(CYBLE_GAPP_DISC_DATA_T *a, void *s) { (void)a; (void)s; return 0; }
void CyBle_EnterLPM(int x) { (void)x; }
void CyBle_GattsWriteRsp(CYBLE_CONN_HANDLE_T c) { (void)c; }
void CyBle_GetBleClockCfgParam(CYBLE_BLESS_CLK_CFG_PARAMS_T *c) { (void)c; }
void CyBle_SetBleClockCfgParam(CYBLE_BLESS_CLK_CFG_PARAMS_T *c) { (void)c; }
uint8 CyEnterCriticalSection(void) { return 0; }
void CyExitCriticalSection(uint8 s) { (void)s; }
void CySysPmDeepSleep(void) {}
void CySysPmSleep(void) {}
void CySysClkWriteHfclkDirect(int x) { (void)x; }
void CySysClkImoStop(void) {}
void CySysClkImoStart(void) {}
void CySysClkIloStop(void) {}
void CySysClkWriteEcoDiv(int x) { (void)x; }

/* flash: 512 bytes, kept by the caller between power-ups. Rows out: time, electrode 1, electrode 2, current setting. */
int ms_run(double us, const double *plan_in, int count, uint8 *flash, uint8 *readback, double *out, int size) {
	memcpy(fake_sflash, flash, sizeof fake_sflash);
	end = us; plan = plan_in; writes = count; rows = out; max = size;
	if (!setjmp(done)) fw_main();
	memcpy(flash, fake_sflash, sizeof fake_sflash);
	memcpy(readback, shown, sizeof shown);
	return n;
}
