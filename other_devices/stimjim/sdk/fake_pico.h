/* Stand-ins for the parts of the Raspberry Pi Pico SDK that Stimjim's firmware uses. Hardware registers become plain
 * variables; reading the cycle counter or a shared register lets the other core run and moves simulated time on. */
#pragma once
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
typedef unsigned int uint;
#define __always_inline inline __attribute__((always_inline))
#define __time_critical_func(f) f
#define __not_in_flash_func(f) f
#define __breakpoint() fake_halt()
#define pico_board_cmake_set(a, b)
#define PICO_RUNTIME_INIT_FUNC_HW(f, p) void (*const fake_reset_init)(void) = f;
#define PICO_ERROR_TIMEOUT (-1)
#define GPIO_OUT 1
#define GPIO_IN 0
#define GPIO_FUNC_SIO 5
#define PIO_FDEBUG_TXSTALL_LSB 24
#define M33_DEMCR_TRCENA_BITS (1u << 24)
#define M33_DWT_CTRL_CYCCNTENA_BITS 1u
#define PSM_FRCE_OFF_PROC1_BITS (1u << 24)
#define BUSCTRL_BUS_PRIORITY_PROC1_BITS (1u << 4)
#define IO_IRQ_BANK0 21
#define clk_sys 5
#define CLOCK_HZ 150000000u

void fake_halt(void) __attribute__((noreturn));
void fake_yield(int advance);       /* let the other core run; core1 calls also move time on */

/* registers */
typedef struct { volatile uint32_t demcr, dwt_ctrl, dwt_cyccnt; } fake_m33_t;
fake_m33_t *fake_m33(void);
#define m33_hw (fake_m33())
typedef struct { uint32_t doorbell_out_set, doorbell_out_clr, doorbell_in_set, doorbell_in_clr, gpio_set, gpio_hi_set, gpio_clr,
                 gpio_hi_clr, cpuid, gpio_oe_set, gpio_hi_oe_set, fifo_wr; } fake_sio_t;
fake_sio_t *fake_sio(void);
#define sio_hw (fake_sio())
typedef struct { struct { uint32_t inte[6], ints[6]; } proc1_irq_ctrl; uint32_t intr[6]; } fake_io_bank0_t;
extern fake_io_bank0_t fake_io_bank0;
#define io_bank0_hw (&fake_io_bank0)
typedef struct { uint32_t frce_off; } fake_psm_t;
extern fake_psm_t fake_psm;
#define psm_hw (&fake_psm)
typedef struct { uint32_t priority; } fake_bus_t;
extern fake_bus_t fake_bus;
#define bus_ctrl_hw (&fake_bus)
static inline void hw_set_bits(volatile uint32_t *a, uint32_t m) { *a |= m; }
static inline void hw_clear_bits(volatile uint32_t *a, uint32_t m) { *a &= ~m; }

/* gpio */
void gpio_put(uint pin, bool v);
bool gpio_get_out_level(uint pin);
void gpio_set_mask64(uint64_t m);
void gpio_clr_mask64(uint64_t m);
void gpio_set_dir(uint pin, bool out);
void gpio_set_dir_out_masked64(uint64_t m);
static inline void gpio_set_pulls(uint p, bool up, bool down) { (void)p; (void)up; (void)down; }
static inline void gpio_init(uint p) { gpio_set_dir(p, GPIO_IN); }
static inline void gpio_set_function_masked64(uint64_t m, int f) { (void)m; (void)f; }

/* clocks, irq, time */
static inline uint32_t clock_get_hz(int c) { (void)c; return CLOCK_HZ; }
typedef void (*irq_handler_t)(void);
extern irq_handler_t fake_trigger_isr;
static inline void irq_set_exclusive_handler(int n, irq_handler_t h) { (void)n; fake_trigger_isr = h; }
static inline void irq_set_enabled(int n, bool e) { (void)n; (void)e; }
void sleep_us(uint64_t us);
static inline void sleep_ms(uint32_t ms) { sleep_us(1000ull * ms); }
static inline bool stdio_init_all(void) { return true; }
int getchar_timeout_us(uint32_t us);
static inline void stdio_putchar_raw(int c) { putchar(c); }

/* queues and spin locks */
typedef struct { uint32_t spin_lock; } fake_lock_core_t;
typedef struct { fake_lock_core_t core; uint8_t *data; uint16_t wptr, rptr, element_size, element_count; } queue_t;
uint32_t fake_idle_hook(void);
static inline uint32_t spin_lock_blocking(uint32_t l) { (void)l; fake_idle_hook(); fake_yield(1); return 0; }
static inline void spin_unlock(uint32_t l, uint32_t s) { (void)l; (void)s; }
static inline void lock_internal_spin_unlock_with_notify(fake_lock_core_t *c, uint32_t s) { (void)c; (void)s; }
static inline uint queue_get_level_unsafe(queue_t *q) { int r = (int)q->wptr - (int)q->rptr; return r < 0 ? r + q->element_count + 1 : r; }
void queue_init(queue_t *q, uint size, uint count);
bool queue_try_add(queue_t *q, const void *d);
bool queue_try_remove(queue_t *q, void *d);
bool queue_try_peek(queue_t *q, void *d);
uint queue_get_level(queue_t *q);
void queue_add_blocking(queue_t *q, const void *d);

/* multicore */
void multicore_launch_core1(void (*f)(void));
static inline void multicore_doorbell_claim(uint n, uint m) { (void)n; (void)m; }
bool multicore_fifo_rvalid(void);
uint32_t multicore_fifo_pop_blocking(void);
void multicore_fifo_push_blocking(uint32_t v);
static inline bool multicore_fifo_wready(void) { return true; }

/* PIO: only what moves data. A DAC frame is recorded per channel; an ADC read returns the board's simulated reading. */
typedef struct { uint32_t fdebug; } fake_pio_t;
typedef fake_pio_t *PIO;
extern fake_pio_t fake_pio[2];
#define pio0 (&fake_pio[0])
#define pio1 (&fake_pio[1])
typedef struct { int unused; } pio_sm_config;
struct pio_program { const uint16_t *instructions; uint8_t length; int8_t origin; };
#define pio_get_default_sm_config() ((pio_sm_config){0})
#define sm_config_set_wrap(...) ((void)0)
#define sm_config_set_sideset(...) ((void)0)
#define sm_config_set_out_pins(...) ((void)0)
#define sm_config_set_in_pins(...) ((void)0)
#define sm_config_set_sideset_pins(...) ((void)0)
#define sm_config_set_out_shift(...) ((void)0)
#define sm_config_set_in_shift(...) ((void)0)
#define sm_config_set_clkdiv(...) ((void)0)
#define pio_gpio_init(...) ((void)0)
#define pio_sm_set_consecutive_pindirs(...) ((void)0)
#define pio_sm_init(...) ((void)0)
#define pio_set_gpio_base(...) ((void)0)
#define pio_sm_claim(...) ((void)0)
#define pio_add_program(p, prog) 0u
#define pio_sm_restart(...) ((void)0)
#define pio_sm_exec(...) ((void)0)
#define pio_encode_jmp(x) 0u
static inline void pio_sm_set_enabled(PIO p, uint sm, bool e) { (void)p; (void)sm; (void)e; }
static inline bool pio_sm_is_tx_fifo_full(PIO p, uint sm) { (void)p; (void)sm; return false; }
void pio_sm_put(PIO p, uint sm, uint32_t v);
bool pio_sm_is_rx_fifo_empty(PIO p, uint sm);
uint32_t pio_sm_get(PIO p, uint sm);
