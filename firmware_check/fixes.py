"""Candidate fixes for the findings, applied to a private copy. The original repository is never changed.

These are suggestions for the OpenNerve team to judge. They pass the rules in rules.py on a computer only.
"""
import pathlib
import shutil

from firmware import FW

APP = "App/"
STIM, THERAPY, IMP = APP + "Functions/Src/app_func_stimulation.c", APP + "Src/app_mode_therapy_session.c", APP + "Src/app_mode_impedance_test.c"
CONN, LOGS = APP + "Src/app_mode_ble_connection.c", APP + "Functions/Src/app_func_logs.c"
_A2B = "sel.stimA = STIMA_SEL_STIM1;\n{t}sel.stimB = STIMB_SEL_STIM2;\n{t}sel.sel_ch.{e} = "
_B2A = "sel.stimA = STIMA_SEL_STIM2;\n{t}sel.stimB = STIMB_SEL_STIM1;\n{t}sel.sel_ch.{e} = "


def _one_source_on_both_buses(file, tabs):
    """Pulses come only from source 1, so connect it to both buses. Then either electrode can be the source."""
    out = []
    for template, electrodes in ((_A2B, ("ch1 = STIM_SEL_CH1", "ch2 = STIM_SEL_CH2", "encl = STIM_SEL_ENCL")),
                                 (_B2A, ("ch3 = STIM_SEL_CH3", "ch4 = STIM_SEL_CH4"))):
        for e in electrodes:
            name, value = e.split(" = ")
            old = template.format(t="\t" * tabs, e=name) + value
            out.append((file, old, old.replace("STIMA_SEL_STIM2", "STIMA_SEL_STIM1").replace("STIMB_SEL_STIM2", "STIMB_SEL_STIM1")))
    return out


FIXES = {
    1: [(CONN, "uint16_t step = (uint16_t)step_f;", "uint16_t step = (uint16_t)(step_f + 0.5);")],
    2: [(CONN, "			    sensor_resp = resp;\n", "			    sensor_resp = resp;\n			    resp.PayloadLen = 0U;\n")],
    3: [(CONN, "			uint8_t resp_payload[sizeof(AccMeasure_t)];\n", "\n"), (CONN, "			uint8_t resp_payload[sizeof(InfoData_t)];\n", "\n")],
    4: _one_source_on_both_buses(THERAPY, 4),
    5: _one_source_on_both_buses(IMP, 2),
    6: [(STIM, "	pulseWave1.ramp.rampUpDuration_us 	= ramp_up_duration_ms * 1000;\n",
         """	uint32_t train_on_ms = pulseWave1.train_on_duration_us / 1000;
	uint32_t ramps_ms = ramp_up_duration_ms + ramp_down_duration_ms;
	if (ramps_ms > train_on_ms) {		/* shorten both ramps in proportion so that they fit */
		ramp_up_duration_ms = (uint32_t)((uint64_t)ramp_up_duration_ms * train_on_ms / ramps_ms);
		ramp_down_duration_ms = train_on_ms - ramp_up_duration_ms;
	}
	pulseWave1.ramp.rampUpDuration_us 	= ramp_up_duration_ms * 1000;
""")],
    7: [(LOGS, "for(uint8_t i = 0;i < sizeof(timestamp);i++) {", "for(uint8_t i = 0;i < sizeof(keyword) - 1U;i++) {")],
    8: [(IMP, "	if (present_max_amplitude_mA != max_safe_amplitude_mA) {", "	if (impedance > 0.0 && present_max_amplitude_mA != max_safe_amplitude_mA) {")],
}

# Nerve-block fixes are separate so that the copy used for the planted-mistake scores stays exactly as it was.
BSP = APP + "Bsp/Src/bsp_serialport.c"
BLOCK_FIXES = {
    10: [(STIM, "	sineWave.train_on_duration_us = nerveBlock_waveform.trainOnDuration_ms * 1000;\n",
          """	sineWave.train_on_duration_us = nerveBlock_waveform.trainOnDuration_ms * 1000;
	/* start and end every train on a whole wave, so that both directions carry the same charge */
	uint32_t off_us = sineWave.train_period_us - sineWave.train_on_duration_us;
	uint32_t waves = (sineWave.train_on_duration_us + sineWave.period_us / 2) / sineWave.period_us;
	sineWave.train_on_duration_us = ((waves > 0U) ? waves : 1U) * sineWave.period_us;
	waves = (off_us + sineWave.period_us / 2) / sineWave.period_us;
	sineWave.train_period_us = sineWave.train_on_duration_us + (((off_us > 0U) && (waves == 0U)) ? 1U : waves) * sineWave.period_us;
""")],
    11: [(BSP, """__weak void bsp_sp_DAC80502_write_IT(uint8_t reg_addr, uint8_t* reg_data) {
	DAC8050x_reg_addr = reg_addr;
	(void)memcpy((uint8_t*)DAC8050x_reg_data, reg_data, 2);
	(void)HAL_I2C_Mem_Write_IT(&HANDLE_ISL23315T_DAC8050x_I2C, BSP_DAC80502_DEVICE_ADDR, DAC8050x_reg_addr, I2C_MEMADD_SIZE_8BIT, DAC8050x_reg_data, 2);
}
""", """/* DAC queue */
static uint8_t DAC8050x_next[2][2];		/* the newest value waiting for each output */
static bool DAC8050x_waiting[2];
static void DAC8050x_send_next(void) {
	for (uint8_t i = 0U; i < 2U; i++) {
		if (DAC8050x_waiting[i] && (HAL_I2C_GetState(&HANDLE_ISL23315T_DAC8050x_I2C) == HAL_I2C_STATE_READY)) {
			DAC8050x_reg_addr = DAC8050x_REG_DAC1 + i;
			(void)memcpy(DAC8050x_reg_data, DAC8050x_next[i], 2);
			if (HAL_I2C_Mem_Write_IT(&HANDLE_ISL23315T_DAC8050x_I2C, BSP_DAC80502_DEVICE_ADDR, DAC8050x_reg_addr, I2C_MEMADD_SIZE_8BIT, DAC8050x_reg_data, 2) == HAL_OK) {
				DAC8050x_waiting[i] = false;
			}
		}
	}
}
__weak void bsp_sp_DAC80502_write_IT(uint8_t reg_addr, uint8_t* reg_data) {
	uint8_t i = reg_addr - DAC8050x_REG_DAC1;
	(void)memcpy(DAC8050x_next[i], reg_data, 2);
	DAC8050x_waiting[i] = true;
	DAC8050x_send_next();
}
void HAL_I2C_MemTxCpltCallback(I2C_HandleTypeDef *hi2c) {
	if (hi2c == &HANDLE_ISL23315T_DAC8050x_I2C) {
		DAC8050x_send_next();
	}
}
""")],
}


def make_copy(dest, fixes=FIXES):
    """Copies the firmware files the checks need into `dest`, applies the fixes, and returns the copy's root."""
    root = pathlib.Path(dest)
    fw = root / "Gen2 PCBA/FW-MCU-H2/FW-NIH-MCU-H2"
    shutil.copytree(FW / "App", fw / "App", dirs_exist_ok=True)
    shutil.copytree(FW / "Core/Inc", fw / "Core/Inc", dirs_exist_ok=True)
    for n in fixes:
        for file, old, new in {**FIXES, **BLOCK_FIXES}[n]:
            text = (fw / file).read_bytes().decode("utf-8").replace("\r\n", "\n")
            if text.count(old) != 1:
                raise ValueError(f"fix {n}: expected one match in {file}, found {text.count(old)}")
            (fw / file).write_text(text.replace(old, new))
    return root
