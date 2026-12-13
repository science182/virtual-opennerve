/* Runs the firmware's own therapy-start and pulse code, and reports what each electrode is connected to.
 * Electrode order: CH1, CH2, CH3, CH4, enclosure. +1 = current source, -1 = current sink, 0 = open. */
#include "app_config.h"

GPIO_TypeDef fake_ports[8];
TIM_HandleTypeDef htim3, htim4, htim5;
RTC_HandleTypeDef hrtc;
CRC_HandleTypeDef hcrc;
static bool pins[8][16];
static uint8_t dac_reg[16][2];
static struct { uint8_t id[4]; _Float64 v; } settings[32];
static int n_settings;
static uint16_t state;

void HAL_GPIO_WritePin(GPIO_TypeDef *p, uint16_t pin, GPIO_PinState s) { pins[p - fake_ports][__builtin_ctz(pin)] = s; }
#define PIN(name) pins[name##_GPIO_Port - fake_ports][__builtin_ctz(name##_Pin)]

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
	if (i == n_settings) n_settings++;
	memcpy(settings[i].id, id, 4);
	settings[i].v = v;
}

/* Starts therapy and runs `halves` timer periods. Two rows per period: during the pulse, and after it. */
int st_run(int halves, double *rows) {
	app_func_stim_off();
	if (!app_mode_therapy_start()) return 0;
	double t = 0;
	for (int i = 0; i < halves; i++) {
		snapshot(t, rows + 14 * i);
		htim3.CNT = htim3.CCR[0];
		app_func_stim_stim1_cb(TO_LOW);
		snapshot(t + htim3.CCR[0], rows + 14 * i + 7);
		htim3.CNT = htim3.CCR[1];
		app_func_stim_stim1_cb(BEFORE_HIGH);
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
		if (c == htim3.CCR[0]) app_func_stim_stim1_cb(TO_LOW);
		if (c == htim3.CCR[1]) app_func_stim_stim1_cb(BEFORE_HIGH);
		if (c > htim3.ARR) { htim3.CNT = 0; app_func_stim_stim1_cb(TO_HIGH); }
	}
}
void HAL_Delay(uint32_t ms) { advance(ms * 1000); }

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
	}
}

/* Timer settings: period, pulse end, and the moment the electrodes are set up for the next pulse. */
void st_timer(double *t) { t[0] = htim3.ARR + 1.0; t[1] = htim3.CCR[0]; t[2] = htim3.CCR[1]; }

/* Stops therapy and reports the electrodes. Returns true if the pulse timer is still running. */
bool st_stop(double *row) { app_mode_therapy_stop(); snapshot(0, row); return pulseWave1.is_running; }
double st_get(const char *id) { _Float64 v = NAN; app_func_para_data_get((const uint8_t *)id, (uint8_t *)&v, sizeof v); return v; }

double st_impedance(double ohm) {
	load_ohm = ohm;
	return app_mode_impedance_test_get();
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
void app_func_logs_event_write(const char *e, Log_Event_Write_Callback cb) { (void)cb; if (!strcmp(e, EVENT_SHORT_CIRCUIT)) short_logged = true; }
void app_func_logs_imped_write(uint32_t v) { (void)v; }
_Float64 app_func_para_val_quant_clip(const uint8_t *id, _Float64 v) { (void)id; return v < 0.5 ? 0.5 : v > 5 ? 5 : round(v / 0.1) * 0.1; }
void app_func_sm_impedance_timer_enable(void) {}
void bsp_adc_sampling_continue_IT(uint8_t c) { (void)c; }
void bsp_adc_sampling_conversion(uint8_t m) { (void)m; }

void app_func_para_data_get(const uint8_t *id, uint8_t *d, uint8_t n) {
	for (int i = 0; i < n_settings; i++) if (!memcmp(settings[i].id, id, 4)) memcpy(d, &settings[i].v, n);
}
void app_func_para_data_set(const uint8_t *id, uint8_t *d) { _Float64 v; memcpy(&v, d, sizeof v); st_set((const char *)id, v); }
uint8_t bsp_sp_DAC80502_write(uint8_t r, uint8_t *d) { memcpy(dac_reg[r], d, 2); return 0; }
uint8_t bsp_sp_DAC80502_read(uint8_t r, uint8_t *d) { memcpy(d, dac_reg[r], 2); return 0; }
void bsp_sp_DAC80502_write_IT(uint8_t r, uint8_t *d) { memcpy(dac_reg[r], d, 2); }
uint8_t bsp_sp_ISL23315T_write(uint16_t r, uint8_t d) { (void)r; (void)d; return 0; }
uint16_t app_func_sm_current_state_get(void) { return state; }
void app_func_sm_current_state_set(uint16_t s) { state = s; }
void app_func_sm_schd_therapy_enable(bool e) { (void)e; }
void app_func_sm_active_eos_check(void) {}
void bsp_wdg_refresh(void) {}
void Error_Handler(void) { __builtin_trap(); }
#define OK1(f) HAL_StatusTypeDef f(TIM_HandleTypeDef *h) { (void)h; return HAL_OK; }
#define OK2(f) HAL_StatusTypeDef f(TIM_HandleTypeDef *h, uint32_t c) { (void)h; (void)c; return HAL_OK; }
OK1(HAL_TIM_Base_Start_IT) OK1(HAL_TIM_Base_Stop_IT)
OK2(HAL_TIM_PWM_Start_IT) OK2(HAL_TIM_PWM_Stop_IT) OK2(HAL_TIM_OC_Start_IT) OK2(HAL_TIM_OC_Stop_IT)
HAL_StatusTypeDef HAL_RTCEx_SetWakeUpTimer_IT(RTC_HandleTypeDef *h, uint32_t n, uint32_t k, uint32_t a) { (void)h; (void)n; (void)k; (void)a; return HAL_OK; }
