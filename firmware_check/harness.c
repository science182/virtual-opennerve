/* Fake hardware for the IPG's own command code, plus four functions Python calls (fw_*). */
#include "app_config.h"
#include "reset.c"

GPIO_TypeDef fake_ports[8];
static CRC_TypeDef crc_regs = {0xFFFF};
CRC_HandleTypeDef hcrc = {&crc_regs, {0xFFFF}, 0xFFFF};
RTC_HandleTypeDef hrtc;
bool vnsb_en;

static uint16_t state;
static bool admin_ok = true, therapy_ok = true;
static RTC_TimeTypeDef rtc_t;
static RTC_DateTypeDef rtc_d = {0, 1, 1};
static uint8_t *sensor_buf;
static int packets_left;
static uint8_t *out;
static int out_len;
static uint8_t ee[256][12];
static bool ee_used[256];

/* ---- called from Python ---- */
void fw_init(void) {
	app_func_para_init();
	state = STATE_ACT;                   /* the real handlers install their parser, then return */
	app_mode_ble_act_handler();
}

void fw_set(bool admin, bool therapy) { admin_ok = admin; therapy_ok = therapy; }

int fw_command(const uint8_t *rx, int len, uint8_t *tx) {
	static uint8_t buf[SP_BUF_SIZE], reply[SP_BUF_SIZE];
	memset(buf, 0, sizeof buf);
	memcpy(buf, rx, (size_t)len);
	uint8_t n = (uint8_t)len;
	uint8_t tx_len = app_func_command_parser(buf, &n, reply);
	memcpy(tx, reply, tx_len);
	if (state == STATE_ACT_MODE_BLE_CONN) {          /* login accepted: move to connected mode */
		state = STATE_ACT;
		app_mode_ble_conn_handler();
	}
	return tx_len;
}

/* Runs the firmware's real connected-mode loop until it has sent `packets` sensor packets. */
int fw_stream(int packets, uint8_t *dst) {
	packets_left = packets;
	out = dst;
	out_len = 0;
	state = STATE_ACT_MODE_BLE_CONN;
	app_mode_ble_conn_handler();
	return out_len;
}

/* ---- fake hardware that matters to the answers ---- */
uint32_t HAL_CRC_Accumulate(CRC_HandleTypeDef *h, uint32_t *data, uint32_t len) {
	const uint8_t *p = (const uint8_t *)data;
	uint16_t crc = h->value;
	while (len--) {
		crc ^= (uint16_t)(*p++ << 8);
		for (int i = 0; i < 8; i++) crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
	}
	return h->value = crc;
}
uint32_t HAL_CRC_Calculate(CRC_HandleTypeDef *h, uint32_t *data, uint32_t len) {
	h->value = 0xFFFF;
	return HAL_CRC_Accumulate(h, data, len);
}
EE_Status EE_Init(int e) { (void)e; return EE_OK; }
EE_Status EE_Format(int e) { (void)e; memset(ee_used, 0, sizeof ee_used); return EE_OK; }
EE_Status EE_CleanUp(void) { return EE_OK; }
EE_Status EE_ReadVariable96bits(uint16_t a, uint64_t *d) {
	if (a >= 256 || !ee_used[a]) return EE_NO_DATA;
	memcpy(d, ee[a], 12);
	return EE_OK;
}
EE_Status EE_WriteVariable96bits(uint16_t a, uint64_t *d) {
	if (a >= 256) return EE_NO_DATA;
	memcpy(ee[a], d, 12);
	ee_used[a] = true;
	return EE_OK;
}
HAL_StatusTypeDef HAL_RTC_GetTime(RTC_HandleTypeDef *h, RTC_TimeTypeDef *t, uint32_t f) { (void)h; (void)f; *t = rtc_t; return HAL_OK; }
HAL_StatusTypeDef HAL_RTC_GetDate(RTC_HandleTypeDef *h, RTC_DateTypeDef *d, uint32_t f) { (void)h; (void)f; *d = rtc_d; return HAL_OK; }
HAL_StatusTypeDef HAL_RTC_SetTime(RTC_HandleTypeDef *h, RTC_TimeTypeDef *t, uint32_t f) { (void)h; (void)f; rtc_t = *t; return HAL_OK; }
HAL_StatusTypeDef HAL_RTC_SetDate(RTC_HandleTypeDef *h, RTC_DateTypeDef *d, uint32_t f) { (void)h; (void)f; rtc_d = *d; return HAL_OK; }

uint8_t app_func_auth_user_class_get(ECDSA_Data_t d) { (void)d; return admin_ok ? USER_CLASS_ADMIN : USER_CLASS_INVALID; }
bool app_func_auth_verify_sign_admin(ECDSA_Data_t d) { (void)d; return admin_ok; }
bool app_mode_therapy_start(void) { return therapy_ok; }
_Float64 app_mode_impedance_test_get(void) { return 1000.0; }
void app_mode_battery_test_volt_get(uint16_t *a, uint16_t *b) { *a = *b = 3900; }
uint16_t app_func_sm_current_state_get(void) { return state; }
void app_func_sm_current_state_set(uint16_t s) { state = s; }
uint8_t app_func_ble_curr_state_get(void) { return BLE_STATE_ADV_START; }

void app_func_meas_sensor_sampling(uint8_t id, uint8_t *buf, uint8_t n, float fs) { (void)id; (void)n; (void)fs; sensor_buf = buf; }
bool bsp_adc_sampling_is_completed(void) { return true; }
void app_func_meas_sensor_continue(void) { memset(sensor_buf, 0x09, 200); }
void bsp_sp_cmd_send(const uint8_t *d, uint8_t n) {
	if (packets_left <= 0) return;
	memcpy(out + out_len, d, n);
	out_len += n;
	if (--packets_left == 0) state = STATE_ACT;
}

/* ---- fake hardware that only has to exist ---- */
bool bsp_sp_cmd_handler(void) { return true; }
void Error_Handler(void) { __builtin_trap(); }
GPIO_PinState HAL_GPIO_ReadPin(const GPIO_TypeDef *p, uint16_t n) { (void)p; (void)n; return GPIO_PIN_SET; }
void HAL_Delay(uint32_t ms) { (void)ms; }
void HAL_NVIC_SystemReset(void) {}
HAL_StatusTypeDef HAL_ICACHE_Invalidate(void) { return HAL_OK; }
HAL_StatusTypeDef HAL_FLASH_Unlock(void) { return HAL_OK; }
HAL_StatusTypeDef HAL_FLASH_Lock(void) { return HAL_OK; }
void bsp_wdg_refresh(void) {}
void bsp_fram_write(uint32_t a, const uint8_t *d, uint16_t n, bool w) { (void)a; (void)d; (void)n; (void)w; }
void bsp_adc_single_sampling(uint8_t id, uint32_t ch, uint16_t v[], uint16_t n, uint16_t fs) { (void)id; (void)ch; (void)fs; memset(v, 0, n * 2U); }
bool app_mode_therapy_confirm(void) { return false; }
void app_mode_therapy_stop(void) {}
void app_func_sm_schd_therapy_enable(bool e) { (void)e; }
void app_func_sm_active_eos_check(void) {}
void app_func_ble_enable(bool e) { (void)e; }
void app_func_ble_adv_start(BLE_ADV_Setting_t *s) { (void)s; }
void app_func_ble_disconnect(void) {}
void app_func_ble_new_state_get(void) {}
bool app_func_ble_is_default(void) { return false; }
void app_func_meas_batt_mon_enable(bool e) { (void)e; }
void app_func_meas_batt_mon_meas(uint16_t *a, uint16_t *b) { *a = *b = 3900; }
void app_func_meas_therm_enable(bool e) { (void)e; }
void app_func_meas_therm_meas(uint8_t id, uint8_t *b, uint8_t n, uint16_t fs) { (void)id; (void)fs; memset(b, 0, n); }
void app_func_meas_vdda_sup_enable(bool e) { (void)e; }
void app_func_meas_sensor_enable(uint8_t id, bool e) { (void)id; (void)e; }
void app_func_logs_event_write(const char *e, Log_Event_Write_Callback cb) { (void)e; (void)cb; }
void app_func_logs_parameter_write(uint8_t *id, uint8_t f, const uint8_t *d, uint16_t n) { (void)id; (void)f; (void)d; (void)n; }
uint8_t app_func_logs_read(const uint8_t *t, uint8_t *d) { (void)t; (void)d; return 0; }
void app_func_logs_erase(void) {}
uint8_t app_mode_dvt_acc_start(FreqModeDeviceID_t f, uint8_t *b, uint8_t *n) { memset(b, 0x5A, 7); b[0] = f.ModeDeviceID & 0x7F; *n = 7; return 0; }
uint8_t app_mode_dvt_acc_data_get(DeviceID_t d, uint8_t *b, uint8_t *n) { memset(b, 0x5A, 199); b[0] = d.DeviceID; *n = 199; return 0; }
uint8_t app_mode_dvt_acc_stop(DeviceID_t d, uint8_t *b, uint8_t *n) { b[0] = d.DeviceID; *n = 1; return 0; }
