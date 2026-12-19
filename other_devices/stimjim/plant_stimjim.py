"""Plants mistakes in a copy of Stimjim's firmware and reruns the frozen rules: checks that the rules can fail at all."""
import os, pathlib, shutil, subprocess, sys, tempfile
FW = pathlib.Path(__file__).resolve().parents[2].parent / "second-device/stimjim/firmware"
PLANTS = [
    ("11 stages accepted", "main.c", "if (pt.n_stages >= MAX_STAGES) {", "if (pt.n_stages > MAX_STAGES) {"),
    ("stage times stop accumulating", "core1.c", "            stage_start_cyc += (uint32_t)stage_dur_cyc;\n", "\n"),
    ("pulse count rounds down", "main.c", "((uint64_t)duration + pt.period - 1) / pt.period", "((uint64_t)duration) / pt.period"),
    ("DAC code not clamped", "stimjim_context.c", "    if (code > INT16_MAX) code = INT16_MAX;\n", "\n"),
    ("not grounded between pulses", "core1.c", "if (next_stage == gap)  mux_set = masks->gnd_set;", "if (next_stage == gap)  mux_set = 0;"),
    ("channel 1 gets channel 0's values", "stimjim_context.c", "pt.output_mode[1] & OUTPUT_MODE_CURRENT, pt.stage_amplitude[1][i]", "pt.output_mode[1] & OUTPUT_MODE_CURRENT, pt.stage_amplitude[0][i]"),
]
base = subprocess.run([sys.executable, "check_rules.py"], capture_output=True, text=True).stdout
broken0 = {l.split(":")[0] for l in base.splitlines() if "BROKEN" in l}
for name, file, old, new in PLANTS:
    with tempfile.TemporaryDirectory() as d:
        copy = pathlib.Path(d) / "firmware"; shutil.copytree(FW, copy)
        text = (copy / file).read_text(); assert text.count(old) == 1, name
        (copy / file).write_text(text.replace(old, new))
        out = subprocess.run([sys.executable, "check_rules.py"], capture_output=True, text=True, env={**os.environ, "STIMJIM_FW": str(copy)}).stdout
        newly = sorted({l.split(":")[0] for l in out.splitlines() if "BROKEN" in l} - broken0)
        print(f"{name:38s} -> {'caught by ' + ', '.join(newly) if newly else 'MISSED'}", flush=True)
