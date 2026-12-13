/* Writes one log entry with the firmware's own log code, to run under AddressSanitizer. */
#include "app_config.h"
#include <stdio.h>
RTC_HandleTypeDef hrtc;
static RTC_TimeTypeDef now = {23, 45, 56, 132};
HAL_StatusTypeDef HAL_RTC_GetTime(RTC_HandleTypeDef *h, RTC_TimeTypeDef *t, uint32_t f) { (void)h; (void)f; *t = (RTC_TimeTypeDef)now; return HAL_OK; }
HAL_StatusTypeDef HAL_RTC_GetDate(RTC_HandleTypeDef *h, RTC_DateTypeDef *d, uint32_t f) { (void)h; (void)f; *d = (RTC_DateTypeDef){26, 12, 31}; return HAL_OK; }
void bsp_fram_write(uint32_t a, const uint8_t *d, uint16_t n, bool w) { (void)a; (void)n; (void)w; printf("entry: %.41s\n", (const char *)d); }
void bsp_fram_read(uint32_t a, uint8_t *d, uint16_t n) { (void)a; memset(d, 0, n); }
void bsp_fram_erase(uint32_t a, uint32_t n) { (void)a; (void)n; }
void bsp_wdg_refresh(void) {}
void Error_Handler(void) { __builtin_trap(); }
int main(void) {
	app_func_logs_event_write(EVENT_STIM_START, NULL);
	now = (RTC_TimeTypeDef){1, 2, 3, 246};
	app_func_logs_event_write(EVENT_STIM_STOP, NULL);
	return 0;
}
