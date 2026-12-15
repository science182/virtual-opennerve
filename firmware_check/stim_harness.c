/* Runs the firmware's own therapy-start and pulse code, and reports what each electrode is connected to.
 * Electrode order: CH1, CH2, CH3, CH4, enclosure. +1 = current source, -1 = current sink, 0 = open. */
#include "app_config.h"
#include "reset.c"

GPIO_TypeDef fake_ports[8];
TIM_HandleTypeDef htim3, htim4, htim5;
RTC_HandleTypeDef hrtc;
CRC_HandleTypeDef hcrc;
static bool pins[8][16];
static uint8_t dac_reg[16][2];
static struct { uint8_t id[4]; _Float64 v; } settings[64];
static int n_settings;
static uint16_t state;

#define PIN(name) pins[name##_GPIO_Port - fake_ports][__builtin_ctz(name##_Pin)]

/* A running hash of everything the firmware does to the outside world, to tell whether two versions behave the same. */
static uint64_t history = 14695981039346656037u;
static void note(int what, double value) {
	uint64_t v;
	memcpy(&v, &value, 8);
	history = ((history ^ (uint64_t)what) * 1099511628211u ^ v) * 1099511628211u;
}
uint64_t st_history(void) { return history; }

static int switched_live;                    /* times an electrode was switched while a source or sink was on */
static double clock_ms, refreshed_ms, longest_gap_ms;                 /* time spent in delays and sampling */
static double pin_on_ms[3], settled_ms, shortest_settle_ms = 1e9, shortest_step_ms = 1e9;
static bool dac_ready;                       /* converter set up since its supply came on */
static int connected_unready, connected_live, output_b_used, highs_logged;
static bool in_therapy_start;
static void watchdog_gap(void) { longest_gap_ms = fmax(longest_gap_ms, clock_ms - refreshed_ms); }
static int source2_used, wrong_electrode;
static double supply_v;
static bool running[3];                      /* timer interrupts started: base, pulse end, electrode set-up */
static int starts_logged, stops_logged, impedances_logged;

void HAL_GPIO_WritePin(GPIO_TypeDef *p, uint16_t pin, GPIO_PinState s) {
	bool *now = &pins[p - fake_ports][__builtin_ctz(pin)];
	if (*now == (bool)s) return;
	if ((now == &PIN(STIM_SEL_CH1n) || now == &PIN(STIM_SEL_CH2n) || now == &PIN(STIM_SEL_CH3n) || now == &PIN(STIM_SEL_CH4n) ||
	     now == &PIN(STIM_SEL_ENCLn) || now == &PIN(STIMA_SELn) || now == &PIN(STIMB_SELn)) && !PIN(MUX_ENn) &&
	    (PIN(SRC1) || PIN(SRC2))) switched_live++;
	if (!PIN(MUX_ENn)) switched_live += (now == &PIN(STIM_SEL_CH1n) && PIN(SNK1)) + (now == &PIN(STIM_SEL_CH2n) && PIN(SNK2)) +
		(now == &PIN(STIM_SEL_CH3n) && PIN(SNK3)) + (now == &PIN(STIM_SEL_CH4n) && PIN(SNK4)) + (now == &PIN(STIM_SEL_ENCLn) && PIN(SNK5));
	if (now == &PIN(SRC2) && s) source2_used++;
	*now = s;
	if (now == &PIN(HVSW_EN) && s) pin_on_ms[0] = clock_ms;
	if (now == &PIN(HV_EN) && s) { pin_on_ms[1] = clock_ms; shortest_step_ms = fmin(shortest_step_ms, clock_ms - pin_on_ms[0]); }
	if (now == &PIN(VPPSW_EN) && s) { pin_on_ms[2] = clock_ms; shortest_step_ms = fmin(shortest_step_ms, clock_ms - pin_on_ms[1]); }
	if (now == &PIN(VDDS_EN)) { dac_ready = false; settled_ms = clock_ms; }
	if (now == &PIN(MUX_ENn) && !s) {        /* the output is being connected to the electrodes */
		shortest_settle_ms = fmin(shortest_settle_ms, clock_ms - fmax(settled_ms, pin_on_ms[2]));
		connected_unready += !dac_ready;
		connected_live += in_therapy_start && (dac_reg[DAC8050x_REG_DAC1][0] || dac_reg[DAC8050x_REG_DAC1][1]);
		output_b_used += dac_reg[DAC8050x_REG_DAC2][0] || dac_reg[DAC8050x_REG_DAC2][1];
	}
	note(1 + (int)(p - fake_ports) * 16 + __builtin_ctz(pin), s);
}
double fake_supply_request(double volts) { supply_v = volts; note(200, volts); return 0; }

/* Every supply and enable the output stage needs before it can source current. */
static bool output_on(void) {
	return PIN(STIM_EN) && !PIN(MUX_ENn) && PIN(VDDS_EN) && PIN(HVSW_EN) && PIN(HV_EN) && PIN(VPPSW_EN);
}

static int electrode(bool mux_low, bool bus_is_stim1, bool snk) {
	if (mux_low) return !output_on() ? 0 : (bus_is_stim1 ? PIN(SRC1) : PIN(SRC2)) ? (bus_is_stim1 ? 1 : 2) : 0;
	return snk ? -1 : 0;
}
static void snapshot(double t, double *row) {
	bool a1 = PIN(STIMA_SELn), b1 = !PIN(STIMB_SELn);   /* which current source each bus carries */
	row[0] = t;
	row[1] = electrode(!PIN(STIM_SEL_CH1n), a1, PIN(SNK1));
	row[2] = electrode(!PIN(STIM_SEL_CH2n), a1, PIN(SNK2));
	row[3] = electrode(!PIN(STIM_SEL_CH3n), b1, PIN(SNK3));
	row[4] = electrode(!PIN(STIM_SEL_CH4n), b1, PIN(SNK4));
	row[5] = electrode(!PIN(STIM_SEL_ENCLn), a1, PIN(SNK5));
	row[6] = dac_reg[DAC8050x_REG_DAC1][0] * 256 + dac_reg[DAC8050x_REG_DAC1][1];
}

void st_set(const char *id, double v) {
	int i = 0;
	while (i < n_settings && memcmp(settings[i].id, id, 4)) i++;
	if (i == 64) __builtin_trap();
	if (i == n_settings) n_settings++;
	memcpy(settings[i].id, id, 4);
	settings[i].v = v;
}

/* Starts therapy and runs `halves` timer periods. Two rows per period: during the pulse, and after it. */
int st_run(int halves, double *rows) {
	refreshed_ms = clock_ms;
	in_therapy_start = true;
	bool started = app_mode_therapy_start();
	in_therapy_start = false;
	watchdog_gap();
	if (!started) return 0;
	double t = 0;
	for (int i = 0; i < halves; i++) {
		snapshot(t, rows + 14 * i);
		htim3.CNT = htim3.CCR[0];
		if (running[1]) app_func_stim_stim1_cb(TO_LOW);
		snapshot(t + htim3.CCR[0], rows + 14 * i + 7);
		htim3.CNT = htim3.CCR[1];
		if (running[2]) app_func_stim_stim1_cb(BEFORE_HIGH);
		t += htim3.ARR + 1;
		htim3.CNT = 0;
		app_func_stim_stim1_cb(TO_HIGH);
	}
	return halves;
}

/* ---- impedance test: an ideal resistor between the two electrodes, and an ideal amplifier ---- */
extern PulseWave_t pulseWave1;
static double load_ohm;
static bool short_logged;

static void advance(uint32_t us) {          /* let the pulse timer run, firing its interrupts */
	while (us--) {
		if (!pulseWave1.is_running) return;
		uint32_t c = ++htim3.CNT;
		if (c == htim3.CCR[0] && running[1]) app_func_stim_stim1_cb(TO_LOW);
		if (c == htim3.CCR[1] && running[2]) app_func_stim_stim1_cb(BEFORE_HIGH);
		if (c > htim3.ARR) { htim3.CNT = 0; app_func_stim_stim1_cb(TO_HIGH); }
	}
}
void HAL_Delay(uint32_t ms) { note(201, ms); clock_ms += ms; watchdog_gap(); advance(ms * 1000); }

/* Output current (mA) for the DAC voltage now set, from the current-mirror equation in the firmware's own comments. */
static double output_mA(void) {
	double iref = (dac_reg[DAC8050x_REG_DAC1][0] * 256 + dac_reg[DAC8050x_REG_DAC1][1]) / 1000.0 / BSP_STIM_RREF;
	double lo = 1e-12, hi = 0.05;
	for (int i = 0; i < 60 && iref > 0; i++) {
		double io = (lo + hi) / 2;
		if (io * BSP_MIRROR_ROUT + BSP_VT * log(io / iref) < iref * BSP_MIRROR_RREF) lo = io; else hi = io;
	}
	return iref > 0 ? lo * 1000 : 0;
}

/* Voltage between the amplifier's two inputs, following schematic pages 9, 11 and 15 (version 2.1).
 * + input: bus STIMA or STIMB. - input: one SINK_CHn node, which is at ground while SNKn is on.
 * If the driven bus has no path to ground, an ideal current source rises to its supply: open_mv. */
static double open_mv = 4200;                /* IMP_MEAS_HV_SUPPLY_MV in app_mode_impedance_test.c */
void st_open_mv(double mv) { open_mv = mv; }

static double amplifier_mv(double mA) {
	double r[7];
	bool path_src = false, path_snk = false;
	bool sunk[5] = {PIN(SNK1), PIN(SNK2), PIN(SNK3), PIN(SNK4), PIN(SNK5)};
	int n = PIN(IMP_IN_N_SEL0) + 2 * PIN(IMP_IN_N_SEL1) + 4 * PIN(IMP_IN_N_SEL2);
	bool bus_on_stim1 = PIN(IMP_IN_P_SEL) ? !PIN(STIMB_SELn) : PIN(STIMA_SELn);
	bool pulse = htim3.CNT < htim3.CCR[0];   /* the timer's PWM pin (PH1_EN) gates the current */
	snapshot(0, r);
	for (int e = 1; e <= 5; e++) { path_src |= r[e] == 1; path_snk |= r[e] < 0; }
	if (path_src && path_snk && pulse && !(n <= 4 && r[n + 1] < 0)) wrong_electrode++;
	if (!PIN(IMP_EN) || !output_on() || !PIN(SRC1) || !pulse || !bus_on_stim1 || n > 4 || !sunk[n]) return 0;
	return path_src && path_snk ? fmin(mA * load_ohm, 4200) : open_mv;
}

void bsp_adc_single_sampling(uint8_t id, uint32_t ch, uint16_t v[], uint16_t n, uint16_t fs) {
	(void)id;
	double mA = output_mA();
	for (int i = 0; i < n; i++) {
		double out = 1500 + (ch == IMPIN_CH_P ? 1 : -1) * amplifier_mv(mA) / BSP_IMP_FACTOR / 2;
		v[i] = (uint16_t)(fmax(0, fmin(3300, out)) + 0.5);           /* the amplifier runs from 3.3 V */
		advance(1000000 / fs);
		clock_ms += 1000.0 / fs;
	}
}

/* Timer settings: period, pulse end, and the moment the electrodes are set up for the next pulse. */
void st_timer(double *t) { t[0] = htim3.ARR + 1.0; t[1] = htim3.CCR[0]; t[2] = htim3.CCR[1]; }

/* Stops therapy and reports the electrodes. Returns true if the pulse timer is still running. */
bool st_stop(double *row) { app_mode_therapy_stop(); snapshot(0, row); return pulseWave1.is_running; }
/* Everything that should be off after a stop; and other facts the rules ask about. */
int st_still_on(void) {
	return PIN(SRC1) + PIN(SRC2) + PIN(SNK1) + PIN(SNK2) + PIN(SNK3) + PIN(SNK4) + PIN(SNK5) + PIN(STIM_EN) + !PIN(MUX_ENn) + PIN(VDDS_EN) + PIN(HVSW_EN) + PIN(HV_EN) + PIN(VPPSW_EN) + PIN(VNSb_EN) + PIN(IMP_EN) +
	       running[0] + running[1] + running[2];
}
void st_facts(double *f) { f[0] = switched_live; f[1] = supply_v; f[2] = starts_logged; f[3] = stops_logged; f[4] = impedances_logged; f[5] = source2_used; f[6] = wrong_electrode;
	f[7] = longest_gap_ms; f[8] = shortest_settle_ms; f[9] = shortest_step_ms; f[10] = connected_unready; f[11] = connected_live;
	f[12] = output_b_used; f[13] = highs_logged; }
double st_get(const char *id) { _Float64 v = NAN; app_func_para_data_get((const uint8_t *)id, (uint8_t *)&v, sizeof v); return v; }

double st_impedance(double ohm) {
	load_ohm = ohm;
	refreshed_ms = clock_ms;
	double z = app_mode_impedance_test_get();
	watchdog_gap();
	return z;
}

/* Runs the scheduled impedance test. Returns true if therapy can still start afterwards. */
bool st_impedance_then_therapy(double ohm) {
	load_ohm = ohm;
	app_mode_impedance_test_handler();
	bool ok = app_mode_therapy_start();
	app_func_stim_off();
	return ok;
}

bool app_func_logs_event_search(const char *e) { return !strcmp(e, EVENT_SHORT_CIRCUIT) && short_logged; }
void app_func_logs_event_write(const char *e, Log_Event_Write_Callback cb) { (void)cb; 
	for (const char *c = e; *c; c++) note(202, *c);
	if (!strcmp(e, EVENT_SHORT_CIRCUIT)) short_logged = true;
	highs_logged += !strcmp(e, EVENT_HIGH_IMPED);
	starts_logged += !strcmp(e, EVENT_STIM_START);
	stops_logged += !strcmp(e, EVENT_STIM_STOP);
}
void app_func_logs_imped_write(uint32_t v) { note(203, v); impedances_logged++; }
_Float64 app_func_para_val_quant_clip(const uint8_t *id, _Float64 v) { (void)id; return v < 0.5 ? 0.5 : v > 5 ? 5 : round(v / 0.1) * 0.1; }
void app_func_sm_impedance_timer_enable(void) { note(241, 0); }
void bsp_adc_sampling_continue_IT(uint8_t c) { (void)c; }
void bsp_adc_sampling_conversion(uint8_t m) { (void)m; }

void app_func_para_data_get(const uint8_t *id, uint8_t *d, uint8_t n) {
	for (int i = 0; i < n_settings; i++) if (!memcmp(settings[i].id, id, 4)) memcpy(d, &settings[i].v, n);
}
void app_func_para_data_set(const uint8_t *id, uint8_t *d) { _Float64 v; memcpy(&v, d, sizeof v); note(204, round(v * 1000)); st_set((const char *)id, v); }
uint8_t bsp_sp_DAC80502_write(uint8_t r, uint8_t *d) { if (r == DAC8050x_REG_GAIN) dac_ready = true; note(205 + r, d[0] * 256 + d[1]); memcpy(dac_reg[r], d, 2); return 0; }
uint8_t bsp_sp_DAC80502_read(uint8_t r, uint8_t *d) { memcpy(d, dac_reg[r], 2); return 0; }
#ifndef NERVE_BLOCK
void bsp_sp_DAC80502_write_IT(uint8_t r, uint8_t *d) { note(205 + r, d[0] * 256 + d[1]); memcpy(dac_reg[r], d, 2); }
#endif
uint8_t bsp_sp_ISL23315T_write(uint16_t r, uint8_t d) { (void)r; (void)d; return 0; }
uint16_t app_func_sm_current_state_get(void) { return state; }
void app_func_sm_current_state_set(uint16_t s) { state = s; }
void app_func_sm_schd_therapy_enable(bool e) { (void)e; }
void app_func_sm_active_eos_check(void) {}
void bsp_wdg_refresh(void) { note(240, 0); watchdog_gap(); refreshed_ms = clock_ms; }
void Error_Handler(void) { __builtin_trap(); }
#define TIMER1(f, on) HAL_StatusTypeDef f(TIM_HandleTypeDef *h) { if (h == &htim3) { running[0] = on; note(230, on); } return HAL_OK; }
#define TIMER2(f, on) HAL_StatusTypeDef f(TIM_HandleTypeDef *h, uint32_t c) { if (h == &htim3) { running[1 + c] = on; note(231 + (int)c, on); } return HAL_OK; }
TIMER1(HAL_TIM_Base_Start_IT, true) TIMER1(HAL_TIM_Base_Stop_IT, false)
TIMER2(HAL_TIM_PWM_Start_IT, true) TIMER2(HAL_TIM_PWM_Stop_IT, false) TIMER2(HAL_TIM_OC_Start_IT, true) TIMER2(HAL_TIM_OC_Stop_IT, false)
HAL_StatusTypeDef HAL_RTCEx_SetWakeUpTimer_IT(RTC_HandleTypeDef *h, uint32_t n, uint32_t k, uint32_t a) { (void)h; (void)n; (void)k; (void)a; return HAL_OK; }
