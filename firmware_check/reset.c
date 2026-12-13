/* Saves and restores every global and static variable of this library (macOS), so a loaded copy can be reused. */
#ifdef FW_SHARED
#include <mach-o/getsect.h>
#include <mach-o/ldsyms.h>
#include <stdlib.h>
#include <string.h>
void *fw_save(void) {
	unsigned long n;
	uint8_t *d = getsegmentdata(&_mh_dylib_header, "__DATA", &n);
	void *copy = malloc(n);
	return copy && d ? memcpy(copy, d, n) : 0;
}
void fw_restore(const void *copy) {
	unsigned long n;
	uint8_t *d = getsegmentdata(&_mh_dylib_header, "__DATA", &n);
	memcpy(d, copy, n);
}
#endif
