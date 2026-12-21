// The simulated Pulse Pal 3 board: FlexPWM3 timer and LDAC latch, AD5754R DAC, trigger inputs, USB serial,
// microSD, EEPROM, screen. Driven by a script; writes a log on stdout.
//
// Script lines (times in microseconds):   end T | T serial HEX.. | T serialgap GAP_US HEX.. | T edge 1|2 rise|fall | T click
// Log lines (times in ns):                 D t ch code   (an output changed)   S t hex (bytes sent to the PC)
//                                          L t text      (the screen changed)  R t (software reset)   E t (end)
#include <algorithm>
#include "Arduino.h"
#undef min
#undef max

extern byte dacMap[4];
extern void setup();
extern void loop();

namespace sim {
uint64_t now = 0, endTime = 0;
bool irqOn = true, inIsr = false;
std::map<std::string, std::vector<uint8_t>> files;

static const uint64_t PERIOD = 10000, LATCH = 7500;   // ns: timer period, and LDAC pulse after each tick (VAL4)
static bool timerRun = false, nvicOn = false, rf = false;
static void (*vector)() = nullptr;
static uint64_t t0 = 0, nextTick = UINT64_MAX, nextLatch = UINT64_MAX;
static uint32_t pinMux[256];
static uint8_t pinLevel[256];
static uint16_t dacIn[8], dacOut[8];
static std::vector<uint8_t> spiWord;
static bool syncLow = false;

struct Edge { uint64_t t; int line; bool rise; };
static std::vector<Edge> edges; static size_t edgeIdx = 0;
static std::vector<std::pair<uint64_t, uint8_t>> rx; static size_t rxIdx = 0;
static std::vector<uint64_t> clicks; static size_t clickIdx = 0; static uint64_t clickRelease = 0;
static IMXRT_GPIO_t *gpio9 = nullptr;

static void latchDac() {
  for (int i = 0; i < 4; i++) {
    int a = dacMap[i];
    if (dacOut[a] != dacIn[a]) { dacOut[a] = dacIn[a]; printf("D %llu %d %u\n", (unsigned long long)now, i + 1, dacOut[a]); }
  }
}
static void spiCommit() {
  if (spiWord.size() == 3) {
    uint8_t reg = (spiWord[0] >> 3) & 7, addr = spiWord[0] & 7;
    uint16_t data = (spiWord[1] << 8) | spiWord[2];
    if (reg == 0) {
      if (addr == 4) for (int a = 0; a < 4; a++) dacIn[a] = data;
      else if (addr < 4) dacIn[addr] = data;
    }
  } else if (!spiWord.empty()) {
    printf("X %llu spi word of %zu bytes\n", (unsigned long long)now, spiWord.size());
  }
  spiWord.clear();
}
static void finish() { printf("E %llu\n", (unsigned long long)now); fflush(stdout); exit(0); }

static uint64_t nextEvent() {
  uint64_t t = std::min(nextTick, nextLatch);
  if (edgeIdx < edges.size()) t = std::min(t, edges[edgeIdx].t);
  if (rxIdx < rx.size()) t = std::min(t, rx[rxIdx].first);
  if (clickIdx < clicks.size()) t = std::min(t, clicks[clickIdx]);
  if (clickRelease) t = std::min(t, clickRelease);
  return std::min(t, endTime);
}

void service() {
  bool run = (IMXRT_FLEXPWM3.MCTRL & FLEXPWM_MCTRL_RUN(2)) && (IMXRT_FLEXPWM3.SM[1].INTEN & FLEXPWM_SMINTEN_RIE);
  if (run && !timerRun) { t0 = now; nextTick = t0 + PERIOD; nextLatch = t0 + LATCH; }
  if (!run) { nextTick = nextLatch = UINT64_MAX; }
  timerRun = run;
  for (;;) {
    uint64_t t = std::min(nextTick, nextLatch);
    if (edgeIdx < edges.size()) t = std::min(t, edges[edgeIdx].t);
    if (clickIdx < clicks.size()) t = std::min(t, clicks[clickIdx]);
    if (clickRelease) t = std::min(t, clickRelease);
    if (t > now) break;
    if (t == nextLatch) {
      bool masked = IMXRT_FLEXPWM3.MASK.v & FLEXPWM_MASK_MASKB(2);
      if (pinMux[28] == 1 && !masked) latchDac();
      nextLatch += PERIOD;
    } else if (t == nextTick) {
      rf = true; nextTick += PERIOD;
    } else if (edgeIdx < edges.size() && t == edges[edgeIdx].t) {
      Edge e = edges[edgeIdx++];
      int pin = e.line == 1 ? 2 : 3;
      uint8_t level = e.rise ? 0 : 1;                       // the input circuit inverts: a TTL high reads low
      if (pinLevel[pin] != level) {
        pinLevel[pin] = level;
        if (gpio9) { uint32_t m = digitalPinToBitMask(pin); if (gpio9->EDGE_SEL & m) gpio9->ISR.v |= m; }
      }
    } else if (clickIdx < clicks.size() && t == clicks[clickIdx]) {
      clickIdx++; pinLevel[36] = 0; clickRelease = now + 100000000ULL;
    } else if (clickRelease && t == clickRelease) {
      pinLevel[36] = 1; clickRelease = 0;
    }
  }
  if (now >= endTime) finish();
  if (rf && timerRun && nvicOn && vector && irqOn && !inIsr) {
    inIsr = true; vector(); inIsr = false;
  }
}
static void advanceTo(uint64_t t) {
  while (now < t) {
    uint64_t n = std::min(t, nextEvent());
    now = n > now ? n : t;
    service();
  }
}
void step(uint32_t ns) { advanceTo(now + ns); service(); }
// A polling loop that finds nothing. Never skips more than one timer period: with the timer stopped, jumping to the
// next event would hide quiet time from firmware that measures it (discardUntilQuiet() after a comm failure).
void idle() { if (inIsr) { step(10); return; } uint64_t n = std::min(nextEvent(), now + PERIOD); advanceTo(n > now ? n : now + 10); }
}  // namespace sim

using namespace sim;

// ---- pins ----
void pinMode(uint8_t pin, uint8_t mode) {
  pinMux[pin] = 5;  // GPIO
  if (mode == INPUT_PULLUP && pin != 2 && pin != 3) pinLevel[pin] = 1;
  step(20);
}
void digitalWrite(uint8_t pin, uint8_t val) {
  val = val ? 1 : 0;
  if (pin == 34) {                                          // DAC SYNC
    if (val && syncLow) spiCommit();
    syncLow = !val;
  }
  if (pin == 28 && pinMux[28] != 1) {                      // LDAC as a GPIO: the falling edge latches
    if (pinLevel[28] && !val) latchDac();
  }
  pinLevel[pin] = val;
  step(5);
}
uint8_t digitalRead(uint8_t pin) { step(5); return pinLevel[pin]; }
int analogRead(uint8_t) { step(10000); return 512; }

uint32_t millis() { step(10); return (uint32_t)(now / 1000000ULL); }
uint32_t micros() { step(10); return (uint32_t)(now / 1000ULL); }
void delay(uint32_t ms) { step(ms * 1000000ULL > UINT32_MAX ? UINT32_MAX : ms * 1000000U); }
void delayMicroseconds(uint32_t us) { step(us * 1000); }
void delayNanoseconds(uint32_t ns) { step(ns); }
void yield() { idle(); }
void noInterrupts() { irqOn = false; }
void interrupts() { irqOn = true; service(); }
void attachInterruptVector(int irq, void (*fn)()) { if (irq == IRQ_FLEXPWM3_1) vector = fn; }
void NVIC_ENABLE_IRQ_(int irq) { if (irq == IRQ_FLEXPWM3_1) nvicOn = true; service(); }
void NVIC_DISABLE_IRQ_(int irq) { if (irq == IRQ_FLEXPWM3_1) nvicOn = false; }
uint32_t sim_cyccnt() { step(2); return (uint32_t)(now * 600 / 1000); }
SimResetReg SCB_AIRCR;
SimResetReg &SimResetReg::operator=(uint32_t) { printf("R %llu\n", (unsigned long long)now); finish(); return *this; }

IMXRT_FLEXPWM_t IMXRT_FLEXPWM3;
SimCnt::operator uint16_t() const { step(10); return (uint16_t)(((now - t0) % PERIOD) * 150 / 1000); }
SimSts &SimSts::operator=(uint16_t v) { if (v & FLEXPWM_SMSTS_RF) rf = false; step(10); return *this; }
SimSts::operator uint16_t() const { step(10); return rf ? FLEXPWM_SMSTS_RF : 0; }
SimW1C::operator uint32_t() const { step(10); return v; }

static IMXRT_GPIO_t theGpio9;
void *portOutputRegister(uint8_t pin) { if (pin == 2 || pin == 3) { gpio9 = &theGpio9; return &theGpio9; } static IMXRT_GPIO_t other; return &other; }
volatile uint32_t *portConfigRegister(uint8_t pin) { return &pinMux[pin]; }
uint32_t digitalPinToBitMask(uint8_t pin) { return pin == 2 ? (1u << 4) : pin == 3 ? (1u << 5) : 0; }

// ---- USB serial ----
usb_serial_class Serial;
int usb_serial_class::available() {
  step(20);
  size_t k = rxIdx; while (k < rx.size() && rx[k].first <= now) k++;
  if (k == rxIdx) { idle(); k = rxIdx; while (k < rx.size() && rx[k].first <= now) k++; }
  return (int)(k - rxIdx);
}
int usb_serial_class::read() { if (rxIdx < rx.size() && rx[rxIdx].first <= now) return rx[rxIdx++].second; return -1; }
size_t usb_serial_class::readBytes(char *buf, size_t n) {
  size_t k = 0; while (k < n && rxIdx < rx.size() && rx[rxIdx].first <= now) buf[k++] = rx[rxIdx++].second;
  step(20 + 10 * k); return k;
}
size_t usb_serial_class::write(uint8_t c) { return write(&c, 1); }
size_t usb_serial_class::write(const uint8_t *b, size_t n) {
  printf("S %llu ", (unsigned long long)now); for (size_t i = 0; i < n; i++) printf("%02x", b[i]); printf("\n");
  step(200); return n;
}

// ---- SPI ----
SPIClass SPI;
uint8_t SPIClass::transfer(uint8_t b) { if (syncLow) spiWord.push_back(b); step(377); return 0; }
void SPIClass::transfer(void *buf, size_t n) { for (size_t i = 0; i < n; i++) transfer(((uint8_t *)buf)[i]); }
EEPROMClass EEPROM;

// ---- microSD ----
static std::string base(const char *p) { std::string s(p); size_t k = s.rfind('/'); return k == std::string::npos ? s : s.substr(k + 1); }
bool File32::open(const char *path, int flags) {
  std::string n = base(path);
  if (n == "Pulse_Pal" || n.empty()) { dir = true; open_ = true; nextIdx = 0; return true; }
  if (!(flags & O_CREAT) && !files.count(n)) { open_ = false; return false; }
  if (flags & O_TRUNC) files[n].clear(); else files[n];
  name = n; pos = 0; open_ = true; dir = false; werr = false; step(200000); return true;
}
bool File32::openNext(File32 *d, int) {
  if (d->nextIdx >= files.size()) return false;
  auto it = files.begin(); std::advance(it, d->nextIdx++);
  name = it->first; pos = 0; open_ = true; dir = false; return true;
}
size_t File32::getName(char *buf, size_t n) { snprintf(buf, n, "%s", name.c_str()); return strlen(buf); }
int File32::read() { auto &f = files[name]; if (pos >= f.size()) return -1; return f[pos++]; }
int File32::read(void *buf, size_t n) {
  auto &f = files[name]; size_t k = 0; while (k < n && pos < f.size()) ((uint8_t *)buf)[k++] = f[pos++]; step(1000); return (int)k;
}
size_t File32::write(uint8_t b) { return write(&b, 1); }
size_t File32::write(const void *buf, size_t n) {
  auto &f = files[name]; for (size_t i = 0; i < n; i++) { if (pos < f.size()) f[pos] = ((const uint8_t *)buf)[i]; else f.push_back(((const uint8_t *)buf)[i]); pos++; }
  step(1000); return n;
}
uint32_t File32::fileSize() { return files.count(name) ? files[name].size() : 0; }
bool SdFat32::remove(const char *n) { return files.erase(base(n)) > 0; }
bool SdFat32::exists(const char *n) { return files.count(base(n)) > 0; }
bool FatFormatter::format(SimCard *, uint8_t *, Print *) { files.clear(); return true; }

// ---- screen ----
static std::vector<std::pair<std::pair<int, int>, char>> glyphs;
static std::string lastScreen;
void U8G2::clearBuffer() { glyphs.clear(); }
uint16_t U8G2::drawGlyph(int x, int y, uint16_t c) { glyphs.push_back({{y, x}, (char)c}); return 8; }
void U8G2::sendBuffer() {
  auto g = glyphs; std::sort(g.begin(), g.end());
  std::string s; int lastY = -1;
  for (auto &e : g) { if (lastY != -1 && e.first.first != lastY) s += '|'; lastY = e.first.first; s += e.second; }
  if (s != lastScreen) { lastScreen = s; printf("L %llu %s\n", (unsigned long long)now, s.c_str()); }
  step(2000);
}
const uint8_t u8g2_font_10x20_tf[1] = {0}, u8g2_font_4x6_tf[1] = {0}, u8g2_font_5x7_tf[1] = {0}, u8g2_font_5x8_tf[1] = {0},
    u8g2_font_6x10_tf[1] = {0}, u8g2_font_6x12_tf[1] = {0}, u8g2_font_6x13_tf[1] = {0}, u8g2_font_7x13_tf[1] = {0},
    u8g2_font_7x14_tf[1] = {0}, u8g2_font_8x13_tf[1] = {0}, u8g2_font_9x15_tf[1] = {0}, u8g2_font_9x18_tf[1] = {0};
usb_string_descriptor_struct usb_string_serial_number = {2 + 2 * 8, 3, {'2', '0', '3', '4', '5', '4', '2', '0'}};

static uint64_t rng = 1;
long random(long hi) { rng = rng * 6364136223846793005ULL + 1442695040888963407ULL; return hi > 0 ? (long)((rng >> 33) % hi) : 0; }
long random(long lo, long hi) { return lo + random(hi - lo); }
void randomSeed(unsigned long s) { rng = s; }

// ---- script ----
static int hexval(char c) { return isdigit(c) ? c - '0' : tolower(c) - 'a' + 10; }
int main(int argc, char **argv) {
  if (argc < 2) { fprintf(stderr, "usage: pulsepal SCRIPT\n"); return 2; }
  FILE *f = fopen(argv[1], "r"); if (!f) { perror(argv[1]); return 2; }
  char line[1 << 16];
  for (int p = 0; p < 256; p++) pinLevel[p] = 0;
  pinLevel[2] = pinLevel[3] = 1; pinLevel[36] = 1;
  for (int p = 18; p <= 22; p++) pinLevel[p] = 1;
  for (int a = 0; a < 8; a++) dacIn[a] = dacOut[a] = 32768;
  while (fgets(line, sizeof line, f)) {
    char kind[32] = {0}; double t = 0; int n = 0;
    if (line[0] == '#' || line[0] == '\n') continue;
    if (sscanf(line, "end %lf", &t) == 1) { endTime = (uint64_t)(t * 1000); continue; }
    if (sscanf(line, "%lf %31s %n", &t, kind, &n) < 2) continue;
    uint64_t ns = (uint64_t)(t * 1000);
    std::string k(kind); const char *p = line + n;
    if (k == "serial" || k == "serialgap") {
      double gap = 0; int m = 0;
      if (k == "serialgap") { sscanf(p, "%lf %n", &gap, &m); p += m; }
      uint64_t tt = ns;
      while (*p && *p != '\n') { if (isxdigit(p[0]) && isxdigit(p[1])) { rx.push_back({tt, (uint8_t)(hexval(p[0]) * 16 + hexval(p[1]))}); p += 2; tt += (uint64_t)(gap * 1000); } else p++; }
    } else if (k == "edge") {
      int ln = 0; char dir[8] = {0}; sscanf(p, "%d %7s", &ln, dir); edges.push_back({ns, ln, std::string(dir) == "rise"});
    } else if (k == "click") clicks.push_back(ns);
  }
  std::stable_sort(rx.begin(), rx.end(), [](auto &a, auto &b) { return a.first < b.first; });
  std::stable_sort(edges.begin(), edges.end(), [](auto &a, auto &b) { return a.t < b.t; });
  if (!endTime) endTime = 10000000000ULL;
  setup();
  for (;;) loop();
}
