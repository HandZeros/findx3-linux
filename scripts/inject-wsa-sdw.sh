#!/bin/bash
# Find X3 WSA881x / swr0 SoundWire resume fix.
#
# Mainline wsa881x.c / qcom.c enable 3s runtime autosuspend. On Find X3,
# swr0 (3250000.soundwire) enumerates WSA881x correctly at probe time, but
# every runtime_resume() fails with "link failed to connect" and
# wsa881x "Initialization not complete" (-ETIMEDOUT), blocking WSA playback
# (and any mm1-dai-link BE startup once the WSA route is attached).
#
# Keep swr0 and WSA881x runtime-active from probe onwards (autosuspend -1),
# matching the stock design where WSA SD_N is held high continuously by
# TLMM pinctrl gpio127/129. This avoids the broken resume path entirely.
#
# 用法: bash scripts/inject-wsa-sdw.sh <kernel_dir>
set -euo pipefail

KD="${1:?usage: inject-wsa-sdw.sh <kernel_dir>}"
QCOM="$KD/drivers/soundwire/qcom.c"
WSA="$KD/sound/soc/codecs/wsa881x.c"

test -f "$QCOM" && test -f "$WSA" || { echo "::error::SoundWire 源文件不存在"; exit 1; }

python3 - "$QCOM" "$WSA" <<'PYEOF'
import sys
qcom, wsa = sys.argv[1:3]
old = "\tpm_runtime_set_autosuspend_delay(dev, 3000);\n"
new = ("\t/* Find X3: keep SoundWire/WSA active after probe; runtime_resume\n"
       "\t * fails to bring up swr0 frame generator on this board. */\n"
       "\tpm_runtime_set_autosuspend_delay(dev, -1);\n")
for p in (qcom, wsa):
    s = open(p).read()
    if "pm_runtime_set_autosuspend_delay(dev, -1);" in s:
        print(p, "autosuspend already disabled")
    elif old in s:
        assert s.count(old) == 1, f"{p} anchor not unique: {s.count(old)}"
        open(p, "w").write(s.replace(old, new, 1))
        print(p, "autosuspend disabled")
    else:
        raise SystemExit(f"::error::{p} autosuspend anchor not found")
PYEOF

grep -q 'pm_runtime_set_autosuspend_delay(dev, -1);' "$QCOM"
grep -q 'pm_runtime_set_autosuspend_delay(dev, -1);' "$WSA"
echo "Find X3 WSA SoundWire autosuspend fix injected"
