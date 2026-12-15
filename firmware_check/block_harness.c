/* Nerve-block mode: the pulse timer (TIM3) and the sine timer (TIM4) run together and share the converter's I2C link.
 * Times are whole microseconds. nb_delay sets how long the
 * pulse interrupt computes before it writes; the sine interrupt has the same priority, so it has to wait for it. */
#define NERVE_BLOCK
#include "stim_harness.c"

typedef struct { int unused; } I2C_HandleTypeDef;
#define I2C_MEMADD_SIZE_8BIT 1
#define HAL_I2C_STATE_READY 32
#define DAC8050x_DEVICE_ADDR_AGND 0x90        /* not checked here */

/* I2C2 timing register 0x00F07BFF at 160 MHz: at least (256 + 124) / 160 = 2.375 us per bit. In HAL_I2C_Mem_Write_IT the
 * data bytes are read from the caller's buffer only after the device and register address (18 bits) have gone out. */
#define PICKUP_US 43
#define DONE_US   88
I2C_HandleTypeDef hi2c2;
extern bool vnsb_en;
extern SineWave_t sineWave;
static double now_us, sent_us = -1e9, pulse_cost_us, cpu_us;
void nb_delay(double us) { pulse_cost_us = us; }
static bool waiting;
static uint8_t link_reg, wanted[2], *link_data;
static int sent, dropped, mixed_up;

static void link_step(void) {
	if (!waiting || now_us < sent_us + PICKUP_US) return;
	waiting = false;
	mixed_up += memcmp(wanted, link_data, 2) != 0;
	memcpy(dac_reg[link_reg], link_data, 2);
}
HAL_StatusTypeDef HAL_I2C_Mem_Write_IT(I2C_HandleTypeDef *h, uint16_t dev, uint16_t reg, uint16_t size, uint8_t *data, uint16_t n) {
	(void)h; (void)dev; (void)size; (void)n;
	if (cpu_us < sent_us + DONE_US) { dropped++; return HAL_BUSY; }
	sent++;
	sent_us = cpu_us; waiting = true; link_reg = (uint8_t)reg; link_data = data;
	memcpy(wanted, data, 2);
	return HAL_OK;
}
int HAL_I2C_GetState(I2C_HandleTypeDef *h) { (void)h; return cpu_us < sent_us + DONE_US ? 0 : HAL_I2C_STATE_READY; }
#include "dac_write.inc"
#ifndef HAS_CALLBACK
static void HAL_I2C_MemTxCpltCallback(I2C_HandleTypeDef *h) { (void)h; }
#endif
static bool told = true;                     /* the driver has reported the end of the last update */
void nb_link(int *n) { n[0] = sent; n[1] = dropped; n[2] = mixed_up; }

static double until(uint32_t cnt, uint32_t at, uint32_t period) { return at > cnt ? at - cnt : (double)at + period - cnt; }

/* Same order as HAL_TIM_IRQHandler: channel 1, channel 2, then the end of the period. */
static void tick_pulse(void) {
	cpu_us = fmax(cpu_us, now_us) + (htim3.CNT == htim3.CCR[0] ? pulse_cost_us : 0);
	if (htim3.CNT == htim3.CCR[0] && running[1]) app_func_stim_stim1_cb(TO_LOW);
	if (htim3.CNT == htim3.CCR[1] && running[2]) app_func_stim_stim1_cb(BEFORE_HIGH);
	if (htim3.CNT == 0) app_func_stim_stim1_cb(TO_HIGH);
}
static void tick_sine(void) {
	uint32_t next = htim4.CCR[1];
	cpu_us = fmax(cpu_us, now_us);
	if (htim4.CNT == htim4.CCR[0]) app_func_stim_sine_cb(POLR_NEG);
	if (htim4.CNT == next) app_func_stim_sine_cb(AMP);
	if (htim4.CNT == 0) app_func_stim_sine_cb(POLR_POS);
}

int nb_run(bool block, double us, double *rows, int max) {
	vnsb_en = block;
	if (!app_mode_therapy_start()) return 0;
	int n = 0;
	double start = now_us;
	while (now_us - start < us && n < max) {
		double r[10];
		snapshot(now_us - start, r);
		r[7] = dac_reg[DAC8050x_REG_DAC2][0] * 256 + dac_reg[DAC8050x_REG_DAC2][1];
		r[8] = htim3.CNT < htim3.CCR[0];
		r[9] = PIN(VNSb_EN);
		if (!n || memcmp(r + 1, rows + 10 * (n - 1) + 1, 9 * sizeof(double))) memcpy(rows + 10 * n++, r, sizeof r);
		double step = fmin(until(htim3.CNT, htim3.CCR[0], htim3.ARR + 1), until(htim3.CNT, htim3.CCR[1], htim3.ARR + 1));
		step = fmin(step, until(htim3.CNT, 0, htim3.ARR + 1));
		if (sineWave.is_running) {
			step = fmin(step, until(htim4.CNT, htim4.CCR[0], htim4.ARR + 1));
			step = fmin(step, until(htim4.CNT, htim4.CCR[1], htim4.ARR + 1));
			step = fmin(step, until(htim4.CNT, 0, htim4.ARR + 1));
		}
		if (waiting) step = fmin(step, fmax(0, sent_us + PICKUP_US - now_us));
		told = told && now_us < sent_us + DONE_US ? false : told;
		if (!told) step = fmin(step, fmax(0, sent_us + DONE_US - now_us));
		now_us += step;
		htim3.CNT = (uint32_t)(htim3.CNT + step) % (htim3.ARR + 1);
		if (sineWave.is_running) htim4.CNT = (uint32_t)(htim4.CNT + step) % (htim4.ARR + 1);
		link_step();
		if (!told && now_us >= sent_us + DONE_US) { told = true; cpu_us = fmax(cpu_us, now_us); HAL_I2C_MemTxCpltCallback(&hi2c2); }
		if (step > 0) { tick_pulse(); if (sineWave.is_running) tick_sine(); }
	}
	return n;
}
