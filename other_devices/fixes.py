"""Suggested fixes for the two Rice faults, applied to a copy. The originals are never changed."""
import pathlib
import shutil
import tempfile

from devices import MINI, RODENT

FIXES = {
    "ministimo_flash": (MINI, "main.c", [
        # read back from the bytes WriteParametersToFlash writes (5 and 6), so boards already in use keep their settings
        ("*(uint8_t *)(user_sflash + 4); // next is stim_current", "*(uint8_t *)(user_sflash + 5); // next is stim_current"),
        ("*(uint8_t *)(user_sflash + 5); // finally is module ID", "*(uint8_t *)(user_sflash + 6); // finally is module ID"),
    ]),
    "rodent_restart": (RODENT, "SwitchMatrix.c", [
        # the timer runs freely (MC_2), so the next interrupt must be set relative to the count, and any pulse in progress ended
        ("    TA0CCR0 = DeviceData.StimParams.Period;   // First interrupt period\n    NextStimulationState = FORWARD;\n",
         "    TA0CCTL0 &= ~CCIE;\n    SetSwitchesGround();\n    TA0CCR0 = TA0R + DeviceData.StimParams.Period;   // First interrupt period\n    NextStimulationState = FORWARD;\n"),
    ]),
}


def fixed(name):
    folder, file, edits = FIXES[name]
    out = pathlib.Path(tempfile.mkdtemp()) / folder.name
    shutil.copytree(folder, out)
    text = (out / file).read_text()
    for old, new in edits:
        assert text.count(old) == 1, (name, old)
        text = text.replace(old, new)
    (out / file).write_text(text)
    return out
