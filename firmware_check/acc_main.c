/* Logs in and sends both accelerometer commands, to run under AddressSanitizer. Link with harness.c. */
#include "app_config.h"
#include <stdio.h>
void fw_init(void);
int fw_command(const uint8_t *, int, uint8_t *);
static uint8_t tx[512];
static void send(uint8_t op, const uint8_t *p, int n) {
	uint8_t b[255] = {op, (uint8_t)n};
	uint32_t words[64] = {0};
	memcpy(b + 2, p, (size_t)n);
	memcpy(words, b, (size_t)n + 2);
	uint16_t c = (uint16_t)HAL_CRC_Calculate(&hcrc, words, (uint32_t)n + 2);
	memcpy(b + 2 + n, &c, 2);
	fw_command(b, n + 4, tx);
}
int main(int argc, char **argv) {
	uint8_t login[106] = {0}, start[2] = {10, 0x18}, get[1] = {0x18};
	(void)argv;
	fw_init();
	send(0xF0, login, 106);
	if (argc > 1) send(OP_GET_DATA_ACC, get, 1); else send(OP_START_ACC, start, 2);
	for (int i = 3; i < 10; i++) printf("%02x ", tx[i]);
	return 0;
}
