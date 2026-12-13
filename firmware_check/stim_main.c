/* Therapy, stop and impedance test for every electrode pair, to run under AddressSanitizer. Link with stim_harness.c. */
#include <stdio.h>
#include <stdbool.h>
void st_set(const char *, double);
int st_run(int, double *);
bool st_stop(double *);
double st_impedance(double);
static const struct { const char *id; double v; } defaults[] = {
	{"SP01", 3},
	{"SP02", 0.2},
	{"SP03", 500},
	{"SP04", 5},
	{"SP05", 2},
	{"SP06", 2},
	{"SP07", 10},
	{"SP08", 90},
	{"SP09", 1},
	{"SP10", 2},
	{"SP11", 1},
	{"SP12", 2},
	{"SP13", 0.5},
	{"SP14", 450},
	{"SP15", 1},
	{"SP16", 2},
	{"SP17", 2.5},
	{"SP18", 10},
	{"SP19", 10},
};
int main(void) {
	static double rows[14 * 400], row[7];
	for (int a = 1; a <= 5; a++) for (int c = 1; c <= 5; c++) {
		for (int i = 0; i < (int)(sizeof defaults / sizeof *defaults); i++) st_set(defaults[i].id, defaults[i].v);
		st_set("SP10", a), st_set("SP09", c);
		st_run(400, rows);
		st_stop(row);
		printf("%d/%d %.0f\n", a, c, st_impedance(1000));
	}
	return 0;
}
