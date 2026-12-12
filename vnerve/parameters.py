"""Adjustable IPG settings, copied from app_func_parameter.c. firmware_check compares them with the source."""

# id: (minimum, maximum, default, step)
VALUES = {
    "HP14": (10, 600, 119, 10),             # ble_broadcast_timeout
    "HP15": (10, 600, 300, 10),             # ble_idle_connection
    "HP16": (10, 600, 10, 10),              # ble_disconnect_request
    "HP17": (1, 600, 60, 1),                # ble_interval
    "HP18": (1, 96, 1, 1),                  # impedance_test_interval
    "HP19": (1, 96, 1, 1),                  # battery_test_interval
    "HP22": (1, 60, 2, 1),                  # magnet_wakeup_min_time
    "HP23": (1, 60, 6, 1),                  # magnet_wakeup_max_time
    "HP24": (1, 60, 9, 1),                  # magnet_reset_min_time
    "HP25": (1, 60, 13, 1),                 # magnet_reset_max_time
    "HP26": (2, 4, 3.3, 0.1),               # battery_er_level
    "HP27": (2, 4, 3.2, 0.1),               # battery_eos_level
    "HP28": (1, 4, 1, 1),                   # language
    "HP29": (1, 600, 1, 1),                 # idle_duration
    "HP30": (60, 60, 60, 1),                # rtc_interrupt_period
    "SP01": (1, 6, 3, 1),                   # number_of_therapy_sessions
    "SP02": (0.2, 5, 0.2, 0.1),             # pulse_amplitude
    "SP03": (100, 1000, 500, 50),           # pulse_width
    "SP04": (1, 2000, 5, 1),                # pulse_frequency
    "SP05": (0, 10, 2, 1),                  # ramp_up_duration
    "SP06": (0, 10, 2, 1),                  # ramp_down_duration
    "SP07": (10, 300, 10, 10),              # train_on_duration
    "SP08": (0, 300, 90, 10),               # train_off_duration
    "SP09": (1, 5, 1, 1),                   # sns_cathode_electrode_number
    "SP10": (1, 5, 2, 1),                   # sns_anode_electrode_number
    "SP11": (1, 5, 1, 1),                   # vns_cathode_electrode_number
    "SP12": (1, 5, 2, 1),                   # vns_anode_electrode_number
    "SP13": (0.5, 5, 0.5, 0.1),             # max_safe_amplitude
    "SP14": (100, 600, 450, 10),            # min_safe_impedance
    "SP15": (0.1, 2, 1, 0.05),              # sine_amplitude
    "SP16": (2, 2, 2, 1),                   # max_safe_sine_amplitude
    "SP17": (0.5, 15, 2.5, 0.1),            # sine_frequency
    "SP18": (1, 600, 10, 1),                # vnsb_on_duration
    "SP19": (0, 600, 10, 1),                # vnsb_off_duration
    "ST11": (0, 1438, 480, 1),              # therapy_session_1_start
    "ST12": (1, 1439, 510, 1),              # therapy_session_1_stop
    "ST21": (0, 1438, 480, 1),              # therapy_session_2_start
    "ST22": (1, 1439, 510, 1),              # therapy_session_2_stop
    "ST31": (0, 1438, 480, 1),              # therapy_session_3_start
    "ST32": (1, 1439, 510, 1),              # therapy_session_3_stop
    "ST41": (0, 1438, 480, 1),              # therapy_session_4_start
    "ST42": (1, 1439, 510, 1),              # therapy_session_4_stop
    "ST51": (0, 1438, 480, 1),              # therapy_session_5_start
    "ST52": (1, 1439, 510, 1),              # therapy_session_5_stop
    "ST61": (0, 1438, 480, 1),              # therapy_session_6_start
    "ST62": (1, 1439, 510, 1),              # therapy_session_6_stop
}

# id: default bytes
RAW = {
    "BP01": b"000000",              # ble_passkey
    "BP02": b"\x01",                # ble_whitelist
    "HP01": b"YYLL0001",            # ipg_serial_number
    "HP02": b"ON-01",               # ipg_model
    "HP03": bytes(4),               # ipg_ble_id
    "HP04": bytes(10),              # ipg_production_location
    "HP05": b"261212",              # ipg_fw_version: build date, YYMMDD
    "HP06": b"YYYY-MM-DD",          # ipg_manufacturing_date
    "HP07": b"YYYY-MM-DD",          # ipg_implantation_date
    "HP08": bytes(4),               # linked_crc_ble_id
    "HP09": bytes(64),              # linked_crc_key (zeros here, a public key on the device)
    "HP10": b"1.0.00",              # linked_crc_fw_version
    "HP11": bytes(4),               # linked_prc_ble_id
    "HP12": bytes(64),              # linked_prc_key (zeros here, a public key on the device)
    "HP13": b"1.0.00",              # linked_prc_fw_version
}
