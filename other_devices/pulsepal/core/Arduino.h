// Simulated Teensy 4.1 core for running the unmodified Pulse Pal 3 firmware on a computer.
// Time is virtual (nanoseconds). Every call into this core advances it a little and services the
// simulated hardware: the FlexPWM3 timer tick and its LDAC latch pulse, trigger inputs, USB bytes.
#pragma once
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <ctype.h>
#include <string>
#include <vector>
#include <map>

typedef uint8_t byte;
typedef bool boolean;

#define F_CPU 600000000
#define F_BUS_ACTUAL 150000000
#define FLASHMEM
#define DMAMEM
#define EXTMEM
#define PROGMEM
#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1
#define INPUT_PULLUP 2
#define INPUT_PULLDOWN 3
#define INPUT_DISABLE 5
#define MSBFIRST 1
#define SPI_MODE0 0
#define SPI_MODE1 1
#define SPI_MODE2 2
#define SPI_MODE3 3
#define bitSet(v, b) ((v) |= (1UL << (b)))
#define bitClear(v, b) ((v) &= ~(1UL << (b)))
#define bitRead(v, b) (((v) >> (b)) & 1)

// ---- the simulation ----
namespace sim {
extern uint64_t now;                 // virtual time, ns
void step(uint32_t ns);              // advance time and service the hardware
void service();
void idle();                          // loop() is waiting: jump to the next event
extern bool irqOn, inIsr;
}

// ---- pins ----
void pinMode(uint8_t pin, uint8_t mode);
void digitalWrite(uint8_t pin, uint8_t val);
uint8_t digitalRead(uint8_t pin);
static inline void digitalWriteFast(uint8_t pin, uint8_t val) { digitalWrite(pin, val); }
static inline uint8_t digitalReadFast(uint8_t pin) { return digitalRead(pin); }
int analogRead(uint8_t pin);
static inline void analogReadResolution(int) {}
static inline void analogReadAveraging(int) {}

// ---- time ----
uint32_t millis();
uint32_t micros();
void delay(uint32_t ms);
void delayMicroseconds(uint32_t us);
void delayNanoseconds(uint32_t ns);
void yield();
class elapsedMillis {
  uint32_t ms;
 public:
  elapsedMillis() { ms = millis(); }
  elapsedMillis(uint32_t v) { ms = millis() - v; }
  operator uint32_t() const { return millis() - ms; }
  elapsedMillis &operator=(uint32_t v) { ms = millis() - v; return *this; }
};
class elapsedMicros {
  uint32_t us;
 public:
  elapsedMicros() { us = micros(); }
  elapsedMicros(uint32_t v) { us = micros() - v; }
  operator uint32_t() const { return micros() - us; }
  elapsedMicros &operator=(uint32_t v) { us = micros() - v; return *this; }
};

// ---- interrupts ----
void noInterrupts();
void interrupts();
static inline void __disable_irq() { noInterrupts(); }
static inline void __enable_irq() { interrupts(); }
#define IRQ_FLEXPWM3_1 1
#define IRQ_GPIO6789 2
void attachInterruptVector(int irq, void (*fn)());
void NVIC_ENABLE_IRQ_(int irq);
void NVIC_DISABLE_IRQ_(int irq);
#define NVIC_ENABLE_IRQ(n) NVIC_ENABLE_IRQ_(n)
#define NVIC_DISABLE_IRQ(n) NVIC_DISABLE_IRQ_(n)
#define NVIC_SET_PRIORITY(n, p) ((void)0)
uint32_t sim_cyccnt();
#define ARM_DWT_CYCCNT (sim_cyccnt())
struct SimResetReg { SimResetReg &operator=(uint32_t v); };
extern SimResetReg SCB_AIRCR;

// ---- FlexPWM3 (only what the firmware touches) ----
struct SimCnt { operator uint16_t() const; };
struct SimSts { SimSts &operator=(uint16_t v); operator uint16_t() const; };
struct SimMask { uint16_t v = 0; SimMask &operator=(uint16_t x) { v = x; sim::service(); return *this; } operator uint16_t() const { return v; } };
struct SimSM {
  SimCnt CNT; uint16_t INIT, CTRL2, CTRL, VAL0, FRACVAL1, VAL1, FRACVAL2, VAL2, FRACVAL3, VAL3, FRACVAL4, VAL4, FRACVAL5, VAL5,
      FRCTRL, OCTRL; SimSts STS; uint16_t INTEN, DMAEN, TCTRL, DISMAP0, DISMAP1, DTCNT0, DTCNT1;
};
struct IMXRT_FLEXPWM_t { SimSM SM[4]; uint16_t OUTEN; SimMask MASK; uint16_t SWCOUT, DTSRCSEL, MCTRL, MCTRL2, FCTRL, FSTS, FFILT, FTST, FCTRL2; };
extern IMXRT_FLEXPWM_t IMXRT_FLEXPWM3;
#define FLEXPWM_SMCTRL2_INDEP (1 << 13)
#define FLEXPWM_SMCTRL2_WAITEN (1 << 14)
#define FLEXPWM_SMCTRL2_DBGEN (1 << 15)
#define FLEXPWM_SMCTRL2_FRCEN (1 << 2)
#define FLEXPWM_SMCTRL2_FORCE (1 << 6)
#define FLEXPWM_SMCTRL_FULL (1 << 10)
#define FLEXPWM_SMCTRL_PRSC(n) (((n) & 7) << 4)
#define FLEXPWM_SMOCTRL_POLB (1 << 9)
#define FLEXPWM_SMSTS_RF (1 << 12)
#define FLEXPWM_SMINTEN_RIE (1 << 12)
#define FLEXPWM_OUTEN_PWMB_EN(n) (((n) & 15) << 4)
#define FLEXPWM_MCTRL_RUN(n) (((n) & 15) << 8)
#define FLEXPWM_MCTRL_CLDOK(n) (((n) & 15) << 4)
#define FLEXPWM_MCTRL_LDOK(n) ((n) & 15)
#define FLEXPWM_MASK_MASKB(n) (((n) & 15) << 4)
#define FLEXPWM_MASK_UPDATE_MASK(n) (((n) & 15) << 12)

// ---- GPIO ports (trigger edge latches) ----
struct SimW1C { uint32_t v = 0; SimW1C &operator=(uint32_t x) { v &= ~x; return *this; } operator uint32_t() const; };
struct IMXRT_GPIO_t { uint32_t DR, GDIR, PSR, ICR1, ICR2, IMR; SimW1C ISR; uint32_t EDGE_SEL, DR_SET, DR_CLEAR, DR_TOGGLE; };
void *portOutputRegister(uint8_t pin);
volatile uint32_t *portConfigRegister(uint8_t pin);
uint32_t digitalPinToBitMask(uint8_t pin);

// ---- Print, Serial ----
class Print {
 public:
  virtual size_t write(uint8_t c) = 0;
  virtual size_t write(const uint8_t *b, size_t n) { size_t k = 0; while (n--) k += write(*b++); return k; }
  size_t write(const char *s) { return write((const uint8_t *)s, strlen(s)); }
  size_t print(const char *s) { return write(s); }
  size_t print(char c) { return write((uint8_t)c); }
  size_t print(int v) { char b[16]; snprintf(b, 16, "%d", v); return write(b); }
  size_t print(unsigned v) { char b[16]; snprintf(b, 16, "%u", v); return write(b); }
  size_t print(long v) { char b[24]; snprintf(b, 24, "%ld", v); return write(b); }
  size_t print(unsigned long v) { char b[24]; snprintf(b, 24, "%lu", v); return write(b); }
  size_t print(double v, int d = 2) { char b[32]; snprintf(b, 32, "%.*f", d, v); return write(b); }
  size_t println(const char *s) { return print(s) + write("\r\n"); }
  size_t println() { return write("\r\n"); }
  virtual ~Print() {}
};
class usb_serial_class : public Print {
 public:
  void begin(long) {}
  int available();
  int read();
  size_t readBytes(char *buf, size_t n);
  size_t write(uint8_t c) override;
  size_t write(const uint8_t *b, size_t n) override;
  using Print::write;
  void send_now() {}
  void flush() {}
  operator bool() { return true; }
};
extern usb_serial_class Serial;

// ---- String (only what the firmware uses) ----
class String {
  std::string s;
 public:
  String(const char *c = "") : s(c) {}
  String &operator=(const char *c) { s = c; return *this; }
  String operator+(char c) const { String r(*this); r.s += c; return r; }
  String operator+(const char *c) const { String r(*this); r.s += c; return r; }
  const char *c_str() const { return s.c_str(); }
  unsigned length() const { return s.size(); }
  void toCharArray(char *buf, unsigned n) const { if (!n) return; size_t k = s.size() < n - 1 ? s.size() : n - 1; memcpy(buf, s.data(), k); buf[k] = 0; }
};

// ---- SPI ----
struct SPISettings { SPISettings(uint32_t = 0, uint8_t = 0, uint8_t = 0) {} };
class SPIClass {
 public:
  void begin() {}
  void beginTransaction(SPISettings) {}
  void endTransaction() {}
  uint8_t transfer(uint8_t b);
  void transfer(void *buf, size_t n);
};
extern SPIClass SPI;

// ---- EEPROM ----
class EEPROMClass {
 public:
  uint8_t mem[4284];
  EEPROMClass() { memset(mem, 0, sizeof mem); }
  template <class T> T &get(int a, T &t) { memcpy(&t, mem + a, sizeof(T)); return t; }
  template <class T> const T &put(int a, const T &t) { memcpy(mem + a, &t, sizeof(T)); sim::step(20000 * sizeof(T)); return t; }
  uint8_t read(int a) { return mem[a]; }
  void write(int a, uint8_t v) { mem[a] = v; }
  void update(int a, uint8_t v) { mem[a] = v; }
};
extern EEPROMClass EEPROM;

// ---- microSD (in memory, one folder) ----
#define O_READ 0x01
#define O_RDONLY 0x01
#define O_WRITE 0x02
#define O_RDWR 0x03
#define O_CREAT 0x10
#define O_TRUNC 0x20
#define O_APPEND 0x40
#define FIFO_SDIO 0
#define SPI_FULL_SPEED 0
struct SdioConfig { SdioConfig(int = 0) {} };
struct SimCard {};
class File32 {
 public:
  std::string name; size_t pos = 0; bool open_ = false, dir = false, werr = false; size_t nextIdx = 0;
  bool open(const char *path, int flags = O_READ);
  bool openNext(File32 *dirf, int flags = O_READ);
  size_t getName(char *buf, size_t n);
  int read();
  int read(void *buf, size_t n);
  size_t write(uint8_t b);
  size_t write(const void *buf, size_t n);
  bool close() { open_ = false; return true; }
  bool rewind() { pos = 0; return true; }
  void rewindDirectory() { nextIdx = 0; }
  uint32_t fileSize();
  bool isOpen() const { return open_; }
  bool getWriteError() const { return werr; }
  operator bool() const { return open_; }
};
typedef File32 FsFile;
class SdFat32 {
 public:
  bool begin(SdioConfig) { return true; }
  bool begin(int, int) { return true; }
  bool chdir(const char *) { return true; }
  bool mkdir(const char *) { return true; }
  bool remove(const char *name);
  bool exists(const char *name);
  SimCard *card() { static SimCard c; return &c; }
  void initErrorHalt() { fprintf(stderr, "sd.initErrorHalt\n"); exit(3); }
};
typedef SdFat32 SdFs;
class FatFormatter { public: bool format(SimCard *, uint8_t *, Print *); };
namespace sim { extern std::map<std::string, std::vector<uint8_t>> files; }

// ---- display (u8g2): records the characters drawn, so the harness can read the screen ----
typedef const void *u8g2_cb_t;
#define U8G2_R0 nullptr
#define U8X8_HAVE_2ND_HW_SPI 1
class U8G2 {
 public:
  void begin() {}
  void clearBuffer();
  void sendBuffer();
  void sendF(const char *, ...) {}
  void setContrast(uint8_t) {}
  void setPowerSave(uint8_t) {}
  void setDrawColor(uint8_t) {}
  void setFont(const uint8_t *) {}
  void drawFrame(int, int, int, int) {}
  void drawBox(int, int, int, int) {}
  void drawPixel(int, int) {}
  void drawVLine(int, int, int) {}
  void drawHLine(int, int, int) {}
  void drawXBMP(int, int, int, int, const uint8_t *) {}
  void drawXBMP(int, int, int, int, const char *) {}
  uint16_t drawGlyph(int x, int y, uint16_t c);
  int getDisplayWidth() { return 256; }
  int getDisplayHeight() { return 64; }
  int getFontAscent() { return 13; }
  int getMaxCharHeight() { return 16; }
  int getMaxCharWidth() { return 16; }
};
class U8G2_SSD1322_NHD_128X64_F_2ND_4W_HW_SPI : public U8G2 { public: U8G2_SSD1322_NHD_128X64_F_2ND_4W_HW_SPI(u8g2_cb_t, int, int, int) {} };
extern const uint8_t u8g2_font_10x20_tf[], u8g2_font_4x6_tf[], u8g2_font_5x7_tf[], u8g2_font_5x8_tf[], u8g2_font_6x10_tf[],
    u8g2_font_6x12_tf[], u8g2_font_6x13_tf[], u8g2_font_7x13_tf[], u8g2_font_7x14_tf[], u8g2_font_8x13_tf[],
    u8g2_font_9x15_tf[], u8g2_font_9x18_tf[];

// ---- USB serial number ----
struct usb_string_descriptor_struct { uint8_t bLength, bDescriptorType; uint16_t wString[10]; };
extern usb_string_descriptor_struct usb_string_serial_number;

#define siprintf sprintf
#define sniprintf snprintf
long random(long hi);
long random(long lo, long hi);
void randomSeed(unsigned long s);
#ifndef min
#define min(a, b) ((a) < (b) ? (a) : (b))
#define max(a, b) ((a) > (b) ? (a) : (b))
#endif
#define constrain(x, lo, hi) ((x) < (lo) ? (lo) : ((x) > (hi) ? (hi) : (x)))
