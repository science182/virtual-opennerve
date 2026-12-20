#!/bin/sh
# Downloads the exact firmware versions every result here was produced with, into ./firmware-sources.
# None of that code is part of this repository; each project keeps its own license.
set -e
mkdir -p firmware-sources && cd firmware-sources
get() {  # folder, url, commit
    [ -d "$1" ] || git clone -q "$2" "$1"
    git -C "$1" fetch -q origin "$3" 2>/dev/null || true
    git -C "$1" checkout -q "$3"
    echo "$1 at $3"
}
get OpenNerve-Implantable-Pulse-Generator https://github.com/CARSSCenter/OpenNerve-Implantable-Pulse-Generator.git 3ee8bd022ae54cea05031b7f80ca368aceed0687
get MiniStiMo-Firmware https://github.com/ckemere/MiniStiMo-Firmware.git 715363e422de98a43ef10d77508148b79e536582
get RodentDBS https://github.com/kemerelab/RodentDBS.git 91a35ebb8309c06bad28d1948125e70ddc717b2a
get stimjim https://github.com/open-ephys/stimjim.git 80aae6ceb39c932e462a63a6221b0cc721781060
get PulsePal-Firmware https://github.com/sanworks/PulsePal-Firmware.git 47c7419924095bab6dedb3d8448a202d7a8ad5ba
echo
echo "Now run:  OPENNERVE_FW=firmware-sources/OpenNerve-Implantable-Pulse-Generator OTHER_DEVICES=firmware-sources STIMJIM_FW=firmware-sources/stimjim/firmware PULSEPAL_FW=firmware-sources/PulsePal-Firmware python -m pytest"
