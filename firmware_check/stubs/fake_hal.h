/* Just enough of ST's HAL to compile the IPG's command code on a computer. Nothing here drives hardware. */
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include <math.h>
#define UNUSED(x) ((void)(x))
typedef enum { HAL_OK, HAL_ERROR, HAL_BUSY, HAL_TIMEOUT } HAL_StatusTypeDef;
typedef enum { GPIO_PIN_RESET, GPIO_PIN_SET } GPIO_PinState;
typedef struct { int unused; } GPIO_TypeDef;
extern GPIO_TypeDef fake_gpio;
#define GPIOA (&fake_gpio)
#define GPIOB (&fake_gpio)
#define GPIOC (&fake_gpio)
#define GPIOD (&fake_gpio)
#define GPIOE (&fake_gpio)
#define GPIOF (&fake_gpio)
#define GPIOG (&fake_gpio)
#define GPIOH (&fake_gpio)
#define GPIO_PIN_0 1U
#define GPIO_PIN_1 2U
#define GPIO_PIN_2 4U
#define GPIO_PIN_3 8U
#define GPIO_PIN_4 16U
#define GPIO_PIN_5 32U
#define GPIO_PIN_6 64U
#define GPIO_PIN_7 128U
#define GPIO_PIN_8 256U
#define GPIO_PIN_9 512U
#define GPIO_PIN_10 1024U
#define GPIO_PIN_11 2048U
#define GPIO_PIN_12 4096U
#define GPIO_PIN_13 8192U
#define GPIO_PIN_14 16384U
#define GPIO_PIN_15 32768U
#define ADC_CHANNEL_VBAT 0U
#define ADC_CHANNEL_5 5U
#define ADC_CHANNEL_6 6U
GPIO_PinState HAL_GPIO_ReadPin(const GPIO_TypeDef *port, uint16_t pin);
void HAL_Delay(uint32_t ms);
void HAL_NVIC_SystemReset(void);

typedef struct { uint32_t INIT; } CRC_TypeDef;
typedef struct { uint32_t InitValue; } CRC_InitTypeDef;
typedef struct { CRC_TypeDef *Instance; CRC_InitTypeDef Init; uint16_t value; } CRC_HandleTypeDef;
extern CRC_HandleTypeDef hcrc;
uint32_t HAL_CRC_Calculate(CRC_HandleTypeDef *h, uint32_t *data, uint32_t len);
uint32_t HAL_CRC_Accumulate(CRC_HandleTypeDef *h, uint32_t *data, uint32_t len);
#define __HAL_CRC_DR_RESET(h) ((h)->value = (uint16_t)(h)->Instance->INIT)
#define __HAL_CRC_INITIALCRCVALUE_CONFIG(h, v) ((h)->Instance->INIT = (v))

typedef struct { uint8_t Hours, Minutes, Seconds; } RTC_TimeTypeDef;
typedef struct { uint8_t Year, Month, Date; } RTC_DateTypeDef;
typedef int RTC_HandleTypeDef;
extern RTC_HandleTypeDef hrtc;
#define RTC_FORMAT_BIN 0U
#define IS_RTC_YEAR(x) ((x) <= 99U)
#define IS_RTC_MONTH(x) (((x) >= 1U) && ((x) <= 12U))
#define IS_RTC_DATE(x) (((x) >= 1U) && ((x) <= 31U))
#define IS_RTC_HOUR24(x) ((x) <= 23U)
#define IS_RTC_MINUTES(x) ((x) <= 59U)
#define IS_RTC_SECONDS(x) ((x) <= 59U)
HAL_StatusTypeDef HAL_RTC_GetTime(RTC_HandleTypeDef *h, RTC_TimeTypeDef *t, uint32_t f);
HAL_StatusTypeDef HAL_RTC_GetDate(RTC_HandleTypeDef *h, RTC_DateTypeDef *d, uint32_t f);
HAL_StatusTypeDef HAL_RTC_SetTime(RTC_HandleTypeDef *h, RTC_TimeTypeDef *t, uint32_t f);
HAL_StatusTypeDef HAL_RTC_SetDate(RTC_HandleTypeDef *h, RTC_DateTypeDef *d, uint32_t f);
HAL_StatusTypeDef HAL_ICACHE_Invalidate(void);
HAL_StatusTypeDef HAL_FLASH_Unlock(void);
HAL_StatusTypeDef HAL_FLASH_Lock(void);

typedef enum { EE_OK = 0, EE_NO_DATA = 0x8007 } EE_Status;
#define EE_STATUSMASK_ERROR 0x8000U
#define EE_STATUSMASK_CLEANUP 0x4000U
#define EE_FORCED_ERASE 0
EE_Status EE_Init(int erase);
EE_Status EE_Format(int erase);
EE_Status EE_CleanUp(void);
EE_Status EE_ReadVariable96bits(uint16_t addr, uint64_t *data);
EE_Status EE_WriteVariable96bits(uint16_t addr, uint64_t *data);
