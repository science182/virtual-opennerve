/* Runs Stimjim's unmodified RP2354B firmware (main.c, core1.c, stimjim_context.c, dac.c, adc.c, pio_spi.c) on this computer.
 * The two cores are two threads that take turns, so every run is the same. Time is counted in 150 MHz clock cycles and
 * moves only when core1 reads its cycle counter or waits, which is what times every stage.
 * Script (argv[1]), one per line:  end US | slice US | US serial TEXT | US edge CH rise|fall
 * Trace (argv[2]): time us, output mode ch0, ch1 (0 V, 1 I, 2 open, 3 ground), DAC code ch0, ch1, LED/sync pins, io pin dirs. */
#include <pthread.h>
#include <stdlib.h>
#include <unistd.h>
#include "fake_pico.h"
#include "board/stimjim_rp2354b.h"
#include "core1.h"

extern void (*const fake_reset_init)(void);
int fw_main(void);
extern queue_t q_core1_cmd;

/* ---- the board ---- */
static uint64_t out, dir;
static int16_t dac_in[2], dac_out[2];
static const int board_offset[2] = { 11, 8 };          /* DAC code that gives zero current, as in the README's example */
static uint16_t adc_cfg[2];
static int16_t adc_val[2];
static bool adc_full[2];
fake_io_bank0_t fake_io_bank0;
fake_psm_t fake_psm;
fake_bus_t fake_bus;
fake_pio_t fake_pio[2];
irq_handler_t fake_trigger_isr;

/* ---- time, turns, script ---- */
static uint64_t cyc, end_cyc = ~0ull, slice = CLOCK_HZ / 1000000, next_core0, core0_wake;
static __thread int core;
static int turn, core1_started, core0_idle;
static pthread_mutex_t mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t cv = PTHREAD_COND_INITIALIZER;
typedef struct { uint64_t at; int kind; int ch; int rise; char text[1100]; } ev_t;   /* kind 0 serial, 1 edge */
static ev_t ev[4096];
static int n_ev, next_ev, serial_pos;
static const char *serial_now;
static FILE *trace;
static char last[200];

static void record(void) {
    char row[200];
    const int mode[2] = { (int)(((out >> OE0_A) & 1) ? (((out >> OE1_A) & 1) ? 3 : 1) : (((out >> OE1_A) & 1) ? 2 : 0)),
                          (int)(((out >> OE0_B) & 1) ? (((out >> OE1_B) & 1) ? 3 : 1) : (((out >> OE1_B) & 1) ? 2 : 0)) };
    const int pins = (int)((out >> LED_A) & 1) | (int)((out >> LED_B) & 1) << 1 | (int)((out >> SYNC_A) & 1) << 2 | (int)((out >> SYNC_B) & 1) << 3;
    const int dirs = (int)((dir >> CHANNEL_IO_A) & 1) | (int)((dir >> CHANNEL_IO_B) & 1) << 1;
    snprintf(row, sizeof row, "%d %d %d %d %d %d", mode[0], mode[1], dac_out[0], dac_out[1], pins, dirs);
    if (strcmp(row, last)) { strcpy(last, row); fprintf(trace, "%.3f %s\n", cyc / 150.0, row); }
}
static void note(const char *what) { fprintf(trace, "%.3f # %s\n", cyc / 150.0, what); }
void fake_halt(void) { note("halt"); fflush(trace); fflush(stdout); _exit(3); }
static void finish(void) { record(); fflush(trace); fflush(stdout); _exit(0); }

static void apply_out(uint64_t new) {
    const uint64_t nldac[2] = { 1ull << NLDAC_A, 1ull << NLDAC_B };
    for (int ch = 0; ch < 2; ch++)
        if ((out & nldac[ch]) && !(new & nldac[ch])) dac_out[ch] = dac_in[ch];   /* falling LDAC edge latches */
    out = new;
    record();
}
void gpio_put(uint pin, bool v) { apply_out(v ? out | 1ull << pin : out & ~(1ull << pin)); }
bool gpio_get_out_level(uint pin) { return (out >> pin) & 1; }
void gpio_set_mask64(uint64_t m) { apply_out(out | m); }
void gpio_clr_mask64(uint64_t m) { apply_out(out & ~m); }
void gpio_set_dir(uint pin, bool o) { dir = o ? dir | 1ull << pin : dir & ~(1ull << pin); record(); }
void gpio_set_dir_out_masked64(uint64_t m) { dir |= m; record(); }

void pio_sm_put(PIO p, uint sm, uint32_t v) {
    const int ch = (int)(p - fake_pio);
    if (sm == 0) {                                      /* DAC frame: register, 16-bit value */
        const uint32_t frame = v >> 8;
        if ((frame >> 16) == 0) {
            dac_in[ch] = (int16_t)(frame & 0xFFFF);
            if (!((out >> (ch ? NLDAC_B : NLDAC_A)) & 1)) dac_out[ch] = dac_in[ch];   /* LDAC held low: follows */
            record();
        }
    } else if (v >> 16) {
        adc_cfg[ch] = (uint16_t)(v >> 16);
    } else {                                            /* a reading of the output, in ADC units */
        /* ADC zero error -11 units (README example). Current line: proportional to the DAC code minus the code that gives
         * zero current. Voltage line: zero when grounded, otherwise follows the DAC. */
        const uint pin0 = ch ? OE0_B : OE0_A, pin1 = ch ? OE1_B : OE1_A;
        const bool grounded = ((out >> pin0) & 1) && ((out >> pin1) & 1);
        if (adc_cfg[ch] & (1u << 10)) adc_val[ch] = (int16_t)lround(-11 + (dac_out[ch] - board_offset[ch]) * 0.6);
        else adc_val[ch] = (int16_t)lround(-11 + (grounded ? 0 : dac_out[ch] * 0.1876));
        adc_full[ch] = true;
    }
}
bool pio_sm_is_rx_fifo_empty(PIO p, uint sm) { (void)sm; return !adc_full[p - fake_pio]; }
uint32_t pio_sm_get(PIO p, uint sm) { (void)sm; adc_full[p - fake_pio] = false; return (uint16_t)adc_val[p - fake_pio]; }

/* ---- shared registers ---- */
static uint32_t doorbells;
static fake_sio_t sio;
static uint32_t fifo[64];
static int fifo_r, fifo_w;
static void apply_sio(void) {
    doorbells = (doorbells | sio.doorbell_out_set) & ~sio.doorbell_out_clr & ~sio.doorbell_in_clr;
    if (sio.gpio_set | sio.gpio_hi_set) apply_out(out | sio.gpio_set | (uint64_t)sio.gpio_hi_set << 32);
    if (sio.gpio_clr | sio.gpio_hi_clr) apply_out(out & ~(sio.gpio_clr | (uint64_t)sio.gpio_hi_clr << 32));
    if (sio.gpio_oe_set | sio.gpio_hi_oe_set) { dir |= sio.gpio_oe_set | (uint64_t)sio.gpio_hi_oe_set << 32; record(); }
    if (sio.fifo_wr) fifo[fifo_w++ % 64] = sio.fifo_wr;
    memset(&sio, 0, sizeof sio);
    sio.doorbell_in_set = doorbells;
    sio.cpuid = (uint32_t)core;
}
fake_sio_t *fake_sio(void) { apply_sio(); return &sio; }

static void switch_to(int other) {
    pthread_mutex_lock(&mu);
    turn = other;
    pthread_cond_broadcast(&cv);
    while (turn != core) pthread_cond_wait(&cv, &mu);
    pthread_mutex_unlock(&mu);
}
static void run_events(void) {
    while (next_ev < n_ev && ev[next_ev].at <= cyc && ev[next_ev].kind == 1) {
        const ev_t *e = &ev[next_ev++];
        const uint pin = e->ch ? CHANNEL_IO_B : CHANNEL_IO_A;
        if ((dir >> pin) & 1) { note(e->rise ? "edge into a pin set as output (contention)" : "falling edge into a pin set as output (contention)"); continue; }
        const uint32_t bit = RISING_EDGE_INTERRUPT_BIT(pin, 1);
        if (!e->rise) { note("falling edge: no interrupt armed for it"); continue; }
        if (!(fake_io_bank0.proc1_irq_ctrl.inte[pin >> 3] & bit)) { note("rising edge: interrupt not enabled"); continue; }
        note("rising edge");
        fake_io_bank0.proc1_irq_ctrl.ints[pin >> 3] |= bit;
        fake_trigger_isr();
        fake_io_bank0.proc1_irq_ctrl.ints[pin >> 3] &= ~bit;
    }
}
static uint64_t next_time(void) {
    uint64_t t = end_cyc;
    if (next_ev < n_ev && ev[next_ev].at < t) t = ev[next_ev].at;
    if (core0_wake > cyc && core0_wake < t) t = core0_wake;
    return t;
}
void fake_yield(int advance) {
    apply_sio();
    if (core == 0) { if (core1_started) switch_to(1); core0_idle = 0; return; }
    if (advance) cyc += 6;
    run_events();
    if (cyc >= end_cyc) finish();
    if (cyc >= next_core0) { next_core0 = cyc + slice; switch_to(0); }
}
fake_m33_t *fake_m33(void) {
    static fake_m33_t m;
    fake_yield(1);
    m.dwt_cyccnt = (uint32_t)cyc;
    return &m;
}
/* core1's idle loop: nothing queued and no train running, so jump to the next thing that happens */
static void idle_check(void) {
    if (core == 1 && core0_idle && !queue_get_level_unsafe(&q_core1_cmd) && !(doorbells & DOORBELL_TRAIN_RUNNING)) {
        const uint64_t t = next_time();
        if (t > cyc + slice) { cyc = t - slice; next_core0 = cyc; }
    }
}
void sleep_us(uint64_t us) {
    const uint64_t until = cyc + us * 150;
    if (core == 1) { while (cyc < until) { cyc += 6; fake_yield(0); } return; }
    core0_wake = until;
    while (cyc < until) { core0_idle = 1; fake_yield(0); }
    core0_wake = 0;
}
int getchar_timeout_us(uint32_t us) {
    (void)us;
    if (!serial_now) {
        if (next_ev < n_ev && ev[next_ev].kind == 0 && ev[next_ev].at <= cyc) { serial_now = ev[next_ev++].text; serial_pos = 0; }
        else { core0_idle = 1; fake_yield(0); return PICO_ERROR_TIMEOUT; }
    }
    const int c = serial_now[serial_pos++];
    if (c == '\n') serial_now = NULL;
    return c;
}

/* ---- queues ---- */
void queue_init(queue_t *q, uint size, uint count) {
    memset(q, 0, sizeof *q);
    q->data = calloc(count + 1, size);
    q->element_size = (uint16_t)size;
    q->element_count = (uint16_t)count;
}
bool queue_try_add(queue_t *q, const void *d) {
    fake_yield(1);
    if (queue_get_level_unsafe(q) == q->element_count) return false;
    memcpy(q->data + q->wptr * q->element_size, d, q->element_size);
    q->wptr = q->wptr + 1 > q->element_count ? 0 : q->wptr + 1;
    return true;
}
bool queue_try_peek(queue_t *q, void *d) {
    if (!queue_get_level_unsafe(q)) return false;
    memcpy(d, q->data + q->rptr * q->element_size, q->element_size);
    return true;
}
bool queue_try_remove(queue_t *q, void *d) {
    fake_yield(1);
    if (!queue_try_peek(q, d)) return false;
    q->rptr = q->rptr + 1 > q->element_count ? 0 : q->rptr + 1;
    return true;
}
uint queue_get_level(queue_t *q) { return queue_get_level_unsafe(q); }
void queue_add_blocking(queue_t *q, const void *d) { while (!queue_try_add(q, d)); }

/* ---- the second core ---- */
static void (*core1_entry)(void);
static void *core1_thread(void *a) {
    (void)a;
    core = 1;
    pthread_mutex_lock(&mu);
    while (turn != 1) pthread_cond_wait(&cv, &mu);
    pthread_mutex_unlock(&mu);
    core1_entry();
    return NULL;
}
void multicore_launch_core1(void (*f)(void)) {
    pthread_t t;
    core1_entry = f;
    core1_started = 1;
    pthread_create(&t, NULL, core1_thread, NULL);
}
bool multicore_fifo_rvalid(void) { apply_sio(); return fifo_r != fifo_w; }
uint32_t multicore_fifo_pop_blocking(void) { while (!multicore_fifo_rvalid()) fake_yield(0); return fifo[fifo_r++ % 64]; }
void multicore_fifo_push_blocking(uint32_t v) { fifo[fifo_w++ % 64] = v; }

/* spin_lock_blocking in fake_pico.h calls fake_yield(1); core1's idle loop is the main loop's queue check */
uint32_t fake_idle_hook(void) { idle_check(); return 0; }

int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "r");
    char line[1200];
    while (fgets(line, sizeof line, f)) {
        double us;
        char kind[16], rest[1100] = "";
        if (sscanf(line, "%15s %lf", kind, &us) == 2 && !strcmp(kind, "end")) { end_cyc = (uint64_t)(us * 150); continue; }
        if (sscanf(line, "%15s %lf", kind, &us) == 2 && !strcmp(kind, "slice")) { slice = (uint64_t)(us * 150); continue; }
        if (sscanf(line, "%lf %15s %1099[^\n]", &us, kind, rest) < 2) continue;
        ev_t *e = &ev[n_ev++];
        e->at = (uint64_t)(us * 150);
        if (!strcmp(kind, "serial")) { e->kind = 0; snprintf(e->text, sizeof e->text, "%s\n", rest); }
        else { e->kind = 1; sscanf(rest, "%d %15s", &e->ch, kind); e->rise = !strcmp(kind, "rise"); }
    }
    trace = fopen(argv[2], "w");
    setvbuf(stdout, NULL, _IOLBF, 0);
    fake_reset_init();
    return fw_main();
}
