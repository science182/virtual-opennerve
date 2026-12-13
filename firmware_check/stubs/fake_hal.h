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
extern GPIO_TypeDef fake_ports[8];
#define GPIOA (&fake_ports[0])
#define GPIOB (&fake_ports[1])
#define GPIOC (&fake_ports[2])
#define GPIOD (&fake_ports[3])
#define GPIOE (&fake_ports[4])
#define GPIOF (&fake_ports[5])
#define GPIOG (&fake_ports[6])
#define GPIOH (&fake_ports[7])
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
void HAL_GPIO_WritePin(GPIO_TypeDef *port, uint16_t pin, GPIO_PinState s);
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

typedef struct { uint8_t Hours, Minutes, Seconds; uint32_t SubSeconds; } RTC_TimeTypeDef;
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

typedef struct { uint32_t ARR, CNT, CCR[2]; } TIM_HandleTypeDef;
extern TIM_HandleTypeDef htim3, htim4, htim5;
#define TIM_CHANNEL_1 0U
#define TIM_CHANNEL_2 1U
#define __HAL_TIM_SET_AUTORELOAD(h, v) ((h)->ARR = (v))
#define __HAL_TIM_GET_AUTORELOAD(h) ((h)->ARR)
#define __HAL_TIM_SET_COUNTER(h, v) ((h)->CNT = (v))
#define __HAL_TIM_GET_COUNTER(h) ((h)->CNT)
#define __HAL_TIM_SET_COMPARE(h, ch, v) ((h)->CCR[ch] = (v))
HAL_StatusTypeDef HAL_TIM_Base_Start_IT(TIM_HandleTypeDef *h);
HAL_StatusTypeDef HAL_TIM_Base_Stop_IT(TIM_HandleTypeDef *h);
HAL_StatusTypeDef HAL_TIM_PWM_Start_IT(TIM_HandleTypeDef *h, uint32_t ch);
HAL_StatusTypeDef HAL_TIM_PWM_Stop_IT(TIM_HandleTypeDef *h, uint32_t ch);
HAL_StatusTypeDef HAL_TIM_OC_Start_IT(TIM_HandleTypeDef *h, uint32_t ch);
HAL_StatusTypeDef HAL_TIM_OC_Stop_IT(TIM_HandleTypeDef *h, uint32_t ch);
#define RTC_WAKEUPCLOCK_CK_SPRE_16BITS 0U
HAL_StatusTypeDef HAL_RTCEx_SetWakeUpTimer_IT(RTC_HandleTypeDef *h, uint32_t n, uint32_t clk, uint32_t a);

/* The chip drivers are not in the firmware repository. Here a DAC "code" is simply millivolts. */
typedef struct { uint8_t Register, Data_MSB, Data_LSB; } DAC8050x_format_t;
static inline DAC8050x_format_t DAC8050x_format_get(uint8_t reg, uint16_t d) {
	DAC8050x_format_t f = {reg, (uint8_t)(d >> 8), (uint8_t)d};
	return f;
}
#define DAC8050x_dac_vout_to_data(mv, a, b, c) ((uint16_t)(mv))
#define DAC8050x_REG_TRIGGER 5U
#define DAC8050x_REG_GAIN 4U
#define DAC8050x_REG_DAC1 8U
#define DAC8050x_REG_DAC2 9U
#define DAC8050x_FIE_SOFT_RESET 10U
#define DAC8050x_FIE_GAIN_REF_DIV_2 256U
#define DAC8050x_FIE_GAIN_BUFF1_GAIN_2 1U
#define DAC8050x_FIE_GAIN_BUFF2_GAIN_2 2U
double fake_supply_request(double volts);
#define LT1615_R2_calculate(r1, v) fake_supply_request(v)
#define ISL23315T_RHW_to_WR_data(r) ((uint8_t)0)
#define ISL23315T_MEM_ADDR_WR 0U
#define ADC_CHANNEL_1 1U
#define ADC_CHANNEL_2 2U
#define ADC_CHANNEL_3 3U
#define ADC_CHANNEL_7 7U
#define ADC_CHANNEL_15 15U
#define ADC_CHANNEL_16 16U
#define ADC_CHANNEL_17 17U
#define ADC_CHANNEL_22 22U
