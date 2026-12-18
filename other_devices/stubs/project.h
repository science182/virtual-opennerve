/* The Cypress functions and constants the MiniStiMo firmware uses. ministimo_harness.c defines them. */
#pragma once
#include <stdint.h>
#include <stddef.h>
typedef uint8_t uint8; typedef uint16_t uint16; typedef uint32_t uint32;
#define CY_ISR_PROTO(f) void f(void)
#define CY_ISR(f) void f(void)
#define CY_FLASH_NUMBER_ROWS 1024
#define CY_SFLASH_SIZEOF_USERROW 128
extern uint8 fake_sflash[4 * CY_SFLASH_SIZEOF_USERROW];
#define CY_SFLASH_USERBASE (fake_sflash)
typedef struct { uint8 *val; uint16 len, actualLen; } CYBLE_GATT_VALUE_T;
typedef struct { CYBLE_GATT_VALUE_T value; uint16 attrHandle; } CYBLE_GATT_HANDLE_VALUE_PAIR_T;
typedef struct { uint8 bdHandle, attId; } CYBLE_CONN_HANDLE_T;
typedef struct { CYBLE_CONN_HANDLE_T connHandle; CYBLE_GATT_HANDLE_VALUE_PAIR_T handleValPair; } CYBLE_GATTS_WRITE_REQ_PARAM_T;
typedef struct { int bleLlSca; } CYBLE_BLESS_CLK_CFG_PARAMS_T;
typedef struct { uint8 advData[31]; } CYBLE_GAPP_DISC_DATA_T;
typedef struct { CYBLE_GAPP_DISC_DATA_T *advData; void *scanRspData; } CYBLE_GAPP_DISC_MODE_INFO_T;
typedef int CYBLE_BLESS_STATE_T, CYBLE_LP_MODE_T, CYBLE_GATT_ERR_CODE_T;
extern CYBLE_CONN_HANDLE_T cyBle_connHandle;
enum { CYBLE_EVT_STACK_ON = 1, CYBLE_EVT_GAP_DEVICE_CONNECTED, CYBLE_EVT_GAP_DEVICE_DISCONNECTED, CYBLE_EVT_GATTS_WRITE_REQ };
enum { CYBLE_PARAMS_FREQUENCY_CHAR_HANDLE = 1, CYBLE_PARAMS_CURRENT_CHAR_HANDLE, CYBLE_PARAMS_MODULEID_CHAR_HANDLE,
	CYBLE_PARAMS_FLASHWRITES_CHAR_HANDLE, CYBLE_PARAMS_UPTIME_CHAR_HANDLE };
enum { CYBLE_BLESS_STATE_ACTIVE, CYBLE_BLESS_STATE_DEEPSLEEP, CYBLE_BLESS_STATE_ECO_ON, CYBLE_BLESS_STATE_EVENT_CLOSE };
#define CYBLE_GATT_ERR_NONE 0
#define CYBLE_GATT_DB_LOCALLY_INITIATED 0
#define CYBLE_GATT_DB_PEER_INITIATED 1
#define CYBLE_LL_SCA_000_TO_020_PPM 0
#define CYBLE_ADVERTISING_FAST 0
#define CYBLE_STATE_INITIALIZING 1
#define CYBLE_BLESS_DEEPSLEEP 0
#define CY_SYS_WDT_COUNTER0 0
#define CY_SYS_WDT_COUNTER2 2
#define CY_SYS_WDT_COUNTER0_MASK 1
#define CY_SYS_WDT_COUNTER2_MASK 4
#define CY_SYS_WDT_COUNTER0_INT 1
#define CY_SYS_WDT_COUNTER2_INT 4
#define CY_SYS_WDT_MODE_INT 1
#define CY_SYS_CLK_ECO_DIV8 0
#define CY_SYS_CLK_HFCLK_ECO 0
#define CY_SYS_CLK_HFCLK_IMO 1
#define CyGlobalIntEnable ((void)0)
extern uint32 fake_route[2];
#define Electrode_0__0__HSIOM 0
#define Electrode_1__0__HSIOM 1
#define Electrode_0__0__HSIOM_MASK 0xFu
#define Electrode_1__0__HSIOM_MASK 0xF0u
#define Electrode_0__0__HSIOM_SHIFT 0
#define Electrode_1__0__HSIOM_SHIFT 4
#define CY_GET_REG32(r) fake_route[r]
#define CY_SET_REG32(r, v) (fake_route[r] = (v))
#define Electrode_0_DM_STRONG 6
#define Electrode_1_DM_STRONG 6
#define Electrode_0_DM_ALG_HIZ 0
#define Electrode_1_DM_ALG_HIZ 0
void Electrode_0_SetDriveMode(int), Electrode_1_SetDriveMode(int), Electrode_0_Write(int), Electrode_1_Write(int);
void LED_Write(int), LED2_Write(int), IDAC_1_Start(void), IDAC_1_Sleep(void), IDAC_1_Wakeup(void), IDAC_1_SetValue(uint32);
void CyDelayUs(uint16), isr_1_StartEx(void (*)(void)), isr_1_SetPriority(int);
void CySysWdtDisable(uint32), CySysWdtEnable(uint32), CySysWdtWriteMatch(uint32, uint32), CySysWdtClearInterrupt(uint32);
void CySysWdtWriteMode(uint32, uint32), CySysWdtWriteToggleBit(uint32), CySysWdtWriteClearOnMatch(uint32, uint32);
uint32 CySysWdtReadEnabledStatus(uint32), CySysWdtGetInterruptSource(void), CySysSFlashWriteUserRow(uint32, const uint8 *);
int CyBle_Start(void (*)(uint32, void *)), CyBle_GetState(void), CyBle_GetBleSsState(void), CyBle_GappStartAdvertisement(int);
int CyBle_GattsWriteAttributeValue(CYBLE_GATT_HANDLE_VALUE_PAIR_T *, uint16, CYBLE_CONN_HANDLE_T *, uint8);
int CyBle_GapUpdateAdvData(CYBLE_GAPP_DISC_DATA_T *, void *);
void CyBle_ProcessEvents(void), CyBle_EnterLPM(int), CyBle_GattsWriteRsp(CYBLE_CONN_HANDLE_T);
void CyBle_GetBleClockCfgParam(CYBLE_BLESS_CLK_CFG_PARAMS_T *), CyBle_SetBleClockCfgParam(CYBLE_BLESS_CLK_CFG_PARAMS_T *);
uint8 CyEnterCriticalSection(void); void CyExitCriticalSection(uint8);
void CySysPmDeepSleep(void), CySysPmSleep(void), CySysClkWriteHfclkDirect(int), CySysClkImoStop(void), CySysClkImoStart(void);
void CySysClkIloStop(void), CySysClkWriteEcoDiv(int);
